import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {record,display,labels} from "./cli.mjs"
import {updateClients,offlineTasks,approvalQueue,pairQueue,matchesMemoryContext} from "./connections.mjs"

test("late disconnect preserves the new socket and its tasks at the same IP",()=>{
  const old={peer:"192.0.2.5",connectionId:"old",type:"status"}
  const fresh={...old,connectionId:"new"}
  const offline={...old,type:"offline"}
  let clients=updateClients(updateClients({},old),fresh)
  clients=updateClients(clients,offline)
  assert.deepEqual(clients,{new:fresh.peer})
  assert.deepEqual(updateClients(clients,{...fresh,type:"offline"}),{})
  const tasks=[{...old,status:"running"},{...fresh,status:"running"},{...old,status:"done"},
    {name:"run_codex_task",status:"running"}]
  assert.deepEqual(offlineTasks(tasks,offline).map(t=>t.status),["unknown","running","done","running"])
})

test("repeated connected events do not leave a phantom headset",()=>{
  for(const connectionId of ["socket",undefined]){
    const e={type:"status",peer:"192.0.2.4",connectionId}
    const clients=updateClients(updateClients({},e),e)
    assert.deepEqual(updateClients(clients,{...e,type:"offline"}),{})
  }
})

test("Windows and PICO advertise the same release",()=>{
  const read=path=>readFileSync(new URL(path,import.meta.url),"utf8")
  const android=read("../app/build.gradle.kts").match(/versionName\s*=\s*"([^"]+)"/)
  assert.equal(JSON.parse(read("./package.json")).version,android[1])
})

const now="10:00:00"
const task=(id,status="running")=>({type:"tool",name:"run_codex_task",id,status})
const cli=(id,line,stream="stdout")=>({type:"cli",id,stream,line})

test("history pressure preserves live Codex output and its eventual result",()=>{
  let tasks=record([],task("active"),now)
  tasks=record(tasks,cli("active","first"),now)
  for(let i=0;i<110;i++)tasks=record(tasks,task(String(i),"done"),now)
  assert.equal(tasks.length,100)
  assert.equal(tasks.at(-1).id,"active")
  tasks=record(tasks,cli("active","last"),now)
  tasks=record(tasks,task("active","done"),now)
  assert.deepEqual(tasks[0].entries.map(e=>e.line),["first","last"])
  assert.equal(tasks[0].status,"done")
})

test("running sessions keep their output before completed logs when the line limit is hit",()=>{
  const line=cli("history","log")
  const old={...task("active"),entries:[cli("active","keep")]}
  const history={...task("history","done"),entries:Array(19999).fill(line)}
  const tasks=record([task("new"),history,old],cli("new","new"),now)
  assert.equal(tasks[2].entries.length,1)
  assert.equal(tasks[1].entries.length,19998)
  assert.equal(tasks[1].trimmed,true)
  assert.equal(history.entries.length,19999)
})

test("stopping retains prior output and has its own label",()=>{
  let tasks=[]
  for(const e of [task("a"),cli("a","before stop"),task("a","cancelled")])tasks=record(tasks,e,now)
  assert.equal(labels[tasks[0].status],"已停止")
  assert.equal(tasks[0].entries[0].line,"before stop")
})

test("concurrent tasks retain every stream across ticks and completion",()=>{
  const data="测".repeat(9000)
  let tasks=[]
  for(const event of [task("a"),task("b"),cli("a",data),cli("b","error","stderr"),task("a"),task("a","done")]){
    tasks=record(tasks,event,now)
  }
  assert.equal(tasks[0].entries.length,1)
  assert.equal(display(tasks[0].entries[0],"stdout")[1],data)
  assert.equal(display(tasks[1].entries[0],"stderr")[1],"error")
  assert.equal(display(tasks[1].entries[0],"stdout"),null)
})
test("a successful CLI exit cannot erase a failed command",()=>{
  const line=JSON.stringify({type:"item.completed",item:{type:"command_execution",exit_code:-1,status:"failed",aggregated_output:"启动失败"}})
  let tasks=[]
  for(const event of [task("a"),cli("a",line),cli("a","0","exit"),task("a","done")]){
    tasks=record(tasks,event,now)
  }
  assert.equal(tasks[0].failures,1)
  assert.equal(tasks[0].code,"0")
  assert.match(display(tasks[0].entries[0],"console")[1],/启动失败/)
})
test("unknown CLI events and non-JSON lines stay readable",()=>{
  for(const line of ["unexpected",JSON.stringify({type:"future.event"}),"null"]){
    assert.equal(display(cli("a",line),"console")[1],line)
  }
})

test("same-IP approvals are distinct and stale decisions disappear",()=>{
  const first={type:"approval",id:"one",peer:"192.0.2.5"}
  const second={...first,id:"two"}
  const pending=approvalQueue(approvalQueue([],first),second)
  assert.deepEqual(approvalQueue(pending,first),[first,second])
  assert.deepEqual(approvalQueue(pending,{type:"approval_end",id:"one"}),[second])
  assert.deepEqual(approvalQueue(pending,{type:"stopped"}),[])
})

test("same-IP pairing requests are distinct, deduplicated and cleared on stop",()=>{
  const first={type:"pair_request",id:"p1",deviceId:"device_a",peer:"192.0.2.5"}
  const second={type:"pair_request",id:"p2",deviceId:"device_b",peer:"192.0.2.5"}
  const pending=pairQueue(pairQueue(pairQueue([],first),first),second)
  assert.deepEqual(pending,[first,second])
  assert.deepEqual(pairQueue(pending,{type:"pair_request_end",id:"p1"}),[second])
  assert.deepEqual(pairQueue(pending,{type:"starting"}),[])
  assert.deepEqual(pairQueue(pending,{type:"stopped"}),[])
})

test("late memory responses from a previous device or character are ignored",()=>{
  const current={deviceId:"dev-B",character:"dragon",reqId:5}
  assert.equal(matchesMemoryContext(current,{deviceId:"dev-A",character:"dragon",reqId:5}),false)
  assert.equal(matchesMemoryContext(current,{deviceId:"dev-B",character:"whale",reqId:5}),false)
  assert.equal(matchesMemoryContext(current,{deviceId:"dev-B",character:"dragon",reqId:4}),false)
  assert.equal(matchesMemoryContext(current,{deviceId:"dev-B",character:"dragon",reqId:5}),true)
})

test("one task ID transitions cleanly across awaiting_approval, running, unknown and final states",()=>{
  const id="job_one"
  let tasks=[]
  for(const status of ["awaiting_approval","running","unknown","done"]){
    tasks=record(tasks,{type:"tool",name:"run_codex_task",id,status,connectionId:"c1",peer:"192.0.2.9"},now)
    assert.equal(tasks.length,1)
    assert.equal(tasks[0].status,status)
  }
  assert.equal(labels.awaiting_approval,"等待确认")
  assert.equal(labels.running,"执行中")
  assert.equal(labels.cancelled,"已停止")
  assert.equal(labels.error,"执行失败")
  assert.equal(labels.unknown,"结果待确认")
  const awaiting=[{type:"tool",id:"job_two",status:"awaiting_approval",connectionId:"c1",peer:"192.0.2.9"}]
  assert.equal(offlineTasks(awaiting,{type:"offline",connectionId:"c1",peer:"192.0.2.9"})[0].status,"unknown")
})
