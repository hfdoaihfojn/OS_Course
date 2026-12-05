package com.faceoslab.camera

import org.junit.Assert.*
import org.junit.Test

class ClassroomTimingsTest {
    @Test fun nearestRankIncludesOneResultAndUsesLatest120() {
        val times = RecentRequestTimes()
        fun ranks() = times.summary()?.let { it.p50 to it.p95 }
        assertNull(ranks())
        times.add(10000)
        assertEquals(10000L to 10000L, ranks())
        for (ns in 120L downTo 1L) times.add(ns)
        assertEquals(120, times.size)
        assertEquals(60L to 114L, ranks())
        times.add(0)
        assertEquals(59L to 113L, ranks())
    }

    @Test fun exactP95RankAndTiedSamples() {
        val times = RecentRequestTimes()
        repeat(18) { times.add(0) }
        times.add(1)
        times.add(100)
        assertEquals(RecentRequestTimes.Summary(20, 5.05, 0, 1), times.summary())
    }

    @Test fun skippedStagesAgeOutWithTheSameAppliedFrames() {
        val stage = RecentRequestTimes()
        stage.add(700)
        repeat(119) { stage.add(null) }
        assertEquals(120, stage.size)
        assertEquals(RecentRequestTimes.Summary(1, 700.0, 700, 700), stage.summary())
        stage.add(null)
        assertNull(stage.summary())
        stage.add(0)
        assertEquals(RecentRequestTimes.Summary(1, 0.0, 0, 0), stage.summary())
    }

    @Test fun meanAndRanksRetainFractionalMillisecondsAndIgnoreMissingStages() {
        val stage = RecentRequestTimes()
        for (value in listOf(50_001L, null, 70_002L, null)) stage.add(value)
        assertEquals(4, stage.size)
        assertEquals(RecentRequestTimes.Summary(2, 60_001.5, 50_001, 70_002), stage.summary())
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
