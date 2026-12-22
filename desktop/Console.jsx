import React,{useEffect,useMemo,useRef,useState} from "react"
import {Terminal,Copy,Maximize2,Minimize2,ArrowDown,Square,Check} from "lucide-react"
import {display,labels} from "./cli.mjs"
import "./console.css"

const modes={console:"终端",stdout:"原始 JSONL",stderr:"标准错误"}
export function Console({jobs,selected,select,stop}){
  const [mode,change]=useState("console"),[wide,expand]=useState(false),[follow,F]=useState(true)
  const [query,filter]=useState(""),[copied,copy]=useState("")
  const panel=useRef(null)
  const job=jobs.find(t=>t.id===selected)||jobs[0]
  const output=useMemo(()=>{
    const q=query.trim().toLowerCase()
    return (job?.entries||[]).flatMap(entry=>{
      const row=display(entry,mode)
      if(!row||q&&!row[1].toLowerCase().includes(q))return []
      return [{time:entry.time,kind:row[0],text:row[1]}]
    })
  },[job?.entries,mode,query])
  useEffect(()=>{
    if(follow&&panel.current)panel.current.scrollTop=panel.current.scrollHeight
  },[output,follow,wide])
  useEffect(()=>{
    function esc(e){if(e.key==="Escape")expand(false)}
    window.addEventListener("keydown",esc)
    return ()=>window.removeEventListener("keydown",esc)
  },[])
  useEffect(()=>{F(true);filter("")},[job?.id])
  if(!job)return <section className="empty"><Terminal/><b>等待 Codex 任务</b><span>头显委托给这台电脑的 Codex 任务会在这里实时显示。</span></section>
  const live=job.status==="running"
  return <section className={"terminal "+(wide?"wide":"")}>
   <div className="bar">
    <Terminal/>
    <select aria-label="任务会话" value={job.id} onChange={e=>select(e.target.value)}>
      {jobs.map(t=><option value={t.id} key={t.id}>{t.started} · {t.title?.slice(0,70)||"Codex 任务"}</option>)}
    </select>
    <span className={live?"onair":""}>{labels[job.status]||labels.unknown}</span>
    {live&&<button className="stop" onClick={()=>stop(job.id)}><Square/>停止</button>}
    <button title={wide?"还原 (Esc)":"展开终端"} onClick={()=>expand(!wide)}>{wide?<Minimize2/>:<Maximize2/>}</button>
   </div>
   <div className="bar tools">
    {Object.entries(modes).map(([id,text])=><button key={id} className={mode===id?"active":""} onClick={()=>{change(id);filter("");F(true)}}>{text}</button>)}
    <input type="search" placeholder="筛选内容" value={query} onChange={e=>filter(e.target.value)}/>
    <button className={follow?"active":""} onClick={()=>F(!follow)}><ArrowDown/>跟随</button>
    <button title="复制当前视图" onClick={async()=>{
      try{await navigator.clipboard.writeText(output.map(o=>o.text).join("\n"));copy("已复制")}
      catch{copy("复制失败")}
      setTimeout(()=>copy(""),1600)
    }}>{copied==="已复制"?<Check/>:<Copy/>}{copied||"复制"}</button>
   </div>
   <div className="stream" ref={panel} tabIndex={0} onScroll={e=>{
     const el=e.currentTarget
     if(el.scrollHeight-el.scrollTop-el.clientHeight>32)F(false)
   }}>
    {job.trimmed&&<div className="fail">已达到本次运行的显示上限，较早的输出已移除。</div>}
    {output.map((o,i)=><div key={i} className={"entry "+o.kind}>{mode==="console"&&<time>{o.time}</time>}<code>{o.text||" "}</code></div>)}
    {!output.length&&<div className="meta">{query?"未找到匹配内容":live?"等待 CLI 输出…":"该视图暂无输出"}</div>}
    {!live&&job.status!=="done"&&mode==="console"&&!query&&<div className={job.status==="cancelled"?"meta":"fail"}>{job.summary}</div>}
   </div>
   <div className="bar foot">
    <span>{job.commands||0} 条命令</span>
    {job.failures>0&&<span className="fail">{job.failures} 条命令失败</span>}
    {job.code!=null&&<span>CLI 退出码 {job.code}</span>}
    <span>{job.summary?.match(/^\[[\d.]+s\]/)?.[0]}</span>
    <span>最近输出 {job.lastOutput||"—"}</span>
   </div>
  </section>
}
