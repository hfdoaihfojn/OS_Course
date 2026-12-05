package com.faceoslab

import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.camera.ScrfdDetector
import com.faceoslab.core.inference.ModelPreprocessing.Rgb
import com.faceoslab.identity.*
import org.junit.Assert.*
import org.junit.Test
import java.security.KeyStore
import java.util.UUID

class M4ClassroomTest {
    @Test fun classroomRunsRealModelsOnGeneratedRgb() {
        val inst = InstrumentationRegistry.getInstrumentation()
        val context = inst.targetContext
        val image = Rgb(320, 240, inst.context.assets.open("m5c/pattern.rgb").use { it.readBytes() })
        val database = "classroom-rgb-${UUID.randomUUID()}.db"
        try {
            IdentityRepository.isolated(context, database).use { repo ->
                ScrfdDetector(context).use { detector ->
                    BusinessPipeline.classroom(context, repo).use { pipeline ->
                        val monitor = com.faceoslab.camera.ClassroomMonitor()
                        val blank = Rgb(320, 240, ByteArray(image.bytes.size))
                        for ((index, input) in listOf(image, image, image, blank).withIndex()) {
                            val sample = monitor.admit(index.toLong())
                            sample.startInference()
                            val stages = mutableListOf<String>()
                            val frame = com.faceoslab.camera.evaluateDetectedFrame(input, detector, pipeline,
                                1, false, android.os.SystemClock::elapsedRealtime) { stage ->
                                sample.stage(stage)
                                stages.add(stage)
                            }
                            monitor.publish(sample, frame.detectorNs)
                            monitor.finish(sample.id)
                            val readings = monitor.readings(1)
                            assertTrue(readings.performance.contains("最近 ${index + 1} 帧"))
                            if (input === blank) {
                                assertTrue(frame.faces.isEmpty())
                                assertTrue(readings.models.contains("检测　4/4 帧"))
                                assertTrue(readings.models.contains("活体　3/4 帧"))
                                assertTrue(readings.models.contains("特征　3/4 帧"))
                                assertNull(sample.padNs)
                                assertNull(sample.embedNs)
                                assertTrue(readings.stages.contains("活体 未执行 · 特征 未执行"))
                                continue
                            }
                            assertEquals(1, frame.faces.size)
                            assertTrue(checkNotNull(sample.padNs) >= 0)
                            assertTrue(checkNotNull(sample.embedNs) >= 0)
                            assertTrue(frame.detectorMs >= 0)
                            assertEquals(listOf("M4_PAD_START","M4_PAD_END","M4_EMBED_START","M4_EMBED_END"),
                                stages.filter { stage -> stage.startsWith("M4_") })
                            val decision = checkNotNull(frame.decision)
                            assertNull(decision.scores)
                            assertFalse(decision.classroomSaved)
                            assertTrue(decision.text in setOf("活体证据不足，暂不判定身份", "疑似攻击，身份结果已失效", "真人证据有效；尚无课堂身份"))
                        }
                        assertTrue(repo.summaries().isEmpty())
                    }
                }
            }
        } finally {
            context.deleteDatabase(database)
        }
    }

    @Test fun confirmationNeedsFreshLiveEvidenceAndOnlyCreatesOneIdentity() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        ClassroomDemo.verifyModels(context)
        assertNull(PolicyConfiguration.load().policy)
        val database = "classroom-test-${UUID.randomUUID()}.db"
        val image = Rgb(160, 128, ByteArray(160 * 128 * 3) { (it % 251).toByte() })
        val face = ScrfdDetector.Face(.9f, floatArrayOf(20f, 25f, 100f, 110f),
            FaceAlignment.reference().map { it.toFloat() }.toFloatArray())
        var now = 0L
        var pad = 1.0
        val config = PolicyConfiguration.Loaded(FrozenDiagnosticPolicy.create(),
            FrozenDiagnosticPolicy.CONFIG_SHA, Long.MAX_VALUE, "课堂合成测试")
        val fixture = BusinessPipeline.SyntheticFixture(config, { now }, { 100L }, { pad })
        try {
            IdentityRepository.isolated(context, database).use { repo ->
                BusinessPipeline.synthetic(context, repo, fixture, classroom = true).use { p ->
                    fun frame(faces: List<ScrfdDetector.Face> = listOf(face)): BusinessPipeline.Result {
                        now += 500
                        return p.process(image, faces, 1, now) { }
                    }
                    fun confirm() {
                        p.reset()
                        pad = 1.0
                        val token = p.enrollment.arm()
                        repeat(5) { frame() }
                        val review = p.review(token)
                        assertThrows(IllegalStateException::class.java) { p.save(review,"跳过确认",false) }
                        p.confirmClassroomEnrollment(review, "课堂测试")
                    }
                    confirm()
                    repeat(2) { assertFalse(frame().classroomSaved) }
                    assertTrue(repo.summaries().isEmpty())
                    frame(emptyList())
                    repeat(4) { assertFalse(frame().classroomSaved) }
                    confirm()
                    pad = 0.0
                    repeat(3) { frame() }
                    pad = 1.0
                    repeat(3) { assertFalse(frame().classroomSaved) }
                    assertTrue(repo.summaries().isEmpty())
                    confirm()
                    repeat(2) { assertFalse(frame().classroomSaved) }
                    assertTrue(frame().classroomSaved)
                    val enrolled = repo.summaries().single()
                    val token = p.enrollment.arm()
                    repeat(5) { frame() }
                    assertThrows(IllegalStateException::class.java) { p.review(token) }
                    val match = frame()
                    assertTrue(match.text.contains(enrolled.nickname))
                    repo.delete(enrolled.id)
                    assertFalse(p.isCurrent(match))
                    repeat(2) { frame() }
                    assertTrue(frame().text.contains("尚无课堂身份"))
                }
            }
        } finally {
            context.deleteDatabase(database)
            KeyStore.getInstance("AndroidKeyStore").apply { load(null); deleteEntry("faceos-test-$database") }
        }
    }
}
