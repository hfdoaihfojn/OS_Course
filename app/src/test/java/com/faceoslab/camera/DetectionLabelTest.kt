package com.faceoslab.camera

import org.junit.Assert.*
import org.junit.Test

class DetectionLabelTest {
    private fun place(l: Int, t: Int, r: Int, b: Int) = DetectionLabel.place(
        l.toFloat(), t.toFloat(), r.toFloat(), b.toFloat(), 200, 120, 60f, 16f)

    @Test fun labelFollowsVisibleBoxAndFitsAtAllFourEdges() {
        assertEquals(DetectionLabel(60f, 24f), place(60, 40, 140, 90))
        assertEquals(DetectionLabel(0f, 0f), place(-20, -15, 30, 35))
        assertEquals(DetectionLabel(140f, 4f), place(180, 4, 230, 40))
        assertEquals(DetectionLabel(140f, 101f), place(196, 117, 250, 160))
    }

    @Test fun invisibleOrDegenerateBoxDoesNotLeaveALabelOnTheEdge() {
        assertNull(place(-40, 20, 0, 60))
        assertNull(place(20, 120, 60, 180))
        assertNull(place(50, 10, 50, 90))
        assertNull(DetectionLabel.place(1f, 1f, 8f, 8f, 10, 10, 12f, 8f))
    }
}
