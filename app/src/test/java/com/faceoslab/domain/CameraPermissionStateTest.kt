package com.faceoslab.domain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Pure state/presentation checks; Android permission dialogs require separate device tests. */
class CameraPermissionStateTest {
    @Test fun grantedOverridesEveryHistoryAndRationaleCombination() {
        for (requested in listOf(false, true)) for (rationale in listOf(false, true)) {
            val state = CameraPermissionState.resolve(true, requested, rationale)
            assertEquals(CameraPermissionState.GRANTED, state)
            assertFalse(state.canRequest)
            assertFalse(state.showSettings)
        }
    }

    @Test fun initialInstallOffersRequestWithoutClaimingDenial() {
        val state = CameraPermissionState.resolve(false, false, false)
        assertEquals(CameraPermissionState.NOT_REQUESTED, state)
        assertTrue(state.canRequest)
        assertFalse(state.showSettings)
    }

    @Test fun firstDenialKeepsRetryAndSettingsAvailable() {
        val state = CameraPermissionState.resolve(false, true, true)
        assertEquals(CameraPermissionState.DENIED, state)
        assertTrue(state.canRequest)
        assertTrue(state.showSettings)
    }

    @Test fun retryCanTransitionFromDeniedToGranted() {
        val denied = CameraPermissionState.resolve(false, true, true)
        assertTrue(denied.canRequest)
        val granted = CameraPermissionState.resolve(true, true, false)
        assertEquals(CameraPermissionState.GRANTED, granted)
        assertFalse(granted.canRequest)
    }

    @Test fun revocationAfterGrantKeepsRecoveryEntryThenCanBeGrantedAgain() {
        assertEquals(CameraPermissionState.GRANTED, CameraPermissionState.resolve(true, true, false))
        val revoked = CameraPermissionState.resolve(false, true, false)
        assertEquals(CameraPermissionState.NOT_GRANTED, revoked)
        assertTrue(revoked.canRequest)
        assertTrue(revoked.showSettings)
        assertEquals(CameraPermissionState.GRANTED, CameraPermissionState.resolve(true, true, false))
    }

    @Test fun repeatedDenialWithoutPromptStillOffersSettingsAndManualRetry() {
        // A suppressed dialog may return false immediately. It must not remove either escape path.
        val ordinaryDenial = CameraPermissionState.resolve(false, true, true)
        assertTrue(ordinaryDenial.canRequest)
        repeat(3) {
            val denied = CameraPermissionState.resolve(false, true, false)
            assertEquals(CameraPermissionState.NOT_GRANTED, denied)
            assertTrue(denied.canRequest)
            assertTrue(denied.showSettings)
        }
    }

    @Test fun everyUngrantedCombinationKeepsUserRequestAvailable() {
        for (requested in listOf(false, true)) for (rationale in listOf(false, true)) {
            assertTrue(CameraPermissionState.resolve(false, requested, rationale).canRequest)
        }
    }

    @Test fun settingsGrantClearsDenialAndActionHints() {
        val state = CameraPermissionState.resolve(true, true, true)
        assertEquals(CameraPermissionState.GRANTED, state)
        assertFalse(state.canRequest)
        assertFalse(state.showSettings)
    }
}
