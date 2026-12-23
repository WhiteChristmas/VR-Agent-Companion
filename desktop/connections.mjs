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
  return tasks.map(task => task.status === "running" && connectionKey(task) === connectionKey(event)
    ? {...task, status:"unknown"} : task)
}
