package com.faceoslab.camera

import java.util.Locale

/** Recent applied requests only. Quantiles use nearest rank and keep nanosecond precision. */
internal class RecentRequestTimes {
    private val samples = LongArray(120)
    private var next = 0
    var size = 0
        private set

    fun add(ns: Long) {
        require(ns >= 0)
        samples[next] = ns
        next = (next + 1) % samples.size
        if (size < samples.size) size++
    }

    fun percentiles(): Pair<Long, Long>? {
        if (size == 0) return null
        val sorted = samples.copyOf(size).apply { sort() }
        return sorted[(size - 1) / 2] to sorted[(95 * size - 1) / 100]
    }
}

/** Counts only delivered window frame reports with a valid per-frame budget. */
internal class WindowFrameCounts {
    var comparable = 0L
        private set
    var overBudget = 0L
        private set
    var droppedReports = 0L
        private set

    fun record(firstDraw: Long, totalNs: Long, budgetNs: Long, dropped: Int) {
        droppedReports += dropped
        if (firstDraw != 0L || totalNs < 0 || budgetNs <= 0) return
        comparable++
        if (totalNs > budgetNs) overBudget++
    }
}

internal fun millisText(ns: Long) = String.format(Locale.ROOT, "%.1f", ns / 1_000_000.0)
