package com.faceoslab.camera

import java.util.concurrent.Semaphore
import java.util.concurrent.atomic.AtomicBoolean

/** One real-time frame may travel from CameraX through inference to the main thread. */
internal class CameraFrameGate {
    private val slot = Semaphore(1)
    val available: Int get() = slot.availablePermits()

    fun tryEnter(): Permit? = if (slot.tryAcquire()) Permit(slot) else null

    class Permit internal constructor(private val slot: Semaphore) : AutoCloseable {
        private val returned = AtomicBoolean(false)

        override fun close() {
            if (returned.compareAndSet(false, true)) slot.release()
        }
    }
}
