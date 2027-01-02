// The bridge can observe overlapping sockets from the same headset IP.
export const connectionKey = event => event.connectionId ?? event.peer

export function updateClients(clients, event) {
  if(event.type==="character"){
    if(!Object.hasOwn(characters,event.id))return clients
    const ids=Object.keys(clients)
    const id=connectionKey(event)??(ids.length===1?ids[0]:null)
    if(!id||!Object.hasOwn(clients,id))return clients
    return {...clients,[id]:{...clients[id],role:event.id}}
  }
  const key = connectionKey(event)
  if (!key) return clients
  if (event.type === "offline" || event.state==="disconnected") {
    const next = {...clients}
    delete next[key]
    return next
  }
  // A paired transport is usable before Live is joined. An idle/thinking
  // notification must not reset an established connection's capabilities.
  if (event.type !== "status") return clients
  let mode
  switch(event.state){
    case "ready":
    case "connecting":mode="pending";break
    case "voice_error":mode="error";break
    case "connected":
      mode=event.audio_input===false?"text":event.audio_input===true?"voice":"unspecified"
      break
    default:return clients
  }
  return {...clients,[key]:{peer:event.peer,mode,role:clients[key]?.role}}
}

export function headsetRoles(clients){
  const sessions=Object.values(clients)
  if(!sessions.length)return "未连接头显"
  const roles=new Set(sessions.map(c=>characters[c.role]||"等待角色上报"))
  return [...roles].join(" / ")
}

// Only the latest send can be completed by a playback acknowledgement.
// Connections have independent turn counters, including after a Wi-Fi switch.
export function updateTiming(latest, event){
  if(event.type==="offline"||event.type==="character"){
    return latest&&connectionKey(latest)===connectionKey(event)?null:latest
  }
  if(event.type!=="timing")return latest
  if(event.playback!=null && event.turnId!=null){
    if(!latest||connectionKey(latest)!==connectionKey(event)||latest.turnId!==event.turnId||
      latest.playback!=null)return latest
  }
  return event
}

export function timingLabel(event){
  if(event.playback==null)return "首包发出耗时"
  if(event.audioSource!=="audio_track")return "旧版播放回报"
  return event.asr==null?"文字回复首音估计":"语音回复首音估计"
}

export function offlineTasks(tasks, event) {
  return tasks.map(task => (task.status === "running" || task.status === "awaiting_approval") && connectionKey(task) === connectionKey(event)
    ? {...task, status:"unknown"} : task)
}

export function approvalQueue(queue, event) {
  if (event.type === "starting" || event.type === "stopped") return []
  if (event.type === "approval_end") return queue.filter(item => item.id !== event.id)
  if (event.type === "approval" && !queue.some(item => item.id === event.id)) return [...queue,event]
  return queue
}

export function pairQueue(queue, event) {
  if (event.type === "starting" || event.type === "stopped") return []
  if (event.type === "pair_request_end") return queue.filter(item => item.id !== event.id)
  if (event.type === "pair_request" && !queue.some(item => item.id === event.id)) return [...queue,event]
  return queue
}

export function matchesMemoryContext(current, event) {
  if (!current || !event) return false
  if ((event.deviceId ?? "") !== (current.deviceId ?? "")) return false
  if (event.character !== current.character) return false
  if (event.reqId != null && current.reqId != null && event.reqId < current.reqId) return false
  return true
}

export function reduceCodexState(state, event) {
  const prev = state || {online:false, info:null, checking:false, reqId:0}
  if (!event) return prev
  switch (event.type) {
    case "starting":
    case "stopped":
      return {online:false, info:null, checking:false, reqId:(prev.reqId || 0) + 1}
    case "listening":
      return {online:true, info:event.codexInfo || null, checking:false, reqId:(prev.reqId || 0) + 1}
    case "check_codex_start":
      return {...prev, checking:true, reqId:event.reqId ?? ((prev.reqId || 0) + 1)}
    case "codex_info":
      if (!prev.online) return prev
      if (event.reqId != null && prev.reqId != null && event.reqId < prev.reqId) return prev
      return {...prev, info:event.info || null, checking:false}
    default:
      return prev
  }
}

