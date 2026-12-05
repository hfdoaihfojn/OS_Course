package com.faceoslab.ipc

import java.security.MessageDigest
import java.util.Properties
import org.junit.Assert.*
import org.junit.Test

class RecoveryCycleTest {
    private fun ready(c: RecoveryCycle) {
        assertTrue(c.registered(c.epoch))
        c.output(c.epoch, true)
        assertEquals(RecoveryCycle.Phase.WARMING, c.phase)
        c.released(c.epoch)
        assertEquals(RecoveryCycle.Phase.READY, c.phase)
    }

    @Test fun binderDeathRetiresBeforeRebindAndIgnoresLateEvents() {
        val c = RecoveryCycle()
        assertTrue(c.start())
        ready(c)
        val old = c.epoch
        assertTrue(c.inject())
        assertFalse(c.inject())
        c.fail(old, "binder died")
        c.fail(old, "duplicate disconnect")
        assertEquals("binder died", c.failure)
        assertFalse(c.start())
        assertFalse(c.reconnect(old))
        assertEquals(500L, c.retired(old))
        assertNull(c.retired(old))
        assertTrue(c.reconnect(old))
        assertFalse(c.registered(old))
        c.output(old, true)
        c.released(old)
        c.fail(old, "stale")
        assertEquals(RecoveryCycle.Phase.CONNECTING, c.phase)
        ready(c)
        assertEquals(1, c.retries)
    }

    @Test fun repeatedInitializationTimeoutOpensCircuitAfterTwoRetries() {
        val c = RecoveryCycle()
        c.start()
        for (delay in listOf(500L, 1500L)) {
            c.fail(c.epoch, "timeout")
            assertEquals(delay, c.retired(c.epoch))
            assertTrue(c.reconnect(c.epoch))
        }
        c.fail(c.epoch, "timeout")
        assertNull(c.retired(c.epoch))
        assertEquals(RecoveryCycle.Phase.STOPPED, c.phase)
        assertFalse(c.reconnect(c.epoch))
        assertTrue(c.start())
        assertEquals(0, c.retries)
    }

    @Test fun unsolicitedRetirementDuringHandshakeDoesNotStrandThePage() {
        val c = RecoveryCycle()
        c.start()
        assertEquals(500L, c.retired(c.epoch))
        assertEquals(RecoveryCycle.Phase.BACKOFF, c.phase)
        assertNull(c.retired(c.epoch))
    }

    @Test fun missingOrDifferentOutputsNeverBecomeReady() {
        for (mismatch in listOf(false, true)) {
            val c = RecoveryCycle()
            c.start(); c.registered(c.epoch)
            if (mismatch) c.output(c.epoch, false)
            c.released(c.epoch)
            assertEquals(RecoveryCycle.Phase.DRAINING, c.phase)
            if (mismatch) assertNull(c.retired(c.epoch))
        }
    }

    @Test fun stoppingDuringDrainOrBackoffCancelsRetry() {
        for (alreadyRetired in listOf(false, true)) {
            val c = RecoveryCycle()
            c.start()
            c.fail(c.epoch, "gone")
            if (alreadyRetired) c.retired(c.epoch)
            c.stop()
            assertNull(c.retired(c.epoch))
            assertFalse(c.reconnect(c.epoch))
            assertEquals(RecoveryCycle.Phase.STOPPED, c.phase)
        }
    }

    @Test fun fixedInputAndArchivedK90SignatureAreLocked() {
        val sha = MessageDigest.getInstance("SHA-256").digest(RecoveryFixture.rgb)
            .joinToString("") { "%02x".format(it) }
        assertEquals("0e075c08b58830b1591322c4aea8ed0a3a4bc8c61ddd09857a4a102e3675d234", sha)
        val properties = Properties()
        checkNotNull(javaClass.getResourceAsStream("/m5d-k90.properties")).use { properties.load(it) }
        val values = properties.stringPropertyNames().associateWith { properties.getProperty(it) }
        assertTrue(RecoveryFixture.matches(values))
        assertFalse(RecoveryFixture.matches(values + ("detections" to "1")))
        assertFalse(RecoveryFixture.matches(values - "edgeface_xxs/embedding"))
    }

    @Test fun unsolicitedDisconnectDuringWarmupDoesNotCertifyAReleasedSlot() {
        val c = RecoveryCycle()
        c.start()
        val old = c.epoch
        c.registered(old)
        val ledger = RequestLedger(1, 1)
        ledger.offer(byteArrayOf(1))
        val work = checkNotNull(ledger.take())
        ledger.offer(byteArrayOf(2))
        c.fail(old, "disconnect")
        ledger.close()
        assertEquals(0, ledger.snapshot().queued)
        assertEquals(1, ledger.snapshot().logicalFree)
        assertEquals(0, ledger.snapshot().physicalFree)
        assertFalse(c.reconnect(old))
        ledger.physicalClosed(work.slot, work.generation)
        assertEquals(1, ledger.snapshot().physicalFree)
        assertFalse(ledger.released(work.id, work.slot, work.generation))
        c.retired(old)
        assertTrue(c.reconnect(old))
        c.registered(c.epoch)
        c.output(old, true)
        c.released(old)
        assertEquals(RecoveryCycle.Phase.WARMING, c.phase)
    }
}
