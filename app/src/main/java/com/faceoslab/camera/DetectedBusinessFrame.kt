package com.faceoslab.camera

import com.faceoslab.core.inference.ModelPreprocessing.Rgb
import com.faceoslab.identity.BusinessPipeline

internal data class DetectedBusinessFrame(
    val faces: List<ScrfdDetector.Face>,
    val policyTimeMs: Long,
    val decision: BusinessPipeline.Result?
)

/** Per-call ownership: boxes and points belong to this upright, unmirrored RGB image only. */
internal fun evaluateDetectedFrame(image: Rgb, detector: ScrfdDetector, business: BusinessPipeline?,
                                  epoch: Long, collect: Boolean, clock: () -> Long,
                                  event: (String) -> Unit): DetectedBusinessFrame {
    val faces = detector.detect(image, event)
    val time = clock()
    val decision = business?.process(image, faces, epoch, time, collect) { event("M4_$it") }
    return DetectedBusinessFrame(faces, time, decision)
}
