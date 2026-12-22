import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {record,display,labels} from "./cli.mjs"

test("Windows and PICO advertise the same release",()=>{
  const read=path=>readFileSync(new URL(path,import.meta.url),"utf8")
  const android=read("../app/build.gradle.kts").match(/versionName\s*=\s*"([^"]+)"/)
  assert.equal(JSON.parse(read("./package.json")).version,android[1])
})

const now="10:00:00"
const task=(id,status="running")=>({type:"tool",name:"run_codex_task",id,status})
const cli=(id,line,stream="stdout")=>({type:"cli",id,stream,line})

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
