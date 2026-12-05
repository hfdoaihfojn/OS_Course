package com.faceoslab.ipc

/** RemoteGateway delivers filtered events on the main thread, with at most one sent request pending. */
internal class IpcDisplayStats {
    var connection = "UNBOUND"
        private set
    var servicePid: Int? = null
        private set
    var sent = 0L
        private set
    var completed = 0L
        private set
    var requestId: Long? = null
        private set
    var acceptNs: Long? = null
        private set
    var callbackNs: Long? = null
        private set
    var roundTripNs: Long? = null
        private set

    fun record(event: ProtocolEvent) {
        if (event.requestId == 0L) {
            connection = event.state
            servicePid = event.pid.takeIf { connection == "READY" }
            if (connection == "BINDING") {
                sent = 0
                completed = 0
                selectRequest(null)
            }
            return
        }
        if (event.state == "SENT") {
            sent++
            selectRequest(event.requestId)
            return
        }
        if (event.requestId != requestId) return
        when (event.state) {
            "ACCEPTED" -> acceptNs = event.eventNs - event.sentNs
            "RESULT" -> {
                completed++
                callbackNs = event.receivedNs - event.eventNs
                roundTripNs = event.receivedNs - event.sentNs
            }
        }
    }

    private fun selectRequest(id: Long?) {
        requestId = id
        acceptNs = null
        callbackNs = null
        roundTripNs = null
    }
}
