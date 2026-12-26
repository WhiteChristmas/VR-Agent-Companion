// The bridge can observe overlapping sockets from the same headset IP.
export const connectionKey = event => event.connectionId ?? event.peer

export function updateClients(clients, event) {
  const key = connectionKey(event)
  if (event.type === "offline") {
    const next = {...clients}
    delete next[key]
    return next
  }
  return {...clients, [key]:event.peer}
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
