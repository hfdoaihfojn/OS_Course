package com.faceoslab.ipc

import org.junit.Assert.*
import org.junit.Test

class IpcDisplayStatsTest {
    private val stats = IpcDisplayStats()
    private fun emit(id: Long, state: String, at: Long = 110, received: Long = 120) =
        stats.record(ProtocolEvent("session", id, state, 0, 100, at, 42, 43, received))

    @Test fun successSeparatesReturnLegFromWholeRequest() {
        emit(0, "BINDING")
        emit(0, "READY")
        emit(1, "SENT")
        emit(1, "ACCEPTED", 110)
        emit(2, "LOCAL_BUSY")
        emit(1, "RESULT", 200, 203)
        assertEquals(42, stats.servicePid)
        assertEquals(1L, stats.sent)
        assertEquals(1L, stats.completed)
        assertEquals(10L, stats.acceptNs)
        assertEquals(3L, stats.callbackNs)
        assertEquals(103L, stats.roundTripNs)
    }

    @Test fun failuresAndNewSessionDoNotReuseSuccess() {
        emit(1, "SENT")
        emit(1, "RESULT", 200, 203)
        emit(2, "SENT")
        emit(2, "FAILED_TEST")
        emit(0, "DISCONNECTED")
        assertNull(stats.servicePid)
        assertEquals(2L, stats.sent)
        assertEquals(1L, stats.completed)
        assertNull(stats.callbackNs)
        assertNull(stats.roundTripNs)
        emit(0, "BINDING")
        assertEquals(0L, stats.sent)
        assertEquals(0L, stats.completed)
        assertNull(stats.requestId)
    }
}
