package com.faceoslab

import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession.SessionOptions.OptLevel
import android.os.ParcelFileDescriptor
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.camera.ScrfdPostprocessor
import com.faceoslab.core.inference.CpuModel
import com.faceoslab.core.inference.ModelPreprocessing
import com.faceoslab.core.inference.ModelPreprocessing.Rgb
import com.faceoslab.identity.*
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Test
import java.io.File
import java.security.KeyStore
import java.security.MessageDigest
import java.util.UUID
import kotlin.math.abs

class E1PairedResultsTest {
    private val inst = InstrumentationRegistry.getInstrumentation()
    private val context = inst.targetContext
    private fun sha(bytes: ByteArray) = MessageDigest.getInstance("SHA-256").digest(bytes)
        .joinToString("") { "%02x".format(it) }

    private data class Sample(val id: String, val rgb: Rgb, val hash: String, val times: List<Long>)
    private fun sample(id: String, file: String?, w: Int, h: Int, hash: String, times: List<Long>): Sample {
        val bytes = file?.let { inst.context.assets.open(it).use { stream -> stream.readBytes() } }
            ?: ByteArray(w * h * 3)
        check(sha(bytes) == hash)
        return Sample(id, Rgb(w, h, bytes), hash, times)
    }

    @Test fun compareSyntheticFrames() {
        check(context.packageName == "com.faceoslab.diagnostic")
        val ort = OrtEnvironment.getEnvironment().version
        check(ort == "1.20.0")
        val argument = InstrumentationRegistry.getArguments().getString("e1_pair_token")
        org.junit.Assume.assumeNotNull(argument)
        val token = UUID.fromString(argument).toString()
        val fd = inst.uiAutomation.executeShellCommand(
            "am start -W -n com.faceoslab.diagnostic/com.faceoslab.ipc.CameraDiagnosticActivity")
        ParcelFileDescriptor.AutoCloseInputStream(fd).bufferedReader().use { check("Status: ok" in it.readText()) }
        val positive = sample("m5c-drawing", "m5c/pattern.rgb", 320, 240,
            "eb63f4737f6f80eab6b598f723ed2885e954af2449edf93ebb0bc6c60a6381a8", listOf(1000, 1500, 2000))
        val cases = listOf(positive,
            sample("classroom-blank", null, 320, 240, "2a589ae1f2fa2a6328223ff195a29c9244bec633dca49139f6f231e1d79c0eb2", listOf(1000)),
            sample("m2-pattern-320", "m2/scrfd_500m_kps-pattern.rgb", 320, 240,
                "0e075c08b58830b1591322c4aea8ed0a3a4bc8c61ddd09857a4a102e3675d234", listOf(1000)),
            sample("m2-pattern-112", "m2/edgeface_xxs-pattern.rgb", 112, 112,
                "216ea50ae4a15836dd75cfbf85239efc5cb543ecacc8b0a0afcb9061d28b413e", listOf(1000)))
        val spec = JSONObject(context.assets.open("m3/spec.json").bufferedReader().use { it.readText() })
        check(spec.getString("onnx_sha256") == "5be7001c439eb8f0aab9a10df436796a5d0a49773d956c19edda12c851897200")
        val names = spec.getJSONArray("output_names").let { a -> List(a.length()) { a.getString(it) } }
        val modelFile = File(context.cacheDir, "e1-paired-scrfd.onnx")
        context.assets.open("m3/scrfd.onnx").use { input -> modelFile.outputStream().use { input.copyTo(it) } }
        val contract = listOf("edgeface_xxs", "minifas_v2").joinToString("|") { id ->
            JSONObject(context.assets.open("m4/$id.json").bufferedReader().use { it.readText() }).getString("onnx_sha256")
        } + "|" + PolicyConfiguration.ALIGNMENT
        check(contract.startsWith("efa9d628a5178df6de7f3ce2dcfb3c867ff7820c18ed402541e417d1a900a43f|" +
            "317044e4f465d2d3045ef7890c1e3293b8963f61d132d9503a6076f2ed286465|"))
        val db = "e1-pair-$token.db"
        val rows = JSONArray()
        val base = mutableMapOf<String, FloatArray>()
        val report = JSONObject().put("token", token).put("ort", ort).put("contract", contract)
            .put("scrfd", spec.getString("onnx_sha256")).put("policy", FrozenDiagnosticPolicy.CONFIG_SHA)
            .put("rows", rows)
        try {
            Embedder(context).use { probe ->
                IdentityRepository.isolated(context, db).use { repo ->
                    // Locked coordinates from the earlier NO_OPT replay of this same procedural drawing.
                    val points = floatArrayOf(129.88687f,100.425644f,181.02376f,101.01676f,154.18494f,
                        124.228806f,134.13577f,155.63116f,173.61827f,156.29254f)
                    val reference = probe.extract(positive.rgb, points)
                    repo.save("合成图样", listOf(reference), contract, repo.version())
                    reference.fill(0f)
                    for (level in listOf(OptLevel.NO_OPT, OptLevel.ALL_OPT)) {
                        CpuModel(modelFile, spec.getString("onnx_sha256"), spec.getString("input_name"),
                            longArrayOf(1,3,640,640), names, 1, level).use { scrfd ->
                            BusinessPipeline.frozenDiagnostic(context, repo).use { business ->
                              BusinessPipeline(context, repo).use { scoreReader ->
                                for ((index, case) in cases.withIndex()) {
                                    business.reset()
                                    scoreReader.reset()
                                    val input = ModelPreprocessing.prepare("scrfd_500m_kps", case.rgb)
                                    for (time in case.times) {
                                        val faces = ScrfdPostprocessor.decode(scrfd.run(input), names, case.rgb.width, case.rgb.height)
                                        val stages = mutableListOf<String>()
                                        val result = business.process(case.rgb, faces, index.toLong()+1, time) { stages.add(it) }
                                        val scoreStages = mutableListOf<String>()
                                        val scores = scoreReader.process(case.rgb, faces, index.toLong()+1, time, true) { scoreStages.add(it) }.scores
                                        check(stages == scoreStages)
                                        val row = JSONObject().put("arm", level.name).put("id", case.id)
                                            .put("rgb_sha256", case.hash).put("time_ms", time)
                                            .put("faces", JSONArray(faces.map { f -> JSONObject().put("confidence", f.score.toDouble())
                                                .put("box", JSONArray(f.box.toList())).put("points", JSONArray(f.points.toList())) }))
                                            .put("stages", JSONArray(stages)).put("decision", result.text)
                                            .put("pad", scores?.pad ?: JSONObject.NULL)
                                            .put("template_cosine", scores?.cosine ?: JSONObject.NULL)
                                        if (scores != null && time == case.times.first()) {
                                            val vector = probe.extract(case.rgb, faces.single().points)
                                            if (level == OptLevel.NO_OPT) base[case.id] = vector
                                            else {
                                                base[case.id]?.let { a ->
                                                    row.put("cross_arm_embedding_cosine", IdentityMatching.cosine(a, vector))
                                                        .put("embedding_max_abs", vector.indices.maxOf { abs(a[it]-vector[it]) }.toDouble())
                                                }
                                                vector.fill(0f)
                                            }
                                        }
                                        rows.put(row)
                                    }
                                }
                              }
                            }
                        }
                    }
                }
            }
        } finally {
            base.values.forEach { it.fill(0f) }
            context.deleteDatabase(db)
            KeyStore.getInstance("AndroidKeyStore").apply { load(null); deleteEntry("faceos-test-$db") }
        }
        File(context.filesDir, "e1-pair-$token.json").writeText(report.toString(2))
    }
}
