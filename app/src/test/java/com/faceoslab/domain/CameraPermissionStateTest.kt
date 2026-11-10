package com.faceoslab.domain

import org.junit.Assert.assertEquals
import org.junit.Test

class CameraPermissionStateTest {
    @Test fun grantedOverridesRequestHistoryAndRationale() {
        assertEquals(CameraPermissionState.GRANTED, CameraPermissionState.resolve(true, false, false))
        assertEquals(CameraPermissionState.GRANTED, CameraPermissionState.resolve(true, true, true))
    }

    @Test fun initialInstallDoesNotClaimPermanentDenial() {
        assertEquals(CameraPermissionState.NOT_REQUESTED, CameraPermissionState.resolve(false, false, false))
    }

    @Test fun ordinaryDenialAllowsRetry() {
        assertEquals(CameraPermissionState.DENIED, CameraPermissionState.resolve(false, true, true))
    }

    @Test fun missingRationaleAfterRequestShowsSettingsHint() {
        assertEquals(CameraPermissionState.SETTINGS_REQUIRED, CameraPermissionState.resolve(false, true, false))
    }

    @Test fun revokedPermissionAfterGrantDoesNotRemainGranted() {
        assertEquals(CameraPermissionState.SETTINGS_REQUIRED, CameraPermissionState.resolve(false, true, false))
    }
}
