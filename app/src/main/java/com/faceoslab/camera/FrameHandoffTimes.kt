package com.faceoslab.camera

/** Monotonic timestamps for one admitted request, written in executor handoff order. */
internal class FrameHandoffTimes(private val callback: Long) {
    var submitted: Long? = null
    var workerStarted: Long? = null
    var postedToUi: Long? = null

    data class Durations(val input: Long, val waitForWorker: Long, val worker: Long, val returnToUi: Long)

    fun finish(applied: Long): Durations? {
        val submit = submitted ?: return null
        val start = workerStarted ?: return null
        val post = postedToUi ?: return null
        if (submit < callback || start < submit || post < start || applied < post) return null
        return Durations(submit - callback, start - submit, post - start, applied - post)
    }
}
