package com.faceoslab.camera

import org.junit.Assert.*
import org.junit.Test

class ClassroomTimingsTest {
    @Test fun nearestRankIncludesOneResultAndUsesLatest120() {
        val times = RecentRequestTimes()
        assertNull(times.percentiles())
        times.add(10000)
        assertEquals(10000L to 10000L, times.percentiles())
        for (ns in 120L downTo 1L) times.add(ns)
        assertEquals(120, times.size)
        assertEquals(60L to 114L, times.percentiles())
        times.add(0)
        assertEquals(59L to 113L, times.percentiles())
    }

    @Test fun exactP95RankAndTiedSamples() {
        val times = RecentRequestTimes()
        repeat(18) { times.add(0) }
        times.add(1)
        times.add(100)
        assertEquals(0L to 1L, times.percentiles())
    }

    @Test fun deadlinesVaryAndDroppedReportsAreSeparate() {
        val frames = WindowFrameCounts()
        frames.record(1, 40, 10, 2)    // first draw
        frames.record(0, 20, -1, 0)    // no deadline on older devices
        frames.record(0, -1, 10, 0)    // missing total duration
        frames.record(0, 10, 10, 0)
        frames.record(0, 11, 10, 3)
        frames.record(0, 11, 20, 0)
        assertEquals(3L, frames.comparable)
        assertEquals(1L, frames.overBudget)
        assertEquals(5L, frames.droppedReports)
    }
}
