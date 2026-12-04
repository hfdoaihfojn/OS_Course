package com.faceoslab.ipc

import com.faceoslab.camera.ScrfdDetector.Face
import com.faceoslab.core.inference.CpuModel
import com.faceoslab.core.inference.ModelPreprocessing
import com.faceoslab.core.inference.ModelPreprocessing.Rgb
import com.faceoslab.identity.FaceAlignment

internal data class DetectedOutput(val status:String)

/** Input coordinates already refer to the cropped, rotated, unmirrored RGB image. */
internal fun detectedInputs(image:Rgb, faces:List<Face>, spans:RunSpans?=null,
    run:(String,FloatArray)->Map<String,CpuModel.Output>):DetectedOutput {
    if (faces.isEmpty()) return DetectedOutput("NO_FACE")
    if (faces.size != 1) return DetectedOutput("MULTIPLE_FACES")
    val face = faces.single()
    val x = face.box[0].toInt().coerceIn(0,image.width-1)
    val y = face.box[1].toInt().coerceIn(0,image.height-1)
    val w = face.box[2].toInt().coerceIn(0,image.width-1) - x
    val h = face.box[3].toInt().coerceIn(0,image.height-1) - y
    if (w < 20 || h < 20) return DetectedOutput("SMALL_FACE")
    val transform = FaceAlignment.fit(face.points)
    if (transform.rmse > 5.0) return DetectedOutput("POOR_GEOMETRY")
    fun execute(id:String, input:FloatArray) {
        val outputs=run(id,input)
        try {
            check(outputs.isNotEmpty() && outputs.values.all { t -> t.values.isNotEmpty() && t.values.all(Float::isFinite) })
        } finally {
            outputs.values.forEach { it.values.fill(0f) }
        }
    }
    val padInput={ ModelPreprocessing.prepare("minifas_v2",image,intArrayOf(x,y,w,h)) }
    execute("minifas_v2",spans?.timed("pre_pad",padInput) ?: padInput())
    val edgeInput={ ModelPreprocessing.prepare("edgeface_xxs", FaceAlignment.warp(image,transform)) }
    execute("edgeface_xxs",spans?.timed("pre_edge",edgeInput) ?: edgeInput())
    return DetectedOutput("THREE_MODELS_RAN")
}
