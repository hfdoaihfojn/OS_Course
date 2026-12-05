package com.faceoslab.ipc

import com.faceoslab.camera.ScrfdDetector.Face
import com.faceoslab.core.inference.CpuModel
import com.faceoslab.core.inference.ModelPreprocessing
import com.faceoslab.core.inference.ModelPreprocessing.Rgb
import com.faceoslab.identity.FaceAlignment
import org.junit.Assert.*
import org.junit.Test

class DetectedInputsTest {
    private val image=Rgb(160,128,ByteArray(160*128*3){(it*17).toByte()})
    private val points=FaceAlignment.reference().mapIndexed { i,v -> (v + if(i%2==0) 15.5 else -4.25).toFloat() }.toFloatArray()
    private val face=Face(.9f,floatArrayOf(-2f,10f,97f,104f),points)
    @Test fun sameDetectedFaceSuppliesIndependentCrops() {
        val expected=mapOf("minifas_v2" to ModelPreprocessing.prepare("minifas_v2",image,intArrayOf(0,10,97,94)),
            "edgeface_xxs" to ModelPreprocessing.prepare("edgeface_xxs",FaceAlignment.warp(image,FaceAlignment.fit(points))))
        val calls=mutableListOf<String>()
        val output=floatArrayOf(1f)
        val result=detectedInputs(image,listOf(face)){id,input ->
            calls.add(id);assertArrayEquals(expected.getValue(id),input,0f)
            output[0]=1f;mapOf("out" to CpuModel.Output(longArrayOf(1),output))
        }
        assertEquals(expected.keys.toList(),calls)
        assertEquals("THREE_MODELS_RAN",result.status)
        assertEquals(0f,output[0],0f)
    }
    @Test fun distortedFivePointsRejectBeforeDownstream() {
        val distorted=points.copyOf().also { it[4]+=45f }
        assertTrue(FaceAlignment.fit(distorted).rmse>5.0)
        val result=detectedInputs(image,listOf(face.copy(points=distorted))){_,_->error("downstream ran")}
        assertEquals("POOR_GEOMETRY",result.status)
    }
    @Test fun emptyAmbiguousOrTinySkipsDownstream() {
        fun classify(faces:List<Face>)=detectedInputs(image,faces){_,_->error("unexpected inference")}.status
        assertEquals("NO_FACE",classify(emptyList()))
        assertEquals("MULTIPLE_FACES",classify(listOf(face,face)))
        assertEquals("SMALL_FACE",classify(listOf(face.copy(box=floatArrayOf(1f,1f,3f,4f)))))
    }
}
