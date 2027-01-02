import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {record,display,labels,taskActionHint} from "./cli.mjs"
import {updateClients,offlineTasks,approvalQueue,pairQueue,matchesMemoryContext,reduceCodexState,connectionSummary,timingProgress,timingRoleNotice,timingExportRisk} from "./connections.mjs"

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

test("codex status stays consistent across listening, failed recheck, stop, restart and late replies",()=>{
  const ok={available:true,path:"C:\\codex.exe",version:"0.180.0",source:"store",candidates:[]}
  const missing={available:false,path:null,version:null,source:"missing",candidates:[],error:"未检测到 Codex CLI"}
  let s=reduceCodexState(undefined,{type:"listening",codexInfo:ok})
  assert.equal(s.info?.available,true)
  const req1=s.reqId+1
  s=reduceCodexState(s,{type:"check_codex_start",reqId:req1})
  assert.equal(s.checking,true)
  s=reduceCodexState(s,{type:"codex_info",reqId:req1,info:missing})
  assert.equal(s.checking,false)
  assert.equal(s.info?.available,false)
  s=reduceCodexState(s,{type:"stopped"})
  assert.equal(s.online,false)
  assert.equal(s.info,null)
  // Late reply from before stop must be ignored.
  s=reduceCodexState(s,{type:"codex_info",reqId:req1,info:ok})
  assert.equal(s.info,null)
  s=reduceCodexState(s,{type:"listening",codexInfo:missing})
  const req2=s.reqId+1
  s=reduceCodexState(s,{type:"check_codex_start",reqId:req2})
  // Older reqId arriving late must not overwrite newer state.
  s=reduceCodexState(s,{type:"codex_info",reqId:req2-1,info:missing})
  assert.equal(s.checking,true)
  s=reduceCodexState(s,{type:"codex_info",reqId:req2,info:ok})
  assert.equal(s.checking,false)
  assert.equal(s.info?.available,true)
})

test("taskActionHint clarifies who needs to act and distinguishes cancelling from cancelled",()=>{
  assert.match(taskActionHint({status:"awaiting_approval"}),/审批卡/)
  assert.match(taskActionHint({status:"running"}),/Codex CLI/)
  assert.match(taskActionHint({status:"cancelling"}),/等待进程确认/)
  assert.match(taskActionHint({status:"cancelled"}),/已确认停止/)
  assert.match(taskActionHint({status:"denied"}),/未执行/)
  assert.match(taskActionHint({status:"expired"}),/未执行/)
  assert.match(taskActionHint({status:"unknown"}),/不会自动复跑/)
  assert.match(taskActionHint({status:"unverifiable"}),/不会自动复跑/)
  assert.match(taskActionHint({status:"error"}),/执行失败/)
  assert.equal(taskActionHint({status:"done"}),"已完成")
  assert.equal(labels.cancelling,"正在停止")
  let tasks=record([],{type:"tool",id:"c1",name:"run_codex_task",status:"running",connectionId:"s1",peer:"192.0.2.9"},now)
  tasks=tasks.map(t=>t.id==="c1"?{...t,status:"cancelling"}:t)
  assert.equal(tasks[0].status,"cancelling")
  tasks=record(tasks,{type:"tool",id:"c1",name:"run_codex_task",status:"cancelled",connectionId:"s1",peer:"192.0.2.9"},now)
  assert.equal(tasks[0].status,"cancelled")
})

test("connectionSummary gives one clear next step for every lifecycle and preview state",()=>{
  assert.match(connectionSummary({service:{type:"stopped"},connected:false}).nextStep,/启动服务/)
  assert.match(connectionSummary({service:{type:"starting"},connected:false}).headline,/正在启动/)
  const loop=connectionSummary({service:{type:"listening",address:"wss://127.0.0.1:8765"},connected:false})
  assert.equal(loop.isLoopbackPreview,true)
  assert.match(loop.detail,/不可填入独立头显/)
  assert.match(connectionSummary({service:{type:"listening",address:"wss://192.168.1.10:8765"},connected:false,pairPendingCount:1}).nextStep,/配对码/)
  assert.match(connectionSummary({service:{type:"listening",address:"wss://192.168.1.10:8765"},connected:false}).nextStep,/输入下方地址/)
  assert.match(connectionSummary({service:{type:"listening",address:"wss://192.168.1.10:8765"},connected:true,peers:["192.168.1.20"],pendingCount:2}).nextStep,/审批 2 项/)
  assert.match(connectionSummary({service:{type:"listening",address:"wss://192.168.1.10:8765"},connected:true,peers:["192.168.1.20"]}).nextStep,/可直接语音对话/)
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

test("timing progress separates pending, acknowledged and missing turns",()=>{
  const text=timingProgress({recordedCount:5,ackCount:2,pendingCount:1})
  assert.match(text,/收到播放回执 2 句/)
  assert.match(text,/等待回执 1 句/)
  assert.match(text,/缺少回执 2 句/)
  assert.doesNotMatch(timingProgress({recordedCount:2,ackCount:2,pendingCount:0}),/缺少|等待/)
  assert.equal(timingProgress({recordedCount:1}),"已标记 1 句")
})

test("08c announces the locked role and skipped input without claiming an unavailable lock",()=>{
  assert.equal(timingRoleNotice({enabled:true}),"")
  assert.equal(timingRoleNotice({enabled:false,roleId:null}),"")
  assert.match(timingRoleNotice({enabled:true,roleId:null}),/首句有效语音/)
  assert.match(timingRoleNotice({enabled:true,roleId:null,skipReason:"text"}),/文字输入不占用.*标记保留/)
  assert.match(timingRoleNotice({enabled:true,roleId:null,skipReason:"role"}),/无法识别/)
  for(const [roleId,label] of [["naiwa","奶蛙"],["whale","大肥鱼"],["dragon","龙娘"]]){
    const notice=timingRoleNotice({roleId,enabled:true,skipReason:"role"})
    assert.ok(notice.includes(label))
    assert.match(notice,/标记保留.*切回原角色.*先导出再重置/)
    assert.ok(timingRoleNotice({roleId,enabled:false}).includes(label))
  }
  assert.doesNotMatch(timingRoleNotice({roleId:"private",enabled:true}),/private/)
})

test("08c distinguishes unsaved data, prior exports, late receipts and legacy services",()=>{
  const saved={eventCount:2,lastExportEventCount:2,lastExportPath:"local.jsonl"}
  assert.equal(timingExportRisk({}),"")
  assert.equal(timingExportRisk(saved),"")
  assert.match(timingExportRisk({eventCount:1}),/未导出/)
  assert.match(timingExportRisk({...saved,eventCount:3}),/新记录/)
  assert.match(timingExportRisk({...saved,pendingCount:2}),/2 句等待播放回执/)
  assert.match(timingExportRisk({...saved,lastExportEventCount:undefined}),/无法确认/)
})
