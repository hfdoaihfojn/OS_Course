package com.faceoslab.device

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Test

class DeviceSnapshotTest {
    private fun field(value: String?, status: Availability) = DeviceField(
        key = "battery_percent", label = "电池电量", value = value,
        source = "test interface", status = status,
    )

    @Test fun actualZeroIsDifferentFromMissingValue() {
        assertEquals("0", field("0", Availability.AVAILABLE).value)
        assertNull(field(null, Availability.UNAVAILABLE).value)
    }

    @Test fun missingMeasurementCannotBeFilledWithZero() {
        Availability.entries.filter { it != Availability.AVAILABLE }.forEach { missingStatus ->
            assertThrows(IllegalArgumentException::class.java) { field("0", missingStatus) }
        }
    }

    @Test fun availableMeasurementRequiresNonblankValue() {
        listOf(null, "", " ").forEach { invalidValue ->
            assertThrows(IllegalArgumentException::class.java) { field(invalidValue, Availability.AVAILABLE) }
        }
    }

    @Test fun missingMeasurementsMustUseNullRatherThanBlankStrings() {
        assertThrows(IllegalArgumentException::class.java) { field("", Availability.NOT_COLLECTED) }
    }

    @Test fun sourceCannotBeDroppedFromEvidence() {
        assertThrows(IllegalArgumentException::class.java) {
            DeviceField("api", "API", "35", "", Availability.AVAILABLE)
        }
    }

    @Test fun duplicateKeysAreRejectedBeforeRenderingOrExport() {
        val sample = field("50", Availability.AVAILABLE)
        assertThrows(IllegalArgumentException::class.java) {
            DeviceSnapshot(1_000L, listOf(sample, sample))
        }
    }

    @Test fun monotonicTimestampCannotBeNegative() {
        assertThrows(IllegalArgumentException::class.java) { DeviceSnapshot(-1L, emptyList()) }
        assertEquals(0L, DeviceSnapshot(0L, emptyList()).collectedElapsedRealtimeNanos)
    }
}
