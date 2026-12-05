package com.faceoslab.camera

import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import org.junit.Assert.*
import org.junit.Test

class CameraAdmissionTest {
    @Test fun oneConcurrentProducerGetsTheOnlyPermit() {
        val gate = CameraFrameGate()
        val pool = Executors.newFixedThreadPool(4)
        val start = CountDownLatch(1)
        try {
            val attempts = List(4) {
                pool.submit<CameraFrameGate.Permit?> {
                    check(start.await(5, TimeUnit.SECONDS))
                    gate.tryEnter()
                }
            }
            start.countDown()
            val first = attempts.mapNotNull { it.get(5, TimeUnit.SECONDS) }.single()
            assertEquals(0, gate.available)
            pool.submit { first.close() }.get(5, TimeUnit.SECONDS)
            checkNotNull(gate.tryEnter()).use {
                first.close() // A delayed cleanup cannot release the next frame's slot.
                assertNull(gate.tryEnter())
            }
            assertEquals(1, gate.available)
        } finally {
            pool.shutdownNow()
        }
    }

    @Test fun incompleteOrCrossedTimestampsHaveNoBreakdown() {
        val times = FrameHandoffTimes(100)
        assertNull(times.finish(500))
        times.submitted = 150
        times.workerStarted = 200
        times.postedToUi = 199
        assertNull(times.finish(500))
        times.postedToUi = 450
        assertNull(times.finish(449))
    }

    @Test fun sameFrameDurationsPartitionEndToEndTime() {
        val times = FrameHandoffTimes(100)
        times.submitted = 130
        times.workerStarted = 130
        times.postedToUi = 490
        val parts = checkNotNull(times.finish(500))
        assertEquals(FrameHandoffTimes.Durations(30, 0, 360, 10), parts)
        assertEquals(400L, parts.input + parts.waitForWorker + parts.worker + parts.returnToUi)
    }
}
