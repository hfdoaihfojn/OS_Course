package com.faceoslab

import android.os.Build
import android.os.Debug
import android.os.SystemClock
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import ai.onnxruntime.OrtSession.SessionOptions.OptLevel
import com.faceoslab.camera.ScrfdPostprocessor
import com.faceoslab.core.inference.CpuModel
import com.faceoslab.core.inference.ModelPreprocessing
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.abs
import kotlin.math.max

@RunWith(AndroidJUnit4::class)
class FixedInputModelTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val assets = instrumentation.context.assets
    private val e1Level = InstrumentationRegistry.getArguments().getString("e1_graph")?.let {
        require(instrumentation.targetContext.packageName == "com.faceoslab.diagnostic")
        require(it in setOf("NO_OPT", "ALL_OPT"))
        OptLevel.valueOf(it)
    }
    private val root = File(instrumentation.targetContext.filesDir,
        e1Level?.let { "e1-preflight-${it.name}" } ?: "m2-results").apply { mkdirs() }
    private fun floats(bytes: ByteArray): FloatArray {
        require(bytes.size % 4 == 0)
        val b = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer()
        return FloatArray(b.remaining()).also { b.get(it) }
    }
    private fun read(name: String) = assets.open("m2/$name").use { it.readBytes() }
    private fun save(name: String, values: FloatArray) {
        val b = ByteBuffer.allocate(values.size * 4).order(ByteOrder.LITTLE_ENDIAN)
        values.forEach { b.putFloat(it) }; File(root, name).writeBytes(b.array())
    }
    private fun JSONArray.longs() = LongArray(length()) { getLong(it) }
    private fun JSONArray.strings() = List(length()) { getString(it) }
    private fun memory(label: String) = JSONObject().put("label", label)
        .put("elapsed_ns", SystemClock.elapsedRealtimeNanos()).put("pss_kb", Debug.getPss())
        .put("native_heap_bytes", Debug.getNativeHeapAllocatedSize())
        .put("fd_count", File("/proc/self/fd").list()?.size ?: -1)
        .put("thread_count", File("/proc/self/task").list()?.size ?: -1)
    private fun compare(expected: FloatArray, actual: FloatArray, atol: Double, rtol: Double): JSONObject {
        require(expected.size == actual.size)
        var maximum = 0.0; var sum = 0.0; var relative = 0.0; var violations = 0
        for (i in expected.indices) {
            val delta = abs(actual[i].toDouble() - expected[i]); maximum = max(maximum, delta); sum += delta
            relative = max(relative, delta / max(abs(expected[i].toDouble()), 1e-6))
            if (!actual[i].isFinite() || delta > atol + rtol * abs(expected[i])) violations++
        }
        return JSONObject().put("count", expected.size).put("max_abs", maximum)
            .put("mean_abs", sum / expected.size.coerceAtLeast(1)).put("max_relative_eps_1e-6", relative)
            .put("violations", violations).put("pass", violations == 0)
    }
    @Test fun fixedInputCorrectnessAndLifecycle() {
        val intra=InstrumentationRegistry.getArguments().getString("e4_intra","1").toInt()
        require(intra==1 || instrumentation.targetContext.packageName=="com.faceoslab.diagnostic")
        if (e1Level != null) {
            require(intra == 1 && ai.onnxruntime.OrtEnvironment.getEnvironment().version == "1.20.0")
        }
        val suite = JSONObject(read("suite.json").toString(Charsets.UTF_8))
        val models = suite.getJSONArray("models"); val cases = suite.getJSONArray("cases")
        val report = JSONObject().put("intra",intra).put("device", Build.MODEL).put("api", Build.VERSION.SDK_INT)
            .put("abis", JSONArray(Build.SUPPORTED_ABIS.toList())).put("ort", ai.onnxruntime.OrtEnvironment.getEnvironment().version)
            .put("started_wall_ms", System.currentTimeMillis()).put("synthetic_only", true)
        val modelReports = JSONArray(); report.put("models", modelReports)
        e1Level?.let { report.put("e1_scrfd_graph", it.name) }
        var allPass = true
        try {
            for (mi in 0 until models.length()) {
                val spec = models.getJSONObject(mi); val id = spec.getString("id")
                val record = JSONObject().put("id", id); modelReports.put(record)
                val records = JSONArray(); record.put("cases", records)
                val mem = JSONArray(); record.put("resource_snapshots", mem)
                try {
                    val path = File(instrumentation.targetContext.cacheDir, "$id.onnx")
                    path.writeBytes(read("$id.onnx"))
                    val inputName = spec.getString("input_name"); val shape = spec.getJSONArray("input_shape").longs()
                    val names = spec.getJSONArray("output_names").strings()
                    val graph = e1Level.takeIf { id == "scrfd_500m_kps" }
                    fun open() = CpuModel(path, spec.getString("onnx_sha256"), inputName, shape, names, intra, graph)
                    val selected = (0 until cases.length()).map { cases.getJSONObject(it) }.filter { it.getString("model") == id }
                    val first = floats(read(selected.first().getString("input_file")))
                    mem.put(memory("before_load"))
                    val loadStart = SystemClock.elapsedRealtimeNanos()
                    open().use { model ->
                        record.put("load_ns", SystemClock.elapsedRealtimeNanos() - loadStart)
                        for (case in selected) {
                            val caseId = case.getString("id"); val tensorFile = File(instrumentation.targetContext.cacheDir, "input.f32")
                            tensorFile.writeBytes(read(case.getString("input_file")))
                            check(CpuModel.sha256(tensorFile) == case.getString("input_sha256"))
                            var input = floats(tensorFile.readBytes()); val item = JSONObject().put("case", caseId); records.put(item)
                            if (case.has("image_file")) {
                                val bbox = if (case.isNull("bbox")) null else case.getJSONArray("bbox").let { a -> IntArray(4) { a.getInt(it) } }
                                val prepared = ModelPreprocessing.prepare(id, ModelPreprocessing.Rgb(case.getInt("width"), case.getInt("height"), read(case.getString("image_file"))), bbox)
                                val prep = compare(input, prepared, 1e-7, 0.0); item.put("preprocessing", prep)
                                save("${caseId}__android_input.f32", prepared)
                                check(prep.getBoolean("pass")) { "Portable preprocessing differs" }
                                input = prepared
                                item.put("run_input_source", "ModelPreprocessing.prepare")
                            }
                            val start = SystemClock.elapsedRealtimeNanos(); val result = model.run(input)
                            item.put("run_ns", SystemClock.elapsedRealtimeNanos() - start)
                            val outputs = JSONArray(); item.put("outputs", outputs)
                            val expected = case.getJSONArray("outputs")
                            for (oi in 0 until expected.length()) {
                                val o = expected.getJSONObject(oi); val name = o.getString("name"); val actual = result.getValue(name)
                                check(actual.shape.contentEquals(o.getJSONArray("shape").longs())) { "Output shape mismatch" }
                                val cmp = compare(floats(read(o.getString("file"))), actual.values, suite.getDouble("atol"), suite.getDouble("rtol"))
                                val outputFile = "${caseId}__out$oi.f32"; save(outputFile, actual.values)
                                cmp.put("name", name).put("shape", JSONArray(actual.shape.toList())).put("file", outputFile)
                                outputs.put(cmp); check(cmp.getBoolean("pass")) { "Output tolerance failed: $name" }
                            }
                            if (graph != null) {
                                val decoded = ScrfdPostprocessor.decode(result, names,
                                    case.optInt("width", 640), case.optInt("height", 640))
                                item.put("decoded_faces", decoded.size)
                                check(decoded.isEmpty()) { "M2 SCRFD fixture should decode to zero faces" }
                            }
                        }
                        if (graph != null) {
                            val bytes = assets.open("m5c/pattern.rgb").use { it.readBytes() }
                            val rgb = ModelPreprocessing.Rgb(320, 240, bytes)
                            val raw = model.run(ModelPreprocessing.prepare(id, rgb))
                            val face = ScrfdPostprocessor.decode(raw, names, rgb.width, rgb.height).single()
                            record.put("positive_fixture", JSONObject().put("score", face.score.toDouble())
                                .put("box", JSONArray(face.box.toList())).put("points", JSONArray(face.points.toList())))
                        }
                        val expected = model.run(first)
                        repeat(10) { val repeated = model.run(first); names.forEach { name ->
                            check(compare(expected.getValue(name).values, repeated.getValue(name).values, suite.getDouble("atol"), suite.getDouble("rtol")).getBoolean("pass"))
                        } }
                        record.put("repeat_run_count", 10).put("repeat_run_pass", true)
                        assertThrows(IllegalArgumentException::class.java) { model.run(FloatArray(1)) }
                        val nonFinite = first.copyOf(); nonFinite[0] = Float.NaN
                        assertThrows(IllegalArgumentException::class.java) { model.run(nonFinite) }
                        model.run(first); record.put("invalid_input_then_valid_pass", true)
                    }
                    mem.put(memory("after_close"))
                    // Constructor must close a created session when its metadata contract is wrong.
                    assertThrows(IllegalArgumentException::class.java) { CpuModel(path, spec.getString("onnx_sha256"), "invalid-input-name", shape, names, intra, graph) }
                    record.put("invalid_contract_pass", true)
                    val corrupt = File(instrumentation.targetContext.cacheDir, "corrupt.onnx"); corrupt.writeBytes(byteArrayOf(0,1,2,3))
                    assertThrows(ai.onnxruntime.OrtException::class.java) { CpuModel(corrupt, CpuModel.sha256(corrupt), inputName, shape, names, intra, graph) }
                    record.put("corrupt_model_pass", true)
                    repeat(8) { index ->
                        val model = open(); model.run(first); model.close(); model.close()
                        assertThrows(IllegalStateException::class.java) { model.run(first) }
                        System.gc(); mem.put(memory("reload_close_$index"))
                    }
                    record.put("reload_count", 8).put("closed_rejects_run", true).put("pass", true)
                } catch (error: Throwable) {
                    record.put("pass", false).put("error", error.stackTraceToString()); allPass = false
                }
                File(root, "android-report.json").writeText(report.toString(2))
            }
        } finally {
            report.put("all_pass", allPass).put("ended_wall_ms", System.currentTimeMillis())
            File(root, "android-report.json").writeText(report.toString(2))
        }
        assertTrue("See files/m2-results/android-report.json", allPass)
    }
}
