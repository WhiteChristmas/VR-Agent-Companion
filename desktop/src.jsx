import {version} from "./package.json"
import React,{useEffect,useState} from "react"
import {createRoot} from "react-dom/client"
import {LayoutGrid,MessageCircle,Layers,Brain,Settings,Glasses,Box,ArrowUpRight,AudioLines,Terminal,Mic,Power,Check,Clock3,ChevronRight,PictureInPicture2,Minus,Plus,Trash2,Radio,Copy,Wifi,ChevronLeft,AlertCircle,LoaderCircle,Sparkles} from "lucide-react"
import {Avatar} from "./Avatar"
import {Console} from "./Console"
import {record,labels} from "./cli.mjs"
import "./styles.css"

// Keep the Windows process pipe independent of the user's console code page.
const send=(type,params={})=>window.chrome.webview.postMessage(JSON.stringify({type,...params})
  .replace(/[^\x00-\x7f]/g,c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0")))
const pages=[["概览",LayoutGrid],["对话",MessageCircle],["任务",Layers],["记忆",Brain],["角色",Box],["设置",Settings],["Codex CLI",Terminal]]
const status={starting:"正在启动",stopped:"服务已停止",listening:"服务运行中"}
const names={run_codex_task:"Codex 任务",run_dev_command:"电脑命令",local_time:"查询时间",read_workspace_file:"读取文件",list_workspace_files:"查看目录",open_on_pc:"打开应用"}
function App(){
  const [selected,select]=useState("")
  function openCli(id){select(id);go(6)}
  function stop(id){if(confirm("停止本次 Codex 任务？已完成的修改会保留。"))send("cancel",{id})}
  const [page,go]=useState(0),[service,S]=useState({type:"starting"}),[clients,C]=useState({}),[tasks,T]=useState([]),[chat,H]=useState([]),[pet,P]=useState({}),[play,animate]=useState(),[memory,M]=useState({items:[]}),[note,N]=useState(""),[auto,A]=useState(false),[mini,B]=useState(false),[warning,W]=useState(""),[copied,copy]=useState(false),[logs,L]=useState([])
  const peers=Object.keys(clients),connected=peers.length>0,online=service.type==="listening"
  const running=tasks.filter(t=>t.status==="running").length
  const jobs=tasks.filter(t=>t.name==="run_codex_task")
  const live=jobs.find(t=>t.status==="running")
  useEffect(()=>{
    const receive=({data:e})=>{
      const time=new Date().toLocaleTimeString("zh-CN",{hour12:false})
      function log(msg){L(old=>[time+"   "+msg,...old].slice(0,100))}
      switch(e.type){
        case "starting": W("");S(e);break
        case "listening":S(e);log("已监听 "+e.address);break
        case "stopped": S(e);C({});P({});M({items:[]});log("服务已停止")
          T(old=>old.map(t=>t.status==="running"?{...t,status:"unknown"}:t));break
        case "status":if(e.state==="connected"){C(old=>({...old,[e.peer]:true}));log("头显已连接 "+e.peer)}break
        case "offline":C(old=>{const next={...old};delete next[e.peer];return next});P({});log("连接已断开 "+e.peer)
          T(old=>old.map(t=>t.peer===e.peer&&t.status==="running"?{...t,status:"unknown"}:t));break
        case "transcript": H(old=>[{...e,time},...old].slice(0,100));break
        case "pet":P(e);break
        case "cli":
        case "tool":T(old=>record(old,e,time));break
        case "facts":M(e);break
        case "warning":W(e.message);log(e.message);break
        case "autorun":A(e.enabled);break
        case "compact":B(e.enabled);break
      }
    }
    window.chrome.webview.addEventListener("message",receive)
    send("ready")
    return ()=>window.chrome.webview.removeEventListener("message",receive)
  },[])
  useEffect(()=>{if(page===3&&service.memory)send("facts")},[page,service,chat])
  const avatar=<Avatar pet={pet} play={play}/>
  const button=<button className="primary" disabled={service.type==="starting"} onClick={()=>{
    if(!online||(!connected&&!running)||confirm("停止服务会断开头显并中断任务，确定继续吗？"))send(online?"stop":"start")
  }}><Power/>{online?"停止服务":"启动服务"}</button>
  const systems=[["语音识别",Mic,service.asr],["语音合成",AudioLines,service.voice],["语言模型",Brain,service.model],["电脑工具",Terminal,online?(service.codex?"Codex CLI":"未找到 Codex"):""]]
  function task(t,detail){
    const Icon=t.status==="done"?Check:t.status==="running"?LoaderCircle:AlertCircle
    if(t.name==="run_codex_task"){
      const hint=t.status==="running"?t.stage||t.summary:t.summary
      return <div key={t.id} className="line jump" onClick={()=>openCli(t.id)}>
        <i className={t.status}><Terminal/></i>
        <div className="cliStage"><b>Codex · {labels[t.status]} {t.failures>0&&<strong>{t.failures} 条命令失败</strong>}</b>
          <span title={hint}>{hint}</span></div>
        <time>{t.started}</time><button className="openCli">查看 CLI</button>
      </div>
    }
    const row=<div className="line"><i className={t.status}><Icon/></i><b>{names[t.name]||t.name}</b><small>{labels[t.status]}</small><time>{t.time}</time><ChevronRight/></div>
    return detail?<details key={t.id}><summary>{row}</summary><pre>{t.summary}</pre></details>:<div className="jump" key={t.id} onClick={()=>go(2)}>{row}</div>
  }
  const empty=<div className="empty"><Layers size={30}/><b>还没有任务</b><span>连上头显后，试着问「现在几点了？」</span></div>
  if(mini)return <div className="mini"><button onClick={()=>send("mini")}><ChevronLeft/>控制台</button>{avatar}
    {live?<button className="caption" onClick={()=>{openCli(live.id);send("mini")}}>Codex · {live.stage||"执行中"}</button>:<b>奶蛙 · {connected?"已连接":status[service.type]}</b>}</div>
  return <><aside><div className="brand"><img src="companion.png" alt=""/><div>VR Agent<small>Companion</small></div></div>
   {[0,1,2,6,3,4,5].map(i=>{const [name,Icon]=pages[i];return <button key={i} className={page===i?"selected":""} onClick={()=>i===6?openCli(live?.id||jobs[0]?.id):go(i)}><Icon/>{name}{i===2&&running>0&&<small>{running}</small>}{i===6&&live&&<Radio/>}</button>})}
   <div className="bottom"><button onClick={()=>send("mini")}><PictureInPicture2/>迷你窗口</button><small>Windows · v{version}</small></div></aside>
   <main><header><h1>{pages[page][0]}</h1><span className={"pill "+(online?"online":"")}><span/>{status[service.type]}</span>
    <button onClick={()=>send("hide")} title="隐藏到系统托盘"><Minus/>收起到托盘</button></header>
    {warning&&<div className="warning" onClick={()=>W("")}>{warning} ×</div>}
    {page===6&&<Console jobs={jobs} selected={selected} select={select} stop={stop}/>}
    {page===0&&<>
      <section className="hero"><div className="orbit"/><Sparkles className="stars"/>{avatar}
        <div className="intro"><div className="tag"><Glasses/> PICO SPACE PRO</div>
        <h2>{connected?"已连接头显":online?"等待头显连接":status[service.type]}</h2>
        <p>{connected?peers.join(" · "):online?"在同一局域网的头显中输入下方地址":service.type==="starting"?"正在检查网络并载入本地模型…":"启动后即可在头显中连接这台电脑"}</p>
        {online&&<button className="ip" onClick={async()=>{try{await navigator.clipboard.writeText(service.address);copy(true);setTimeout(()=>copy(false),1800)}catch{W("请手动复制地址")}}}><Wifi/>{service.address}{copied?<Check/>:<Copy/>}</button>}{!online&&button}</div>
        <button className="name" onClick={()=>go(4)}>奶蛙 <ArrowUpRight/></button>
      </section>
      <div className="split"><section><h3>最近任务<button onClick={()=>go(2)}>全部任务 <ChevronRight/></button></h3>{tasks.length?tasks.slice(0,4).map(t=>task(t,false)):empty}</section>
      <section><h3>服务组件<button onClick={()=>go(5)}><Settings/></button></h3>
      {systems.map(([label,Icon,value])=><div className="line" key={label}><i><Icon/></i>{label}<small title={value}>{value||"—"}</small></div>)}</section></div>
    </>}
    {page===1&&<section><h3>本次运行的对话<button onClick={()=>H([])}>清除显示</button></h3>
    {!chat.length&&<p>连接头显后，这里会同步显示最近 100 条对话。</p>}
    {chat.map((x,i)=><article key={i}><time>{x.time}</time><b>{({user:"你",agent:"奶蛙",system:"系统"})[x.role]||x.role}</b><pre>{x.text}</pre></article>)}</section>}
    {page===2&&<section><h3>任务记录 <small>{running} 个执行中</small></h3>{tasks.length?tasks.map(t=>task(t,true)):empty}</section>}
    {page===3&&<section><h3>项目记忆 <small>{memory.items.length} / 20</small></h3>
    {!service.memory?<p>请先启动本地 Agent 服务。</p>:<>
     <label><input type="checkbox" checked={!!memory.sharing} onChange={e=>send("share",{enabled:e.target.checked})}/>普通对话时允许模型读取这些记忆</label>
     <form onSubmit={e=>{e.preventDefault();if(note.trim()){send("remember",{text:note});N("")}}}><input maxLength={200} value={note} onChange={e=>N(e.target.value)} placeholder="例如，我喜欢简短的回答"/><button className="primary"><Plus/>记住</button></form>
     <p>仅保留最近 20 条，添加第 21 条时会移除最早的一条。</p>
     {memory.items.map(x=><div className="line fact" key={x}>{x}<button title="忘掉" onClick={()=>confirm("忘掉这条记忆？")&&send("forget",{text:x})}><Trash2/></button></div>)}</>}</section>}
    {page===4&&<section className="character"><h3>奶蛙<button onClick={()=>send("mini")}><PictureInPicture2/>迷你窗口</button></h3>{avatar}<p>在电脑上预览动作</p><div className="actions">{Object.entries({wave:"招手",clap:"鼓掌",gaga:"嘎嘎滴辣虾",dance:"跳舞",work:"工作",hug:"抱抱",disco:"蹦迪"}).map(([name,title])=><button key={name} onClick={()=>animate({name})}>{title}</button>)}</div></section>}
    {page===5&&<><section><h3>电脑服务{button}</h3><p>{service.address||status[service.type]} · 仅在可信专用网络中使用，连接方可操作电脑。</p>
     <label><input type="checkbox" checked={auto} onChange={e=>send("autorun",{enabled:e.target.checked})}/>登录 Windows 后自动在托盘启动</label>
     <p>关闭窗口后服务继续运行。要完全退出，请右键点击系统托盘图标。</p></section>
     {service.memory&&<section><h3>模型与声音</h3>
       <form className="prefs" key={[service.model,service.voice,service.preset].join()} onSubmit={e=>{
         e.preventDefault();send("tune",Object.fromEntries(new FormData(e.target)))
       }}>
         {service.configurable&&<label>语言模型<input required maxLength={128} name="model" defaultValue={service.model}/></label>}
         <label>语音合成<select name="voice" defaultValue={service.voice}>
           {service.gemini&&<option value="gemini">Gemini</option>}<option value="windows">Windows</option><option value="off">关闭</option>
         </select></label>
         {service.gemini&&<label>Gemini 音色<input required name="preset" maxLength={128} defaultValue={service.preset}/></label>}
         <button className="primary">应用</button>
       </form>
       <p>仅本次服务生效。请填写当前供应商支持的模型和音色名称。重启后恢复配置文件中的设置。</p>
     </section>}
     <section><h3>运行日志</h3><pre>{logs.join("\n")||"暂无记录"}</pre></section></>}
   </main></>
}
createRoot(document.getElementById("root")).render(<App/>)
