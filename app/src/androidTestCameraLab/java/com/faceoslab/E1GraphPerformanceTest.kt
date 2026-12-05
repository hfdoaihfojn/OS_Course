package com.faceoslab

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.PowerManager
import android.os.ParcelFileDescriptor
import android.os.Process
import android.os.SystemClock
import android.view.WindowManager
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.runner.lifecycle.ActivityLifecycleMonitorRegistry
import androidx.test.runner.lifecycle.Stage
import com.faceoslab.core.inference.CpuModel
import com.faceoslab.ipc.CameraDiagnosticActivity
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assume.assumeTrue
import org.junit.Test
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer
import java.security.MessageDigest
import java.util.UUID
import kotlin.math.abs

class E1GraphPerformanceTest {
    private val inst = InstrumentationRegistry.getInstrumentation()
    private fun foregroundPage(): CameraDiagnosticActivity {
        val component = inst.targetContext.packageName + "/" + CameraDiagnosticActivity::class.java.name
        val fd = inst.uiAutomation.executeShellCommand("am start -W -n $component")
        val receipt = ParcelFileDescriptor.AutoCloseInputStream(fd).bufferedReader().use { it.readText() }
        check(receipt.contains("Status: ok")) { receipt }
        val deadline = SystemClock.elapsedRealtime() + 30_000
        while (SystemClock.elapsedRealtime() < deadline) {
            var page: CameraDiagnosticActivity? = null
            inst.runOnMainSync {
                page = ActivityLifecycleMonitorRegistry.getInstance().getActivitiesInStage(Stage.RESUMED)
                    .filterIsInstance<CameraDiagnosticActivity>().singleOrNull()
                page?.window?.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            }
            page?.let { return it }
            SystemClock.sleep(50)
        }
        error("Idle diagnostic page did not resume")
    }

