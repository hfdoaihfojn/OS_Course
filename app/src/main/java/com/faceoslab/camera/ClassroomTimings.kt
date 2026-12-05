package com.faceoslab.camera

import java.util.Locale

/** Recent applied requests only. Quantiles use nearest rank and keep nanosecond precision. */
internal class RecentRequestTimes {
    private val samples = LongArray(120)
    private var next = 0
    var size = 0
        private set

    fun add(ns: Long?) {
        require(ns == null || ns >= 0)
        samples[next] = ns ?: -1L
        next = (next + 1) % samples.size
        if (size < samples.size) size++
    }

    data class Summary(val count: Int, val meanNs: Double, val p50: Long, val p95: Long)

    fun summary(): Summary? {
        val sorted = samples.copyOf(size).apply { sort() }
        val first = sorted.indexOfFirst { it >= 0 }
        if (first < 0) return null
        val n = size - first
        var total = 0.0
        for (i in first until size) total += sorted[i].toDouble()
        return Summary(n, total / n, sorted[first + (n - 1) / 2], sorted[first + (95 * n - 1) / 100])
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
