import React,{useEffect,useRef,useState} from "react"
import {createRoot} from "react-dom/client"
import {LayoutGrid,MessageCircle,Layers,Brain,Settings,Glasses,Box,ArrowUpRight,AudioLines,Terminal,Mic,Power,Check,Clock3,ChevronRight,PictureInPicture2,Minus,Plus,Trash2,Radio,Copy,Wifi,ChevronLeft,AlertCircle,LoaderCircle,Sparkles} from "lucide-react"
import {Avatar} from "./Avatar"
import {Console} from "./Console"
import {record,labels,isActiveStatus,taskActionHint} from "./cli.mjs"
import {diagnosticLines,previewLine} from "./diagnostics.mjs"
import {connectionKey,updateClients,headsetRoles,updateTiming,timingLabel,offlineTasks,approvalQueue,pairQueue,matchesMemoryContext,reduceCodexState,connectionSummary,timingProgress,characters,timingRoleNotice,timingExportRisk} from "./connections.mjs"
import "./styles.css"

// Keep the Windows process pipe independent of the user's console code page.
const send=(type,params={})=>window.chrome.webview.postMessage(JSON.stringify({type,...params})
  .replace(/[^\x00-\x7f]/g,c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0")))
const pages=[["概览",LayoutGrid],["对话",MessageCircle],["任务",Layers],["记忆",Brain],["角色",Box],["设置",Settings],["Codex CLI",Terminal]]
const status={starting:"正在启动",stopped:"服务已停止",listening:"服务运行中"}
const voices={windows:"Windows",qwen:"Qwen3-TTS",cosy:"CosyVoice 3",gemini:"Gemini",off:"关闭"}
const build=SAC_BUILD_INFO
function VersionDiagnostics({preview}){
  const [result,setResult]=useState("")
  const lines=diagnosticLines(build,preview)
  useEffect(()=>{
    if(!result)return
    const timer=setTimeout(()=>setResult(""),2400)
    return ()=>clearTimeout(timer)
  },[result])
  async function copy(){
    try{await navigator.clipboard.writeText(lines.join("\n"));setResult("已复制")}
    catch{setResult("请手动复制下方两行")}
  }
  return <section>
    <h3>版本诊断<button onClick={copy} aria-live="polite"><Copy/>{result||"复制诊断"}</button></h3>
    <pre>{lines.join("\n")}</pre>
  </section>
}
function TimingReset({online,state}){
  const [review,setReview]=useState(null)
  // A late playback receipt or a successful export invalidates the old confirmation.
  if(!online||review!==state)return <button type="button" disabled={!online||!state.eventCount} onClick={()=>setReview(state)}>重置本轮</button>
  const risk=timingExportRisk(state)
  return <div className="timing-reset">
    <p role="alert">{risk}重置会清空本轮计时和标记，已导出的文件会保留。</p>
    <button onClick={()=>setReview(null)}>保留本轮</button>
    <button onClick={()=>{setReview(null);send("timing_export_reset")}}>{risk?"确认放弃并重置":"确认重置"}</button>
  </div>
}
function VoiceStudio({service,preview,update}){
  const [voice,setVoice]=useState(service.voice)
  const gpu=voice==="qwen"||voice==="cosy"
  const ready=id=>service.localVoices?.includes(id)
  const busy=preview?.busy
  const fields=form=>Object.fromEntries(new FormData(form))
  return <section>
    <h3>语音工作室 <small>当前 · {voices[service.voice]||service.voice}</small></h3>
    <form className="prefs" onChange={()=>{if(!busy)update(null)}} onSubmit={e=>{
      e.preventDefault();send("tune",fields(e.currentTarget))
    }}>
      <label>合成引擎<select name="voice" value={voice} onChange={e=>setVoice(e.target.value)}>
        {Object.entries(voices).map(([id,title])=>{
          if(id==="gemini"&&!service.gemini)return null
          const missing=(id==="qwen"||id==="cosy")&&!ready(id)
          return <option key={id} value={id} disabled={missing}>{title}{missing?" · 未安装":""}</option>
        })}
      </select></label>
      {voice==="qwen"&&<label>预设音色<select name="qwenVoice" defaultValue={service.qwenVoice}>
        {service.qwenPresets.map(id=><option key={id}>{id}</option>)}
      </select></label>}
      {gpu&&<label>语速与音高<select name="speed" defaultValue={service.speed}>
        {[0.9,1,1.1,1.2].map(x=><option key={x} value={x}>{x} ×</option>)}
      </select></label>}
      {voice==="gemini"&&<label>Gemini 音色<input required name="preset" maxLength={128} defaultValue={service.preset}/></label>}
      {(gpu||voice==="windows")&&<button type="button" disabled={busy||gpu&&!ready(voice)} onClick={e=>{
        update({busy:true});send("audition",fields(e.currentTarget.form))
      }}><AudioLines/>{busy?"正在试听…":"电脑试听"}</button>}
      <button className="primary" disabled={busy||gpu&&!ready(voice)}>应用</button>
    </form>
    <p role="status">{busy?"正在生成并在电脑上播放，首次加载模型需要一些时间。":preview?.error||
      (preview?`${voices[preview.voice]} · 首段 ${preview.first} ms · 合成 ${preview.total} ms · 音频 ${preview.seconds} 秒${preview.peak?" · 模型峰值 "+preview.peak+" MiB":""}`:
      voice==="cosy"?"使用本地参考音频，支持流式播放。":voice==="qwen"?"按句生成。试听不会修改头显的对话设置。":"已保存的引擎与音色选择会在重启后保持生效。")}</p>
    {(!ready("qwen")||!ready("cosy"))&&<p>本地模型需单独安装。请查看 README 中的 Voice Studio。</p>}
  </section>
}
function CredentialsPanel({online,credentials,status,onClearStatus}){
  const [geminiKey,setGeminiKey]=useState("")
  const [llmUrl,setLlmUrl]=useState(credentials?.llmUrl||"")
  const [llmKey,setLlmKey]=useState("")
  const [llmModel,setLlmModel]=useState(credentials?.llmModel||"gemini-3.1-flash-lite")
  useEffect(()=>{
    setLlmUrl(credentials?.llmUrl||"")
    setLlmModel(credentials?.llmModel||"gemini-3.1-flash-lite")
  },[credentials?.llmUrl,credentials?.llmModel])
  const srcLabel=s=>s==="desktop"?"（本机加密）":s==="env"?"（来自 bridge/.env）":""
  const geminiSummary=credentials?.geminiKeySet?`已配置 ${credentials.geminiKeyHint||""}${srcLabel(credentials.geminiKeySource)}`:"未配置"
  const llmSummary=credentials?.llmKeySet?`已配置 ${credentials.llmKeyHint||""}${srcLabel(credentials.llmKeySource)}`:"未配置"
  function save(e){
    e.preventDefault()
    if(!online)return
    onClearStatus()
    send("save_credentials",{
      geminiApiKey:geminiKey,
      llmUrl,
      llmKey,
      llmModel,
    })
    setGeminiKey("")
    setLlmKey("")
  }
  return <section><h3>模型与 API 密钥</h3>
    <p>Gemini Key：{geminiSummary} · 兼容接口 Key：{llmSummary}</p>
    <form className="prefs" onSubmit={save}>
      <label>Gemini API Key<input type="password" autoComplete="off" maxLength={512} value={geminiKey} disabled={!online} onChange={e=>setGeminiKey(e.target.value)} placeholder="留空则保持当前密钥不变"/></label>
      <label>模型名称<input maxLength={128} value={llmModel} disabled={!online} onChange={e=>setLlmModel(e.target.value)} placeholder="gemini-3.1-flash-lite"/></label>
      <label>兼容接口 URL（可选）<input maxLength={512} value={llmUrl} disabled={!online} onChange={e=>setLlmUrl(e.target.value)} placeholder="https://.../v1/chat/completions"/></label>
      <label>兼容接口 Key（可选）<input type="password" autoComplete="off" maxLength={512} value={llmKey} disabled={!online} onChange={e=>setLlmKey(e.target.value)} placeholder="留空则保持当前密钥不变"/></label>
      <button className="primary" disabled={!online}>保存并生效</button>
      {credentials?.geminiKeySource==="desktop"&&<button type="button" disabled={!online} onClick={()=>{if(confirm("清除本机保存的 Gemini API Key？"))send("save_credentials",{clearGeminiKey:true})}}>清除 Gemini Key</button>}
      {credentials?.llmKeySource==="desktop"&&<button type="button" disabled={!online} onClick={()=>{if(confirm("清除本机保存的兼容接口 Key？"))send("save_credentials",{clearLlmKey:true})}}>清除兼容 Key</button>}
    </form>
    {status&&<p role="status">{status}</p>}
    <p>密钥使用 Windows 系统 DPAPI 加密保存于本机用户目录，不写入仓库，也不向头显或子命令透传。配置 Gemini Key 后，下方「语音工作室」会显示 Gemini 引擎。</p>
  </section>
}
const names={run_codex_task:"Codex 任务",run_dev_command:"电脑命令",local_time:"查询时间",read_workspace_file:"读取文件",list_workspace_files:"查看目录",open_on_pc:"打开应用"}
function PairApproval({request,count}){
  const [reviewed,review]=useState(false)
  const [sent,lock]=useState(false)
  function decide(allow){
    if(sent || (allow && !reviewed))return
    lock(true)
    send("pair_decision",{id:request.id,allow})
  }
  return <section className="approval" aria-label="设备配对确认">
    <h3>允许新设备配对？ <small>{request.peer} · 待确认 {count} 项</small></h3>
    <p>核对设备名称与 6 位配对码。{request.expiresIn||60} 秒内未确认将自动过期。</p>
    <pre dir="ltr">配对码：{request.code}{"\n"}{request.fingerprint?"电脑指纹："+request.fingerprint+"\n":""}设备名称：{request.deviceName}{"\n"}设备 ID：{request.deviceId}{"\n"}来源地址：{request.peer}</pre>
    <div><label><input type="checkbox" checked={reviewed} onChange={e=>review(e.target.checked)}/> 我已核对设备与配对码</label>
      <button disabled={sent} onClick={()=>decide(false)}>拒绝</button>
      <button className="primary" disabled={sent||!reviewed} onClick={()=>decide(true)}>同意配对</button>
    </div>
  </section>
}
function Approval({request,count}){
  const [reviewed,review]=useState(false)
  const [sent,lock]=useState(false)
  const canTrustWorkspace=Boolean(request.canTrustWorkspace) || ((request.name==="list_workspace_files"||request.name==="read_workspace_file")&&!request.sensitive)
  function decide(allow,trustMode=null){
    if(sent || (allow && !reviewed))return
    lock(true)
    send("approval_decision",trustMode?{id:request.id,allow,trustMode}:{id:request.id,allow})
  }
  return <section className="approval" aria-label="电脑操作确认">
    <h3>允许{names[request.name]||request.name}？ <small>{request.deviceName?request.deviceName+" · "+request.peer:request.peer} · 待确认 {count} 项</small></h3>
    <p>{request.sensitive?"涉及敏感路径或越界路径，需逐次确认。":"核对来源和全部参数。"}60 秒内未确认将自动拒绝。</p>
    <pre dir="ltr">{request.workspace}{"\n"}{request.name}{"\n"}{request.arguments}</pre>
    <div><label><input type="checkbox" checked={reviewed} onChange={e=>review(e.target.checked)}/> 我已核对本次操作</label>
      <button disabled={sent} onClick={()=>decide(false)}>拒绝</button>
      {canTrustWorkspace&&<button disabled={sent||!reviewed} onClick={()=>decide(true,"workspace")}>允许并切换工作区放开</button>}
      <button className="primary" disabled={sent||!reviewed} onClick={()=>decide(true)}>允许一次</button>
    </div>
  </section>
}
const policyLabels={strict:"逐次确认",workspace:"工作区放开",full:"完全放开"}
const policyDescriptions={
  strict:"所有文件读取、目录、命令、打开应用与 Codex 任务均需在电脑端逐次确认。",
  workspace:"自动放行工作区普通文件读写、目录查看、Codex 任务（workspace-write）与非高危命令；.env、密钥、数据库、越界路径、打开应用与扩展工具仍需确认。",
  full:"已配对头显可直接执行全部已声明工具（含打开应用、电脑命令与 Codex）；高危系统破坏命令与越界路径仍会硬性拦截，仅限可信专用网络使用。"
}

function App(){
  const [pairPending,setPairPending]=useState([])
  const [devices,setDevices]=useState([])
  const [codexState,setCodexState]=useState({online:false,info:null,checking:false,reqId:0})
  const codexInfo=codexState.info
  const codexReqRef=useRef(0)
  function checkCodex(){
    const reqId=++codexReqRef.current
    setCodexState(old=>reduceCodexState(old,{type:"check_codex_start",reqId}))
    send("check_codex",{reqId})
  }
  const [proactive,setProactive]=useState({enabled:false,quietStart:"22:00",quietEnd:"08:00",dailyLimit:2,minIntervalSec:3600,snoozedUntil:0})
  const [credentials,setCredentials]=useState(null)
  const [credStatus,setCredStatus]=useState("")
  const [timingExport,setTimingExport]=useState({enabled:false,mode:"warm",nextSentence:1,armed:null,recordedCount:0,eventCount:0,counts:{cold:0,warm:0,barge_in:0},lastExportPath:null})
  const timingNotice=timingRoleNotice(timingExport)
  const timingRisk=timingExportRisk(timingExport)
  const timingUpdated=timingExport.lastExportEventCount!=null&&timingExport.eventCount>timingExport.lastExportEventCount
  const [toolPolicy,setToolPolicy]=useState("workspace")
  function changeToolPolicy(mode){
    if(!online||mode===toolPolicy)return
    if(mode==="full"&&!confirm("完全放开后，已配对头显可直接执行电脑命令、打开应用、读取文件及运行 Codex 任务（仍拦截高危系统破坏命令与越界路径）。仅在可信专用网络使用，确定切换？"))return
    send("set_tool_policy",{mode})
  }
  const [timingMode,setTimingMode]=useState("warm")
  const [timingSentence,setTimingSentence]=useState(1)
  function toggleTiming(e){
    if(e.target.checked)send("timing_export_start",{mode:timingMode,sentence:Number(timingSentence)||1})
    else if(!timingExport.pendingCount||confirm("仍有播放回执等待接收，关闭后将无法补录。确定关闭吗？"))send("timing_export_stop")
  }
  const [pending,setPending]=useState([])
  const [previewRole,choosePreview]=useState(()=>Object.hasOwn(characters,localStorage.getItem("role"))?localStorage.getItem("role"):"naiwa")
  const [modelPreview,setModelPreview]=useState(null)
  const modelFile=previewRole==="naiwa"?"avatar.glb":previewRole+".glb"
  const currentModel=modelPreview?.file===modelFile?modelPreview:{file:modelFile,phase:"loading"}
  const title=characters[previewRole]
  function selectRole(id){choosePreview(id);localStorage.setItem("role",id)}
  const [latency,measure]=useState(null)
  const [preview,update]=useState(null)
  const [selected,select]=useState("")
  function openCli(id){select(id);go(6)}
  function stop(id){
    if(confirm("停止本次 Codex 任务？已完成的修改会保留。")){
      T(old=>old.map(t=>t.id===id?{...t,status:"cancelling",cancelRequested:true}:t))
      send("cancel",{id})
    }
  }
  const [page,go]=useState(0),[service,S]=useState({type:"starting"}),[clients,C]=useState({}),[tasks,T]=useState([]),[chat,H]=useState([]),[pet,P]=useState({}),[memory,M]=useState({items:[]}),[note,N]=useState(""),[auto,A]=useState(false),[mini,B]=useState(false),[warning,W]=useState(""),[copied,copy]=useState(false),[logs,L]=useState([])
  const peers=[...new Set(Object.values(clients).map(c=>c.peer))],connected=peers.length>0,online=service.type==="listening"
  const running=tasks.filter(t=>isActiveStatus(t.status)).length
  const jobs=tasks.filter(t=>t.name==="run_codex_task"&&!t.archived)
  const live=jobs.find(t=>isActiveStatus(t.status))
  useEffect(()=>{
    const receive=({data:e})=>{
      const time=new Date().toLocaleTimeString("zh-CN",{hour12:false})
      function log(msg){L(old=>[time+"   "+msg,...old].slice(0,100))}
      if(["approval","approval_end","starting","stopped"].includes(e.type))setPending(old=>approvalQueue(old,e))
      if(["pair_request","pair_request_end","starting","stopped"].includes(e.type))setPairPending(old=>pairQueue(old,e))
      switch(e.type){
        case "paired_devices":setDevices(e.items||[]);break
        case "codex_info":setCodexState(old=>reduceCodexState(old,e));break
        case "proactive_config":if(e.config)setProactive(e.config);break
        case "timing_export_state":if(e.state){setTimingExport(e.state);setTimingMode(e.state.mode||"warm");setTimingSentence(e.state.nextSentence||1)}break
        case "character":C(old=>updateClients(old,e));measure(old=>updateTiming(old,e));break
        case "audition":update(e);break
        case "timing":measure(old=>updateTiming(old,e));break
        case "starting": C({});measure(null);update(null);W("");setCodexState(old=>reduceCodexState(old,e));S(e);break
        case "listening":
          if(["strict","workspace","full"].includes(e.toolPolicy))setToolPolicy(e.toolPolicy)
          if(e.credentials)setCredentials(e.credentials)
          S(e);setCodexState(old=>reduceCodexState(old,e));log("已监听 "+e.address);break
        case "credentials_saved":
          if(e.credentials)setCredentials(e.credentials)
          if(e.message)setCredStatus(e.message)
          break
        case "tool_policy":
          if(["strict","workspace","full"].includes(e.mode))setToolPolicy(e.mode)
          break
        case "stopped": setTimingExport({enabled:false});S(e);C({});P({});M({items:[]});setDevices([]);measure(null);setCodexState(old=>reduceCodexState(old,e));log("服务已停止")
          T(old=>old.map(t=>isActiveStatus(t.status)?{...t,status:"unknown"}:t));break
        case "status":
          C(old=>updateClients(old,e))
          if(e.state==="connected")log("头显已连接 "+e.peer)
          break
        case "offline":
          C(old=>updateClients(old,e))
          measure(old=>updateTiming(old,e))
          P(old=>connectionKey(old)===connectionKey(e)?{}:old)
          log("连接已结束 "+e.peer)
          T(old=>offlineTasks(old,e));break
        case "transcript": H(old=>[{...e,time,name:characters[e.character]||"奶蛙"},...old].slice(0,100));break
        case "pet":P(e);break
        case "cli":
        case "tool":T(old=>record(old,e,time));break
        case "facts":if(matchesMemoryContext(memoryCtx.current,e))M(e);break
        case "share_preview_result":if(matchesMemoryContext(memoryCtx.current,e))setSharePreview(e.preview||null);break
        case "task_continuation_prepared":
          if(e.task)W(`任务「${e.task.name}」已准备继续，重新执行前请在头显端重新发起并完成电脑审批。`);
          break
        case "task_history":
          T(old=>{
            const seen=new Set(old.map(t=>t.id))
            const extra=(e.items||[]).filter(t=>!seen.has(t.id)).map(t=>({...t,archived:true,time:(t.updatedAt||"").slice(0,19).replace("T"," "),started:(t.startedAt||"").slice(0,19).replace("T"," ")}))
            return extra.length?[...old,...extra].slice(0,100):old
          });break
        case "warning":W(e.message);log(e.message);break
        case "autorun":A(e.enabled);break
        case "compact":B(e.enabled);break
      }
    }
    window.chrome.webview.addEventListener("message",receive)
    send("ready")
    return ()=>window.chrome.webview.removeEventListener("message",receive)
  },[])
  const [memoryRole,setMemoryRole]=useState("naiwa")
  const [memoryDevice,setMemoryDevice]=useState("")
  const [shareTarget,setShareTarget]=useState("whale")
  const [shareText,setShareText]=useState("")
  const [sharePreview,setSharePreview]=useState(null)
  const memoryReqRef=useRef(0)
  const memoryCtx=useRef({deviceId:"",character:"naiwa",reqId:0})
  useEffect(()=>{
    if(!devices.length){
      if(memoryDevice)setMemoryDevice("")
      return
    }
    if(!devices.some(d=>d.deviceId===memoryDevice)){
      setMemoryDevice(devices[0].deviceId)
      setSharePreview(null)
    }
  },[devices,memoryDevice])
  function sendMemory(kind,params={}){
    const reqId=++memoryReqRef.current
    memoryCtx.current={deviceId:memoryDevice,character:memoryRole,reqId}
    send(kind,{deviceId:memoryDevice,character:memoryRole,reqId,...params})
  }
  useEffect(()=>{
    if(page===3&&service.memory){
      setSharePreview(null)
      sendMemory("facts")
    }
  },[page,service,chat,memoryRole,memoryDevice])
  const avatar=<Avatar key={previewRole} onPreview={setModelPreview} modelFile={modelFile} pet={pet}/>
  const conn=connectionSummary({service,connected,peers,clients,codex:codexState,pairPendingCount:pairPending.length,pendingCount:pending.length})
  const button=<button className="primary" disabled={service.type==="starting"} onClick={()=>{
    if(!online)return send("start")
    const warning=timingRisk?timingRisk+"停止服务后未保存的计时将丢失。\n":""
    if((connected||running||warning)&&!confirm(warning+"停止服务会断开头显并中断任务，确定继续吗？"))return
    send("stop")
  }}><Power/>{online?"停止服务":"启动服务"}</button>
  const systems=[["语音识别",Mic,service.asr],["语音合成",AudioLines,voices[service.voice]||service.voice],["语言模型",Brain,service.model],["电脑工具",Terminal,online?(codexState.checking?"正在检测 Codex…":codexInfo?.available?(codexInfo.version?"Codex "+codexInfo.version:"Codex CLI"):"未找到可用 Codex"):""]]
  function task(t,detail){
    const Icon=t.status==="done"?Check:t.status==="awaiting_approval"?Clock3:t.status==="running"?LoaderCircle:AlertCircle
    if(t.name==="run_codex_task"&&!t.archived){
      const hint=isActiveStatus(t.status)?t.stage||t.summary:t.summary
      const nextAction=taskActionHint(t)
      return <div key={t.id} className="line jump" onClick={()=>openCli(t.id)}>
        <i className={t.status}><Terminal/></i>
        <div className="cliStage"><b>Codex · {labels[t.status]||t.status} {t.failures>0&&<strong>{t.failures} 条命令失败</strong>}</b>
          <span title={hint}>{hint}{nextAction?" · "+nextAction:""}</span></div>
        <time>{t.started}</time><button className="openCli">查看 CLI</button>
      </div>
    }
    const nextAction=taskActionHint(t)
    const row=<div className="line"><i className={t.status}><Icon/></i><b>{names[t.name]||t.name}</b><small>{labels[t.status]||t.status}</small><time>{t.time}</time><ChevronRight/></div>
    return detail?<details key={t.id}><summary>{row}</summary>{nextAction&&<p>{nextAction}</p>}<pre>{t.summary}</pre>{t.requiresApproval&&<button onClick={()=>send("continue_task",{taskId:t.id,deviceId:t.deviceId||""})}>准备继续（需重新审批）</button>}</details>:<div className="jump" key={t.id} onClick={()=>go(2)}>{row}</div>
  }
  const empty=<div className="empty"><Layers size={30}/><b>还没有任务</b>
    <span>连接自检（仅测试基础工具，不创建 Codex 作业）：问「现在几点了？」</span>
    <span>{online&&codexInfo&&!codexInfo.available?"当前未检测到可用 Codex CLI，请先在设置中检测后再发起电脑任务。":"只读 Codex 示例：「只读 README，概括项目用途，不修改文件」· 在顶部卡片审批，在 Codex CLI 页看输出。"}</span>
    {online&&codexInfo&&!codexInfo.available&&<button onClick={()=>go(5)}>前往设置检测 Codex CLI</button>}
  </div>
  if(mini)return <div className="mini"><button onClick={()=>send("mini")}><ChevronLeft/>控制台</button>{avatar}
    {pairPending.length?<button className="caption" onClick={()=>send("mini")}>有新设备等待配对</button>:pending.length?<button className="caption" onClick={()=>send("mini")}>有电脑操作待确认</button>:live?<button className="caption" onClick={()=>{openCli(live.id);send("mini")}}>Codex · {live.stage||"执行中"}</button>:<b>{title} · {connected?"已连接":status[service.type]}</b>}</div>
  return <><aside><div className="brand"><img src="companion.png" alt=""/><div>Space Agent<small>Companion</small></div></div>
   {[0,1,2,6,3,4,5].map(i=>{const [name,Icon]=pages[i];return <button key={i} className={page===i?"selected":""} onClick={()=>i===6?openCli(live?.id||jobs[0]?.id):go(i)}><Icon/>{name}{i===2&&running>0&&<small>{running}</small>}{i===6&&live&&<Radio/>}</button>})}
   <div className="bottom"><button onClick={()=>send("mini")}><PictureInPicture2/>迷你窗口</button><small>Windows · v{build.version}</small></div></aside>
   <main><header><h1>{pages[page][0]}</h1><span className={"pill "+(online?"online":"")}><span/>{status[service.type]}</span>
    {online&&toolPolicy==="full"&&<span className="pill warn"><span/>权限：完全放开</span>}
    <button onClick={()=>send("hide")} title="隐藏到系统托盘"><Minus/>收起到托盘</button></header>
    {pairPending.length>0&&<PairApproval key={pairPending[0].id} request={pairPending[0]} count={pairPending.length}/>}
    {pending.length>0&&<Approval key={pending[0].id} request={pending[0]} count={pending.length}/>}
    {warning&&<div className="warning" onClick={()=>W("")}>{warning} ×</div>}
    {page===6&&<Console jobs={jobs} selected={selected} select={select} stop={stop}/>}
    {page===0&&<>
      <section className="hero"><div className="orbit"/><Sparkles className="stars"/>{avatar}
        <div className="intro"><div className="tag"><Glasses/> PICO SPACE PRO</div>
        <h2>{conn.headline}</h2>
        <p>{conn.detail}</p>
        <p>{conn.nextStep}</p>
        {online&&<button className="ip" onClick={async()=>{try{await navigator.clipboard.writeText(service.address);copy(true);setTimeout(()=>copy(false),1800)}catch{W("请手动复制地址")}}}><Wifi/>{service.address}{copied?<Check/>:<Copy/>}</button>}{!online&&button}
        {online&&conn.isLoopbackPreview&&<p>提示：本机回环地址仅限当前电脑预览，请勿填入独立头显。</p>}
        {online&&service.tls&&service.fingerprint&&<p>TLS 加密 · 指纹 {service.fingerprint}</p>}</div>
        <button className="name" onClick={()=>go(4)}>{title} <ArrowUpRight/></button>
      </section>
      <div className="split"><section><h3>最近任务<button onClick={()=>go(2)}>全部任务 <ChevronRight/></button></h3>{tasks.length?tasks.slice(0,4).map(t=>task(t,false)):empty}</section>
      <section><h3>服务组件<button onClick={()=>go(5)}><Settings/></button></h3>
      {systems.map(([label,Icon,value])=><div className="line" key={label}><i><Icon/></i>{label}<small title={value}>{value||"—"}</small></div>)}</section></div>
    </>}
    {page===1&&<section><h3>本次运行的对话<button onClick={()=>H([])}>清除显示</button></h3>
    {latency&&<p role="status">{timingLabel(latency)} · {latency.total} ms{latency.playback==null?" · 等待头显播放回执":""}{latency.endpoint!=null?" · 端点 "+latency.endpoint+" ms":""} · {latency.asr==null?"文字输入":"识别 "+latency.asr+" ms"} · 首句 {latency.firstSentence??latency.thinking} ms · 合成 {latency.synthesis} ms{latency.send!=null?" · 发送 "+latency.send+" ms":""}{latency.playback!=null?" · 头显播放 "+latency.playback+" ms":""}</p>}
    {!chat.length&&<p>连接头显后，这里会同步显示最近 100 条对话。</p>}
    {chat.map((x,i)=><article key={i}><time>{x.time}</time><b>{({user:"你",agent:x.name,system:"系统"})[x.role]||x.role}</b><pre>{x.text}</pre></article>)}</section>}
    {page===2&&<section><h3>任务记录 <small>{running} 个执行中</small></h3>{tasks.length?tasks.map(t=>task(t,true)):empty}</section>}
    {page===3&&<section><h3>分角色记忆 <small>{characters[memoryRole]} · {memory.items.length} / 20</small></h3>
    {!service.memory?<p>请先启动本地 Agent 服务。</p>:<>
     <div className="roster">
      {devices.length>0?<label>已配对设备<select value={memoryDevice} onChange={e=>{setMemoryDevice(e.target.value);setSharePreview(null);M({items:[]})}}>
       {devices.map(d=><option key={d.deviceId} value={d.deviceId}>{d.deviceName}（{d.deviceId.slice(0,8)}）</option>)}
      </select></label>:<p>未配对头显 · 本机分区（不会自动合并到后续配对设备）</p>}
      <div role="group" aria-label="记忆角色">
       {Object.entries(characters).map(([id,label])=><button key={id} aria-pressed={memoryRole===id} onClick={()=>{setMemoryRole(id);setSharePreview(null);M({items:[]})}}>{label}</button>)}
      </div>
     </div>
     <label><input type="checkbox" checked={!!memory.sharing} onChange={e=>sendMemory("share",{enabled:e.target.checked})}/>普通对话时允许{characters[memoryRole]}读取该设备的私有记忆与收到的共享摘要</label>
     <form onSubmit={e=>{e.preventDefault();if(note.trim()){sendMemory("remember",{text:note});N("")}}}><input maxLength={200} value={note} onChange={e=>N(e.target.value)} placeholder={`给${characters[memoryRole]}添加一条记忆`}/><button className="primary"><Plus/>记住</button></form>
     <p>记忆按工作区、已配对设备和角色隔离。仅保留最近 20 条。</p>
     {(memory.records||memory.items.map(x=>({fact:x,source:"legacy",createdAt:"",purpose:"general"}))).map(r=><div className="line fact" key={r.id??r.fact}>
      <div className="cliStage"><b>{r.fact}</b>
       <span>来源：{r.source||"voice"}{r.createdAt?" · "+r.createdAt.slice(0,10):""} · 用途：{r.purpose||"general"}</span></div>
      <button title="修改" onClick={()=>{const next=prompt("修改记忆",r.fact);if(next&&next.trim()&&next.trim()!==r.fact)sendMemory("edit_fact",{oldText:r.fact,newText:next.trim()})}}>修改</button>
      <button title="忘掉" onClick={()=>confirm("忘掉这条记忆？")&&sendMemory("forget",{text:r.fact})}><Trash2/></button>
     </div>)}</>}
    {service.memory&&<>
     <h3>跨角色明确分享</h3>
     <p>默认仅当前角色可见。分享前先预览脱敏摘要，禁止写入原始对话、照片、密钥或 CLI 原文。</p>
     <form className="prefs" onSubmit={e=>{e.preventDefault();const target=shareTarget===memoryRole?Object.keys(characters).find(k=>k!==memoryRole):shareTarget;sendMemory("share_preview",{target,summary:shareText})}}>
      <label>目标角色<select value={shareTarget===memoryRole?Object.keys(characters).find(k=>k!==memoryRole):shareTarget} onChange={e=>{setShareTarget(e.target.value);setSharePreview(null)}}>
       {Object.entries(characters).filter(([id])=>id!==memoryRole).map(([id,label])=><option key={id} value={id}>{label}</option>)}
      </select></label>
      <label>摘要内容<input maxLength={240} value={shareText} onChange={e=>{setShareText(e.target.value);setSharePreview(null)}} placeholder="例如：已修复配对超时并完成本地测试"/></label>
      <button type="submit">预览分享</button>
     </form>
     {sharePreview&&<div className={sharePreview.ok?"":"warning"}>
      <p>{sharePreview.ok?`预览（${characters[sharePreview.sourceCharacter]} → ${characters[sharePreview.targetCharacter]}）：${sharePreview.summary}`:sharePreview.blockedReason}</p>
      {sharePreview.ok&&<button className="primary" onClick={()=>{sendMemory("share_confirm",{target:sharePreview.targetCharacter,summary:sharePreview.summary});setSharePreview(null);setShareText("")}}>确认分享</button>}
     </div>}
     {(memory.shares||[]).map(s=><div className="line fact" key={s.id}>
      <div className="cliStage"><b>{characters[s.sourceCharacter]||s.sourceCharacter} → {characters[s.targetCharacter]||s.targetCharacter}</b>
       <span>{s.summary}</span></div>
      <button onClick={()=>sendMemory("share_revoke",{shareId:s.id})}>撤销</button>
     </div>)}
    </>}</section>}
    {page===4&&<section className={"character "+previewRole}>
      <div className="roster"><div role="group" aria-label="电脑本地预览角色">
        {Object.entries(characters).map(([id,label])=><button key={id} aria-pressed={previewRole===id} onClick={()=>selectRole(id)}>{label}</button>)}
      </div><button onClick={()=>send("mini")}><PictureInPicture2/>迷你窗口</button></div>
      <p>电脑预览 · {characters[previewRole]}　头显对话 · {headsetRoles(clients)}。切换预览不会改变头显的角色、音色或记忆。</p>
      {avatar}
      {previewRole==="whale" && <p>设定：蓝发鲸鱼娘 · 推理硬核、爱白米饭、嘴硬不认大肥鱼。试试对她说「大肥鱼」「事已至此」「摸鱼」。</p>}
      <p role="status">{previewLine(build,currentModel)}</p>
      {currentModel.phase==="ready"&&<p>{currentModel.stationary?"静态展示时仍保留聆听、思考、回复状态与字幕。":"动作随对话自动变化，无需手动选择。"}</p>}
      {currentModel.portrait && previewRole!=="naiwa" && <p>{previewRole==="whale"?"鲸鱼娘原型 上善无形 · ":""}设计 ZipZipPipe · 3D {currentModel.vrm?"ニケ（Nike）":"改编 AI Girls 3D"}</p>}
    </section>}
    {page===5&&<><section><h3>电脑服务{button}</h3><p>{service.address||status[service.type]} · 仅在可信专用网络中使用，连接方可操作电脑。</p>
     <label><input type="checkbox" checked={auto} onChange={e=>send("autorun",{enabled:e.target.checked})}/>登录 Windows 后自动在托盘启动</label>
     <p>关闭窗口后服务继续运行。要完全退出，请右键点击系统托盘图标。</p></section>
     <VersionDiagnostics preview={modelPreview}/>
     <section><h3>已配对设备 <small>{devices.length} 台</small></h3>
      <p>未配对头显无法读取记忆、照片、任务或控制电脑。{service.tls?`当前使用 TLS 加密传输（指纹 ${service.fingerprint}）。`:"当前未启用 TLS 加密。"}凭据通过 Windows 系统安全存储（DPAPI）保存。</p>
      {!devices.length?<p>{online?"暂无已配对设备。在头显发起连接时，上方会弹出配对确认卡片。":"启动服务后可查看和管理已配对设备。"}</p>:
       devices.map(d=><div className="line" key={d.deviceId}>
        <i><Glasses/></i>
        <div className="cliStage"><b>{d.deviceName} <small>{d.deviceId.slice(0,8)}</small></b>
         <span>{d.lastPeer||"—"} · {d.online?"在线":"离线"}</span></div>
        <button onClick={()=>{if(confirm(`撤销「${d.deviceName}」的配对？该设备会立即断开，需要重新配对才能连接。`))send("revoke_device",{deviceId:d.deviceId})}}>撤销配对</button>
       </div>)}
     </section>
     <section><h3>电脑操作权限 <small>当前：{policyLabels[toolPolicy]||toolPolicy}</small></h3>
      <div className="roster"><div role="group" aria-label="电脑操作权限">
        {["strict","workspace","full"].map(mode=><button key={mode} disabled={!online} aria-pressed={toolPolicy===mode} onClick={()=>changeToolPolicy(mode)}>{policyLabels[mode]}</button>)}
      </div></div>
      <p>{policyDescriptions[toolPolicy]} 设置会保存在本机，重启后生效。</p>
     </section>
     <CredentialsPanel online={online} credentials={credentials} status={credStatus} onClearStatus={()=>setCredStatus("")}/>
     {service.memory&&<VoiceStudio key={[service.voice,service.preset,service.speed,service.qwenVoice,service.gemini].join()} service={service} preview={preview} update={update}/>}
     <section><h3>Codex CLI <button disabled={!online||codexState.checking} onClick={checkCodex}>{codexState.checking?"检测中…":"重新检测"}</button></h3>
      {!online?<p>启动服务后检测本机 Codex CLI 路径与版本。</p>:
       codexState.checking?<p>正在只读探测 Codex CLI 版本号…</p>:
       !codexInfo?<p>暂无检测结果，请点击「重新检测」。</p>:
       !codexInfo.available?<><p>{codexInfo.error||"未检测到可用的 Codex CLI。请安装并加入 PATH，或设置环境变量 CODEX_PATH 后重新检测。"}</p>
        {codexInfo.path&&<pre dir="ltr">{codexInfo.path}</pre>}
        <p>缺失或不可用不影响普通语音与文字对话。</p></>:<>
        <p>状态：可用 · 版本：{codexInfo.version||"未知版本"} · 来源：{({env:"环境变量",path:"PATH",store:"应用商店",npm:"npm"})[codexInfo.source]||codexInfo.source}</p>
        <pre dir="ltr">{codexInfo.path}</pre>
        {codexInfo.warning&&<p>{codexInfo.warning}</p>}
       </>}
      {online&&codexInfo?.candidates?.length>0&&(codexInfo.candidates.length>1||!codexInfo.available)&&<details><summary>全部候选（{codexInfo.candidates.length}）</summary>
       <pre dir="ltr">{codexInfo.candidates.map(c=>`${c.source}: ${c.path} (${c.valid===false?("无效：" + (c.error||"检测失败")):(c.version||"未知版本")})`).join("\n")}</pre></details>}
      <p>检测仅查询版本号，不会执行任何任务，也不代表账号已登录或具备执行权限。</p>
     </section>
     <section><h3>主动陪伴边界</h3>
      <p>默认关闭。开启后在安静时段、专注、勿扰、通话或已拒绝时不会插话；跨午夜、重启和多设备同一事件只提醒一次。</p>
      <label><input type="checkbox" disabled={!service.memory} checked={!!proactive.enabled} onChange={e=>send("proactive_update",{enabled:e.target.checked})}/>允许低频主动提醒</label>
      <form className="prefs" key={[proactive.quietStart,proactive.quietEnd,proactive.dailyLimit].join("|")} onSubmit={e=>{
        e.preventDefault()
        const fd=new FormData(e.currentTarget)
        send("proactive_update",{quietStart:String(fd.get("quietStart")||"22:00"),quietEnd:String(fd.get("quietEnd")||"08:00"),dailyLimit:Number(fd.get("dailyLimit")||2)})
      }}>
        <label>安静开始<input type="time" name="quietStart" defaultValue={proactive.quietStart} disabled={!service.memory}/></label>
        <label>安静结束<input type="time" name="quietEnd" defaultValue={proactive.quietEnd} disabled={!service.memory}/></label>
        <label>每日上限<input type="number" name="dailyLimit" min="0" max="20" defaultValue={proactive.dailyLimit} disabled={!service.memory}/></label>
        <button className="primary" disabled={!service.memory}>保存边界</button>
        <button type="button" disabled={!service.memory} onClick={()=>send("proactive_snooze",{minutes:30})}>稍后 30 分钟</button>
        <button type="button" disabled={!service.memory} onClick={()=>send("proactive_snooze",{minutes:60})}>稍后 1 小时</button>
      </form>
      {proactive.snoozedUntil>Date.now()/1000&&<p>已暂停提醒至 {new Date(proactive.snoozedUntil*1000).toLocaleTimeString("zh-CN",{hour12:false})}。</p>}
     </section>
     <section><h3>08c 语音计时导出 <small>{timingExport.enabled?"已开启":"已关闭"}</small></h3>
      {online&&timingNotice&&<p role="status">{timingNotice}</p>}
      {online&&timingExport.recordedCount>0&&<p role="status">{timingProgress(timingExport)}</p>}
      <label><input type="checkbox" disabled={!online} checked={!!timingExport.enabled} onChange={toggleTiming}/>启用本地计时导出（08c）</label>
      <div className="prefs timing-controls">
        <label>场景<select disabled={!online||!timingExport.enabled} value={timingMode} onChange={e=>setTimingMode(e.target.value)}>
          <option value="cold">冷启动 (cold)</option>
          <option value="warm">热启动 (warm)</option>
          <option value="barge_in">打断恢复 (barge_in)</option>
        </select></label>
        <label>句子编号<input type="number" min="1" max="20" disabled={!online||!timingExport.enabled} value={timingSentence} onChange={e=>setTimingSentence(Number(e.target.value)||1)}/></label>
        <button type="button" disabled={!online||!timingExport.enabled} onClick={()=>send("timing_export_arm",{mode:timingMode,sentence:Number(timingSentence)||1})}>标记下一句</button>
        <button type="button" disabled={!online||!timingExport.armed} onClick={()=>send("timing_export_cancel")}>取消本句</button>
        <button type="button" className="primary" disabled={!online||!timingExport.eventCount} onClick={()=>send("timing_export_save")}>导出脱敏 JSONL</button>
        <TimingReset state={timingExport} online={online}/>
      </div>
      {timingExport.armed&&<p>待采集：{timingExport.armed.mode} 第 {timingExport.armed.sentence} 句</p>}
      {timingExport.lastExportPath&&<p>上次成功导出至 <code dir="ltr">{timingExport.lastExportPath}</code>。{timingUpdated?"此后有新记录，请重新导出。":""}再次导出会自动编号，保留旧文件。</p>}
     </section>
     <section><h3>运行日志</h3><pre>{logs.join("\n")||"暂无记录"}</pre></section></>}
   </main></>
}
createRoot(document.getElementById("root")).render(<App/>)
