package com.faceoslab.ipc

import org.junit.Assert.*
import org.junit.Test

class RecoveryReadingsTest {
    @Test fun recoveryClockEndsOnlyAfterVerifiedOutputAndReleaseInTheNewEpoch() {
        for (newPid in listOf(90, 91)) {
            val c = RecoveryCycle()
            c.start(); val first = c.epoch
            c.registered(first); c.output(first, true); c.released(first, 5, 90)
            assertNull(c.incident)
            c.observedFailure(first, "failure", 20, 90)
            c.observedFailure(first, "duplicate", 40, 92)
            c.retired(first); c.reconnect(first)
            val second = c.epoch
            c.registered(second); c.output(second, true)
            c.released(first, 100, 92)
            assertNull(c.incident!!.durationMs)
            c.released(second, 550, newPid)
            assertEquals(RecoveryCycle.Incident(first, 90, 20, newPid, 530), c.incident)
            c.verifyAgain(); c.output(second, true); c.released(second, 600, newPid)
            assertEquals(530L, c.incident!!.durationMs)
            c.observedFailure(second, "another failure", 650, newPid)
            assertEquals(RecoveryCycle.Incident(second, newPid, 650), c.incident)
        }
    }

    @Test fun twoReconnectsIncludeBackoffAndAnAbortedAttemptNeverFinishesTheClock() {
        val c = RecoveryCycle()
        c.start(); val first = c.epoch
        c.observedFailure(first, "disconnected", 10, 70)
        c.retired(first); c.reconnect(first); val second = c.epoch
        c.observedFailure(second, "disconnected again", 550, 71)
        c.retired(second); c.reconnect(second); val third = c.epoch
        c.registered(third); c.output(third, false); c.released(third, 2200, 72)
        assertEquals(RecoveryCycle.Incident(first, 70, 10), c.incident)
        c.stop(); c.retired(third); c.start()
        assertNull(c.incident)
    }

    @Test fun deadlineIsInclusiveAndBoundToDispatch() {
        val d = ProbeDeadline(3, 91, 100)
        assertFalse(d.expired(3, 100_000_090))
        assertTrue(d.expired(3, 100_000_091))
        assertFalse(d.expired(2, 100_000_092))
        d.timeout { false }
        assertFalse(d.timedOut)
        var terminals = 0
        repeat(2) { d.timeout { terminals++; true } }
        assertTrue(d.timedOut)
        assertEquals(1, terminals)
    }

    @Test fun timingsUseMatchingRequestsAndOrderedStamps() {
        val r = RecoveryReadings()
        r.dispatch(1, 100); r.accept(1, 113); r.output(1, 196, 220)
        assertEquals(13L, r.acceptNs); assertEquals(24L, r.replyNs); assertEquals(120L, r.totalNs)
        r.dispatch(2, 230); r.dispatch(2, 231)
        r.output(1, 260, 280); r.accept(2, 229); r.output(2, 250, 249)
        assertNull(r.acceptNs); assertNull(r.replyNs); assertNull(r.totalNs)
        assertEquals(2, r.sent); assertEquals(1, r.returned)
    }

    @Test fun lateOutputDoesNotAcquireAnOnTimeResultOrLatency() {
        val r = RecoveryReadings()
        r.dispatch(3, 100); r.accept(3, 102)
        repeat(2) { r.timeout(3); r.lateResult(3); r.output(3, 500, 501) }
        assertEquals(1, r.timeouts); assertEquals(1, r.late)
        assertEquals(0, r.returned); assertNull(r.totalNs)
        r.dispatch(4, 601); r.lateResult(3); r.output(4, 610, 620); r.timeout(4)
        assertEquals(1, r.returned); assertEquals(1, r.timeouts); assertEquals(19L, r.totalNs)
    }

    @Test fun repeatingFixedInputRequiresItsOwnVerifiedOutputAndRelease() {
        val c = RecoveryCycle()
        c.start(); c.registered(c.epoch); c.output(c.epoch,true); c.released(c.epoch)
        assertTrue(c.verifyAgain()); assertFalse(c.inject()); assertFalse(c.verifyAgain())
        c.released(c.epoch)
        assertEquals(RecoveryCycle.Phase.DRAINING, c.phase)
        assertEquals(0, c.retries)
    }
}