    private fun resumed(page: CameraDiagnosticActivity): Boolean {
        var active = false
        inst.runOnMainSync {
            active = ActivityLifecycleMonitorRegistry.getInstance().getLifecycleStageOf(page) == Stage.RESUMED
        }
        return active
    }
    private fun read(name: String) = inst.context.assets.open("m2/$name").use { it.readBytes() }
    private fun sha(bytes: ByteArray) = MessageDigest.getInstance("SHA-256").digest(bytes)
        .joinToString("") { "%02x".format(it) }
    private fun floats(bytes: ByteArray): FloatArray {
        val buffer = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer()
        return FloatArray(buffer.remaining()).also { buffer.get(it) }
    }
    private fun state(context: Context): JSONObject {
        val power = context.getSystemService(PowerManager::class.java)
        val battery = checkNotNull(context.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED)))
        return JSONObject().put("thermal_status", power.currentThermalStatus)
            .put("interactive", power.isInteractive).put("power_save", power.isPowerSaveMode)
            .put("battery_deci_c", battery.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, -1))
            .put("battery_level", battery.getIntExtra(BatteryManager.EXTRA_LEVEL, -1))
            .put("plugged", battery.getIntExtra(BatteryManager.EXTRA_PLUGGED, -1))
    }

    @Test fun fixedScrfdRound() {
        val args = InstrumentationRegistry.getArguments()
        assumeTrue(args.containsKey("e1_perf_round"))
        val index = args.getString("e1_perf_round")!!.toInt()
        val token = UUID.fromString(args.getString("e1_token")).toString()
        val arm = if ("ABBABAAB"[index - 1] == 'A') "NO_OPT" else "ALL_OPT"
        val level = OrtSession.SessionOptions.OptLevel.valueOf(arm)
        val context = inst.targetContext
        check(context.packageName == "com.faceoslab.diagnostic")
        val page = foregroundPage()
        SystemClock.sleep(1_000)
        val env = OrtEnvironment.getEnvironment()
        check(env.version == "1.20.0")
        val suiteBytes = read("suite.json")
        val suiteSha = sha(suiteBytes)
        check(suiteSha == "8c6e716ecf9252dbe4bab5d4b959943074e62046a4a01eeb00ee23a42a99f564")
        val suite = JSONObject(suiteBytes.toString(Charsets.UTF_8))
        val spec = suite.getJSONArray("models").getJSONObject(0)
        val id = spec.getString("id")
        check(id == "scrfd_500m_kps")
        val model = File(context.cacheDir, "e1-perf-scrfd.onnx")
        model.writeBytes(read("$id.onnx"))
        val modelSha = CpuModel.sha256(model)
        check(modelSha == spec.getString("onnx_sha256"))
        val cases = List(3) { suite.getJSONArray("cases").getJSONObject(it) }
        val inputs = cases.map { case ->
            check(case.getString("model") == id)
            val bytes = read(case.getString("input_file"))
            check(sha(bytes) == case.getString("input_sha256"))
            floats(bytes)
        }
        val inputName = spec.getString("input_name")
        val shape = longArrayOf(1, 3, 640, 640)
        val runs = JSONArray()
        check(resumed(page))
        val report = JSONObject().put("round", index).put("arm", arm).put("token", token)
            .put("pid", Process.myPid()).put("ort", env.version).put("model_sha256", modelSha)
            .put("suite_sha256", suiteSha).put("intra", 1).put("inter", 1)
            .put("inputs", JSONArray(cases.map { it.getString("input_sha256") }))
            .put("wall_start_ms", System.currentTimeMillis()).put("before", state(context)).put("runs", runs)
        OrtSession.SessionOptions().use { opts ->
            opts.setIntraOpNumThreads(1)
            opts.setInterOpNumThreads(1)
            opts.setOptimizationLevel(level)
            val path = model.absolutePath
            val start = SystemClock.elapsedRealtimeNanos()
            val session = env.createSession(path, opts)
            val end = SystemClock.elapsedRealtimeNanos()
            session.use {
                report.put("load_start_ns", start).put("load_end_ns", end)
                repeat(33) { n ->
                    val i = n % 3
                    OnnxTensor.createTensor(env, FloatBuffer.wrap(inputs[i]), shape).use { tensor ->
                        val feed = mapOf(inputName to tensor)
                        val begin = SystemClock.elapsedRealtimeNanos()
                        val result = session.run(feed)
                        val finish = SystemClock.elapsedRealtimeNanos()
                        result.use {
                            runs.put(JSONObject().put("case", cases[i].getString("id"))
                                .put("warmup", n < 3).put("start_ns", begin).put("end_ns", finish))
                        }
                    }
                }
                // Compare all nine outputs for every input on the timed session, outside the window.
                val checks = JSONArray()
                for ((i, case) in cases.withIndex()) {
                    OnnxTensor.createTensor(env, FloatBuffer.wrap(inputs[i]), shape).use { tensor ->
                        session.run(mapOf(inputName to tensor)).use { result ->
                            val outputs = case.getJSONArray("outputs")
                            check(result.size() == 9 && outputs.length() == 9)
                            var largest = 0.0
                            var elements = 0
                            for (j in 0 until outputs.length()) {
                                val out = outputs.getJSONObject(j)
                                val actual = result.get(out.getString("name")).get() as OnnxTensor
                                val dims = out.getJSONArray("shape")
                                check(actual.info.shape.contentEquals(LongArray(dims.length()) { dims.getLong(it) }))
                                val bytes = read(out.getString("file"))
                                check(sha(bytes) == out.getString("sha256"))
                                val expected = floats(bytes)
                                val values = actual.floatBuffer
                                check(values.remaining() == expected.size)
                                val atol = suite.getDouble("atol")
                                val rtol = suite.getDouble("rtol")
                                for (ref in expected) {
                                    val diff = abs(values.get().toDouble() - ref)
                                    check(diff <= atol + rtol * abs(ref.toDouble())) { out.getString("name") }
                                    largest = maxOf(largest, diff)
                                }
                                elements += expected.size
                            }
                            checks.put(JSONObject().put("case", case.getString("id")).put("outputs", 9)
                                .put("elements", elements).put("max_abs", largest))
                        }
                    }
                }
                report.put("reference_checks", checks)
            }
        }
        report.put("resumed_before", true).put("resumed_after", resumed(page))
            .put("after", state(context)).put("wall_end_ms", System.currentTimeMillis())
        File(context.filesDir, "e1-perf-$token.json").writeText(report.toString(2))
        check(report.getBoolean("resumed_after"))
    }
}