export function connectionSummary({service, connected, peers = [], clients = {}, codex, pairPendingCount = 0, pendingCount = 0}) {
  const type = service?.type || "stopped"
  const address = String(service?.address || "")
  const isLoopbackPreview = /^wss?:\/\/(?:127\.0\.0\.1|localhost|\[?::1\]?)(?::|\/|$)/i.test(address)
  if (type === "starting") {
    return {headline:"正在启动", detail:"正在检查网络并载入本地模型…", nextStep:"等待服务启动完成。", isLoopbackPreview:false}
  }
  if (type !== "listening") {
    return {headline:"服务已停止", detail:"启动后即可在头显中连接这台电脑。", nextStep:"点击「启动服务」。", isLoopbackPreview:false}
  }
  if (isLoopbackPreview) {
    return {
      headline:"本机回环预览",
      detail:"当前为本机回环预览地址，不可填入独立头显。",
      nextStep:"正式连接请在局域网环境启动服务。",
      isLoopbackPreview:true,
    }
  }
  if (pairPendingCount > 0) {
    return {
      headline:"待核对配对码",
      detail:`有 ${pairPendingCount} 台新设备请求配对。`,
      nextStep:"在上方核对 6 位配对码并同意配对。",
      isLoopbackPreview:false,
    }
  }
  if (!connected) {
    return {
      headline:"等待头显连接",
      detail:"服务已在局域网监听。",
      nextStep:"在同一局域网的头显连接栏输入下方地址。",
      isLoopbackPreview:false,
    }
  }
  if (pendingCount > 0) {
    return {
      headline:"已连接 · 待审批操作",
      detail:peers.join(" · "),
      nextStep:`在上方核对并审批 ${pendingCount} 项待确认的电脑操作。`,
      isLoopbackPreview:false,
    }
  }
  const modes=new Set(Object.values(clients).map(c=>c.mode==="unspecified"&&service.asr==="Gemini Live"?"voice":c.mode))
  const detail=peers.join(" · ")
  const summary=(headline,nextStep)=>({headline,detail,nextStep,isLoopbackPreview:false})
  if(modes.size>1)return summary("多台头显 · 状态不同","在各头显控制台核对语音状态。")
  if(modes.has("error"))return summary("已连接 · 语音不可用","请在头显点「重试语音」，无需重新配对。")
  if(modes.has("pending"))return summary("已连接 · 语音准备中","正在连接语音服务，无需重新配对。")
  if(modes.has("text")||service.asr==="仅文字")return summary("已连接 · 仅文字","可在头显打字。检查电脑端语音识别模型后重新连接。")
  if(!modes.has("voice"))return summary("已连接头显","请在头显控制台核对语音状态。")
  if(service.voice==="off")return summary("已连接 · 朗读已关闭","可用语音或文字提问。需要朗读时请在设置中选择语音引擎。")
  if(codex?.checking)return summary("已连接头显","语音服务已就绪，正在检测 Codex。")
  if(codex?.info?.available===false)return summary("已连接头显","语音服务已就绪。请在设置中重新检测 Codex CLI。")
  return summary("已连接头显","语音服务已就绪。请在头显确认麦克风权限和静音状态。")
}

export function timingProgress({recordedCount,ackCount,pendingCount}){
  const parts=[`已标记 ${recordedCount} 句`]
  if(ackCount==null||pendingCount==null)return parts[0]
  parts.push(`收到播放回执 ${ackCount} 句`)
  const missing=recordedCount-ackCount-pendingCount
  if(missing>0)parts.push(`缺少回执 ${missing} 句`)
  if(pendingCount>0)parts.push(`等待回执 ${pendingCount} 句，建议稍后再导出或关闭。`)
  return parts.join(" · ")
}

export const characters={naiwa:"奶蛙",whale:"DeepSeek 大肥鱼",dragon:"GPT 龙娘"}

export function timingRoleNotice({enabled,roleId,skipReason}){
  if(roleId===undefined||(!enabled&&!roleId))return ""
  const role=Object.hasOwn(characters,roleId)?characters[roleId]:null
  const lock=role?"本轮已锁定「"+role+"」。":roleId?"本轮角色未知。":"首句有效语音将锁定本轮角色。"
  if(skipReason==="role"&&!role)return lock+"无法识别这次的角色，本句标记保留。请在头显上检查角色后重试。"
  if(skipReason==="role")return lock+"其他角色的语音未计入，本句标记保留。切回原角色可继续。要改测其他角色，请先导出再重置本轮。"
  if(skipReason==="text")return lock+"文字输入不占用语音名额，本句标记保留。请用头显说出本句。"
  return role?lock+"换角色测量前，请先导出再重置本轮。":lock
}

export function timingExportRisk({eventCount,lastExportEventCount,lastExportPath,pendingCount}){
  let risk=""
  if(eventCount>0){
    if(!lastExportPath)risk="本轮还有未导出的计时记录。"
    else if(lastExportEventCount==null)risk="无法确认全部记录都已导出。"
    else if(lastExportEventCount!==eventCount)risk="上次导出后又有新记录，请重新导出。"
  }
  if(pendingCount>0)risk+="仍有 "+pendingCount+" 句等待播放回执。"
  return risk
}
