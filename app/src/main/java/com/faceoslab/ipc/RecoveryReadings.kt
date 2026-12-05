package com.faceoslab.ipc

internal enum class ProbeMode { VERIFY, EXIT, SLOW }

/** Per dispatched request. All timestamps are elapsedRealtimeNanos on the same device. */
internal class ProbeDeadline(val request: Long, val sent: Long, val budgetMs: Long) {
    var timedOut = false
        private set
    fun expired(id: Long, now: Long) = id == request && now - sent >= budgetMs * 1_000_000L
    fun timeout(terminal: () -> Boolean) {
        if (!timedOut && terminal()) timedOut = true
    }
}

/** One gateway epoch, one active request. Publish latency only for that request. */
internal class RecoveryReadings {
    var sent = 0
        private set
    var returned = 0
        private set
    var timeouts = 0
        private set
    var late = 0
        private set
    var id = 0L
        private set
    private var sentNs = 0L
    private var terminal = false
    private var expired = false
    private var discarded = false
    var acceptNs: Long? = null
        private set
    var replyNs: Long? = null
        private set
    var totalNs: Long? = null
        private set

    fun dispatch(request: Long, timestamp: Long) {
        if (request <= id) return
        id = request
        sentNs = timestamp
        sent++
        terminal = false
        expired = false
        discarded = false
        acceptNs = null
        replyNs = null
        totalNs = null
    }
    fun accept(request: Long, remoteNs: Long) {
        if (request == id && id > 0 && acceptNs == null && remoteNs >= sentNs) acceptNs = remoteNs - sentNs
    }
    fun output(request: Long, remoteNs: Long, receivedNs: Long) {
        if (request != id || id == 0L || terminal || remoteNs < sentNs || receivedNs < remoteNs) return
        terminal = true
        returned++
        replyNs = receivedNs - remoteNs
        totalNs = receivedNs - sentNs
    }
    fun timeout(request: Long) {
        if (request != id || id == 0L || terminal) return
        terminal = true
        expired = true
        timeouts++
    }
    fun lateResult(request: Long) {
        if (request == id && expired && !discarded) { discarded = true; late++ }
    }
}
