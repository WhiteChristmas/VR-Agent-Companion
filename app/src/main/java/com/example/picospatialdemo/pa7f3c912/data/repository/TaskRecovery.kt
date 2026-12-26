package com.example.picospatialdemo.pa7f3c912.data.repository

/** Resume work and restore finished console access separately, only after verifying host identity. */
internal class TaskRecovery {
    private var address: String? = null
    private var verifiedHostId: String? = null
    private val pending = linkedSetOf<String>()
    private val finished = linkedSetOf<String>()

    @Synchronized fun select(url: String?) {
        if (url == null || (verifiedHostId == null && address != url)) {
            pending.clear()
            finished.clear()
            verifiedHostId = null
        }
        address = url
    }

    /** Bind or verify host identity before exposing pending/finished task IDs after reconnect. */
    @Synchronized fun verifyHost(hostId: String): Boolean {
        if (hostId.isBlank()) {
            return verifiedHostId == null
        }
        if (verifiedHostId == null) {
            verifiedHostId = hostId
            return true
        }
        return verifiedHostId == hostId
    }

    @Synchronized fun observe(name: String, id: String, status: String, cli: Boolean = false) {
        if (name != "run_codex_task" || id.length != 32 || address == null) return
        finished.remove(id)
        if (status == "running" || status == "awaiting_approval") {
            pending.add(id)
            if (pending.size > 30) pending.remove(pending.first())
        } else {
            pending.remove(id)
            if (cli && status in setOf("done", "error", "cancelled")) {
                finished.add(id)
                if (finished.size > 30) finished.remove(finished.first())
            }
        }
    }

    @Synchronized fun snapshot() = pending.toList()
    @Synchronized fun consoles() = finished.toList()
    @Synchronized fun clearPendingAndConsoles() {
        pending.clear()
        finished.clear()
    }
    @Synchronized fun clearConsoles() = finished.clear()
    @Synchronized fun retainConsoles(requested: Set<String>, available: Set<String>) {
        finished.removeAll(requested - available)
    }
}
