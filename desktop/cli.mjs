// Keep bounded, per-process scrollback.
export const labels={awaiting_approval:"等待确认",running:"执行中",done:"已完成",cancelled:"已停止",denied:"已拒绝",expired:"审批超时",error:"执行失败",unknown:"结果待确认",unverifiable:"无法核实"}
export const isActiveStatus=status=>status==="running"||status==="awaiting_approval"
const MAX_CHARS=32*1024*1024, MAX_LINES=20000

export function record(tasks,event,time) {
  const current=tasks.find(t=>t.id===event.id)
  if(event.type==="tool"){
    const next={...current,...event,time,started:current?.started||time}
    const rows=[next,...tasks.filter(t=>t.id!==event.id)]
    if(rows.length>100){
      const inactive=rows.findLastIndex(t=>!isActiveStatus(t.status))
      rows.splice(inactive,1) // -1 removes the oldest row if all are active.
    }
    return rows
  }
  if(!current)return tasks
  const entry={time,stream:event.stream,line:event.line}
  const next={...current,entries:[...(current.entries||[]),entry],lastOutput:time}
  if(event.stream==="launch"){
    const launch=JSON.parse(event.line)
    next.title=launch.prompt
    next.stage="正在启动 Codex"
  }
  if(event.stream==="stdout"){
    let data
    try{data=JSON.parse(event.line)}catch{}
    const item=data?.item
    if(data?.type==="turn.started")next.stage="等待 Codex 输出"
    if(item?.type==="command_execution"){
      const command=(item.command||"").split(/\s-Command\s+/i).at(-1)
      if(data.type==="item.started")next.stage="执行中 · "+command
      if(data.type==="item.completed"){
        next.commands=(next.commands||0)+1
        if(item.status==="failed" || (item.exit_code!=null && item.exit_code!==0)){
          next.failures=(next.failures||0)+1
          next.stage="命令失败 · "+command
        }else next.stage="命令结束 · "+command
      }
    }
    if(item?.type==="file_change")next.stage="文件变更 · "+(item.changes||[]).map(c=>c.path).join(", ")
    if(item?.type==="agent_message")next.stage=item.text
  }
  if(event.stream==="exit")next.code=event.line
  const list=tasks.map(t=>t.id===next.id?next:t)
  // Evict oldest inactive buffers first. Keep the task row and make loss explicit.
  let remaining=MAX_CHARS,lines=MAX_LINES
  const priority=[next,...list.filter(t=>t!==next)]
  priority.sort((a,b)=>Number(isActiveStatus(b.status))-Number(isActiveStatus(a.status)))
  for(const t of priority){
    if(!t.entries?.length)continue
    let pos=t.entries.length
    while(pos && lines && t.entries[pos-1].line.length<=remaining){
      remaining-=t.entries[--pos].line.length
      lines--
    }
    if(pos)list[list.indexOf(t)]={...t,entries:t.entries.slice(pos),trimmed:true}
  }
  return list
}

export function display(entry,mode){
  const {stream,line}=entry
  if(mode==="stdout" || mode==="stderr")return stream===mode?[stream,line]:null
  if(stream==="launch"){
    const launch=JSON.parse(line)
    return ["launch",launch.cwd+" > "+launch.command+"\n"+launch.prompt]
  }
  if(stream==="exit")return [line==="0"?"success":"fail","CLI 退出码 "+line]
  if(stream!=="stdout")return [stream,line]
  let data
  try{data=JSON.parse(line)}catch{return ["plain",line]}
  if(!data)return ["plain",line]
  const {item,type}=data
  if(type==="thread.started")return ["meta","会话 "+data.thread_id]
  if(type==="turn.started")return ["meta","开始处理"]
  if(type==="turn.completed")return ["meta","回合结束"+(data.usage?" · 输入 "+data.usage.input_tokens+" / 输出 "+data.usage.output_tokens+" tokens":"")]
  if(type==="turn.failed"||type==="error")return ["fail",data.error?.message||data.message||line]
  if(item?.type==="command_execution"){
    const cmd=item.command||""
    const id=item.id?"["+item.id+"] ":""
    // The unmodified shell invocation stays in the raw stream.
    const command=cmd.match(/^"[^"]*\\(?:pwsh|powershell)\.exe" -NoProfile -Command ([\s\S]+)$/i)?.[1]||cmd
    if(type==="item.started")return ["command",id+"$ "+command]
    const failed=item.status==="failed" || (item.exit_code!=null && item.exit_code!==0)
    const output=item.aggregated_output||""
    return [failed?"fail":"plain",id+(type==="item.completed"?"命令退出码 "+(item.exit_code??item.status):item.status)+"\n"+output]
  }
  if(item?.type==="agent_message")return ["answer",item.text||""]
  if(item?.type==="file_change")return ["command",type+" · "+item.status+"\n"+(item.changes||[]).map(c=>c.kind+" "+c.path).join("\n")]
  return ["plain",line]
}
