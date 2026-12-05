package com.faceoslab.ipc

/** Main-thread state of one demonstration. Only retirement of the old gateway permits another bind. */
internal class RecoveryCycle {
    enum class Phase { IDLE, CONNECTING, WARMING, READY, INJECTING, DRAINING, BACKOFF, STOPPED }
    var phase = Phase.IDLE
        private set
    var epoch = 0L
        private set
    var retries = 0
        private set
    var failure = ""
        private set
    private var retry = false
    private var outputChecked = false

    fun start(): Boolean {
        if (phase !in setOf(Phase.IDLE, Phase.STOPPED)) return false
        retries = 0
        failure = ""
        connect()
        return true
    }
    private fun connect() { epoch++; phase = Phase.CONNECTING; outputChecked = false }
    fun registered(tag: Long): Boolean {
        if (tag != epoch || phase != Phase.CONNECTING) return false
        phase = Phase.WARMING
        return true
    }
    fun inject(): Boolean {
        if (phase != Phase.READY) return false
        phase = Phase.INJECTING
        return true
    }
    fun verifyAgain(): Boolean {
        if (phase != Phase.READY) return false
        outputChecked = false
        phase = Phase.WARMING
        return true
    }
    fun output(tag: Long, matches: Boolean) {
        if (tag != epoch || phase != Phase.WARMING) return
        if (matches) outputChecked = true else fail(tag, "三模型输出与 K90 固定参考不同", false)
    }
    fun released(tag: Long) {
        if (tag != epoch || phase != Phase.WARMING) return
        if (outputChecked) phase = Phase.READY else fail(tag, "请求已释放，缺少有效输出")
    }
    fun fail(tag: Long, reason: String, retryable: Boolean = true) {
        if (tag != epoch || phase !in setOf(Phase.CONNECTING, Phase.WARMING, Phase.READY, Phase.INJECTING)) return
        failure = reason
        phase = Phase.DRAINING
        retry = retryable
    }
    fun stop() {
        retry = false
        phase = when (phase) {
            Phase.CONNECTING, Phase.WARMING, Phase.READY, Phase.INJECTING, Phase.DRAINING -> Phase.DRAINING
            else -> Phase.STOPPED
        }
    }
    fun retired(tag: Long): Long? {
        if (tag != epoch) return null
        if (phase != Phase.DRAINING) fail(tag, "推理服务会话提前结束")
        if (phase != Phase.DRAINING) return null
        if (!retry || retries >= 2) { phase = Phase.STOPPED; return null }
        retries++
        phase = Phase.BACKOFF
        return if (retries == 1) 500L else 1500L
    }
    fun reconnect(tag: Long): Boolean {
        if (tag != epoch || phase != Phase.BACKOFF) return false
        connect()
        return true
    }
}
