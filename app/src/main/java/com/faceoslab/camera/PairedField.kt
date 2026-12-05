package com.faceoslab.camera

import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession.SessionOptions.OptLevel
import android.content.Context
import android.util.AtomicFile
import com.faceoslab.core.inference.ModelPreprocessing.Rgb
import com.faceoslab.identity.BusinessPipeline
import com.faceoslab.identity.ClassroomDemo
import com.faceoslab.identity.FrozenDiagnosticPolicy
import com.faceoslab.identity.IdentityRepository
import org.json.JSONArray
import org.json.JSONObject
import java.io.Closeable
import java.io.File
import java.util.UUID

internal enum class FieldScene(val title: String) {
    SELF("本人真人"), UNKNOWN("未注册者真人"), SCREEN("本人屏幕照片")
}

internal class PairedFieldEngine(context: Context, private val repo: IdentityRepository) : Closeable {
    private class Arm(context: Context, repo: IdentityRepository, level: OptLevel) : Closeable {
        private val detector = ScrfdDetector(context, level)
        private val business = try { BusinessPipeline.classroom(context, repo) }
            catch (e: Throwable) { detector.close(); throw e }

        fun evaluate(rgb: Rgb, time: Long, version: Long): JSONObject {
            var count: Int? = null
            return try {
                val faces = detector.detect(rgb)
                count = faces.size
                val r = business.process(rgb, faces, 1, time, true) {}
                check(r.templateVersion < 0 || r.templateVersion == version)
                val state = r.policyStatus?.name ?: when (count) {
                    0 -> "NO_FACE"
                    1 -> "QUALITY_REJECT"
                    else -> "MULTIPLE_FACES"
                }
                JSONObject().put("faces", count).put("state", state)
                    .put("pad", r.scores?.pad ?: JSONObject.NULL)
                    .put("cosine", r.scores?.cosine ?: JSONObject.NULL)
            } catch (e: Exception) {
                business.reset()
                JSONObject().put("faces", count ?: JSONObject.NULL).put("state", "MODEL_ERROR")
                    .put("error", e.javaClass.simpleName).put("pad", JSONObject.NULL).put("cosine", JSONObject.NULL)
            }
        }
        fun reset() = business.reset()
        override fun close() { try { business.close() } finally { detector.close() } }
    }

    val version = repo.version()
    init {
        ClassroomDemo.verifyModels(context)
        check(OrtEnvironment.getEnvironment().version == "1.20.0")
        require(repo.summaries().size == 1 && repo.version() == version) { "请先在课堂库保留一个本人身份" }
    }
    private val off = Arm(context, repo, OptLevel.NO_OPT)
    private val on = try { Arm(context, repo, OptLevel.ALL_OPT) }
        catch (e: Throwable) { off.close(); throw e }
    fun pair(rgb: Rgb, frame: Int, elapsed: Long): JSONObject {
        check(repo.version() == version) { "课堂模板已变更" }
        val row = JSONObject().put("frame", frame).put("elapsed_ms", elapsed)
        if (frame % 2 == 1) {
            row.put("off", off.evaluate(rgb, elapsed, version)).put("on", on.evaluate(rgb, elapsed, version))
        } else {
            row.put("on", on.evaluate(rgb, elapsed, version)).put("off", off.evaluate(rgb, elapsed, version))
        }
        check(repo.version() == version) { "课堂模板已变更" }
        return row
    }
    fun reset() { off.reset(); on.reset() }
    override fun close() { try { on.close() } finally { off.close() } }
}

internal class FieldRecord(private val directory: File, private val scene: FieldScene, private val version: Long) {
    val id = UUID.randomUUID().toString()
    val rows = JSONArray()
    fun save(reason: String, duration: Long) {
        check(directory.isDirectory || directory.mkdirs())
        val output = AtomicFile(File(directory, "$id.json"))
        val data = JSONObject().put("schema", "e1-field-v1").put("id", id).put("scene", scene.name)
            .put("template_version", version).put("policy", FrozenDiagnosticPolicy.CONFIG_SHA)
            .put("reason", reason).put("duration_ms", duration).put("rows", rows).toString()
        val stream = output.startWrite()
        try { stream.write(data.toByteArray(Charsets.UTF_8)); output.finishWrite(stream) }
        catch (e: Exception) { output.failWrite(stream); throw e }
    }
    companion object {
        const val WINDOW_MS = 15_000L
        fun directory(context: Context) = File(context.noBackupFilesDir, "e1-paired-field-v1")
        fun counts(directory: File): Map<String, Int> {
            val counts = mutableMapOf<String, Int>()
            for (f in directory.listFiles().orEmpty().filter { it.extension == "json" }) {
                val r = JSONObject(AtomicFile(f).openRead().bufferedReader().use { it.readText() })
                if (r.getString("reason") == "WINDOW_COMPLETE") {
                    val scene = r.getString("scene")
                    counts[scene] = counts.getOrDefault(scene, 0) + 1
                }
            }
            return counts
        }
    }
}
