package com.faceoslab.camera

import com.faceoslab.core.inference.ModelPreprocessing.Rgb
import com.faceoslab.identity.BusinessPipeline

internal data class DetectedBusinessFrame(
    val faces: List<ScrfdDetector.Face>,
    val policyTimeMs: Long,
    val decision: BusinessPipeline.Result?,
    val detectorNs: Long
) {
    val detectorMs: Long get() = detectorNs / 1_000_000
}

/** Per-call ownership: boxes and points belong to this upright, unmirrored RGB image only. */
internal fun evaluateDetectedFrame(image: Rgb, detector: ScrfdDetector, business: BusinessPipeline?,
                                  epoch: Long, collect: Boolean, clock: () -> Long,
                                  event: (String) -> Unit): DetectedBusinessFrame {
    val detectorStart = android.os.SystemClock.elapsedRealtimeNanos()
    val faces = detector.detect(image, event)
    val detectorNs = android.os.SystemClock.elapsedRealtimeNanos() - detectorStart
    val time = clock()
    val decision = business?.process(image, faces, epoch, time, collect) { event("M4_$it") }
    return DetectedBusinessFrame(faces, time, decision, detectorNs)
}
