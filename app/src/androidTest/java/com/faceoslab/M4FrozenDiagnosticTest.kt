package com.faceoslab

import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.camera.ScrfdDetector
import com.faceoslab.core.inference.ModelPreprocessing.Rgb
import com.faceoslab.identity.*
import org.junit.Assert.*
import org.junit.Test
import java.io.File
import java.util.UUID

class M4FrozenDiagnosticTest {
    private val inst = InstrumentationRegistry.getInstrumentation()

    @Test fun syntheticParityOnDevice() {
        val rows = inst.context.assets.open("m4-frozen-v1.csv").bufferedReader().use { it.readLines() }
        val output = File(inst.targetContext.filesDir, "m4-synthetic-parity-v1.csv")
        output.bufferedWriter().use { writer ->
            writer.appendLine(rows.first())
            SyntheticParity.compare(rows) { writer.appendLine(it) }
        }
    }

    @Test fun isolatedPipelineWithRealModelsAndNoEnrollment() {
        val ctx = inst.targetContext
        assertNull(PolicyConfiguration.load().policy)
        val name = "frozen-diag-${UUID.randomUUID()}.db"
        val image = Rgb(160,128,ByteArray(160*128*3){ (it%251).toByte() })
        val face = ScrfdDetector.Face(.9f,floatArrayOf(20f,25f,100f,110f),FaceAlignment.reference().map{it.toFloat()}.toFloatArray())
        try {
            IdentityRepository.isolated(ctx,name).use { repo ->
                BusinessPipeline.frozenDiagnostic(ctx,repo).use { p ->
                    assertEquals(FrozenDiagnosticPolicy.CONFIG_SHA, p.policyVersion())
                    ScrfdDetector(ctx).use { detector ->
                        val detected = detector.detect(image)
                        assertTrue("synthetic pattern must exercise empty detection",detected.isEmpty())
                        assertEquals("无人脸",p.process(image,detected,1,500) {}.text)
                    }
                    p.enrollment.arm()
                    val events = mutableListOf<String>()
                    val initial = p.process(image,listOf(face),1,1000,true) { events.add(it) }
                    assertEquals(listOf("PAD_START","PAD_END","EMBED_START","EMBED_END"), events)
                    assertEquals("仅诊断 · INSUFFICIENT", initial.text)
                    assertNull(initial.scores)
                    assertEquals(0, p.enrollment.count())
                    assertTrue(p.isCurrent(initial))
                    p.reset()
                    assertFalse(p.isCurrent(initial))
                    val after = p.process(image,listOf(face),2,1500) {}
                    assertEquals("仅诊断 · INSUFFICIENT", after.text)
                    p.process(image,emptyList(),2,1600) {}
                    assertFalse(p.isCurrent(after))
                    assertThrows(IllegalStateException::class.java) { p.review(initial.enrollmentToken) }
                    val old = BusinessPipeline.Review(0,0,null,null,null)
                    assertThrows(IllegalStateException::class.java) { p.save(old,"synthetic",false) }
                    assertThrows(IllegalStateException::class.java) { p.requestSecureSave(old) }
                }
            }
        } finally {
            ctx.deleteDatabase(name)
            java.security.KeyStore.getInstance("AndroidKeyStore").apply { load(null); deleteEntry("faceos-test-$name") }
        }
    }
}
