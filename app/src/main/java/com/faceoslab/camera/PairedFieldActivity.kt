package com.faceoslab.camera

import android.Manifest
import android.app.AlertDialog
import android.content.pm.PackageManager
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.util.Size
import android.view.View
import android.view.WindowManager
import android.widget.*
import androidx.activity.ComponentActivity
import androidx.camera.core.*
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import com.faceoslab.identity.ClassroomDemo
import com.faceoslab.identity.IdentityRepository
import org.json.JSONObject
import java.util.concurrent.Executors

class PairedFieldActivity : ComponentActivity() {
    private class Trial(val scene: FieldScene) {
        @Volatile var stopped = false
        @Volatile var startMs = -1L
        @Volatile var frames = 0
        var sawFrame = false // analyzer thread
        var engine: PairedFieldEngine? = null // worker only
        var record: FieldRecord? = null // worker only
    }
    private val worker = Executors.newSingleThreadExecutor()
    private val main = Handler(Looper.getMainLooper())
    private var trial: Trial? = null
    private var provider: ProcessCameraProvider? = null
    private var analysis: ImageAnalysis? = null
    private var cameraPreview: Preview? = null
    private lateinit var preview: PreviewView
    private lateinit var status: TextView
    private lateinit var progress: TextView
    private lateinit var prepare: Button
    private lateinit var start: Button
    private lateinit var stop: Button
    private lateinit var scenarios: Spinner
    private val tick = object : Runnable {
        override fun run() {
            val t = trial ?: return
            if (t.stopped || t.startMs < 0) return
            val left = FieldRecord.WINDOW_MS - (SystemClock.elapsedRealtime() - t.startMs)
            if (left <= 0) end(t, "WINDOW_COMPLETE") else {
                status.text = "${t.scene.title} · 剩余 ${(left+999)/1000} 秒 · 已记录 ${t.frames} 帧"
                main.postDelayed(this, minOf(500L, left))
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (!ClassroomDemo.supported(this)) { finish(); return }
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE or WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        ViewCompat.setOnApplyWindowInsetsListener(root) { v, insets ->
            val p = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            v.setPadding(p.left+12,p.top,p.right+12,p.bottom); insets
        }
        root.addView(TextView(this).apply { text = "E1 同帧对照"; textSize = 20f })
        progress = TextView(this).also { root.addView(it) }
        scenarios = Spinner(this).apply {
            adapter = ArrayAdapter(this@PairedFieldActivity, android.R.layout.simple_spinner_dropdown_item,
                FieldScene.values().map { it.title })
        }.also { root.addView(it) }
        prepare = Button(this).apply {
            text = "准备当前场景"
            setOnClickListener {
                val scene = FieldScene.values()[scenarios.selectedItemPosition]
                AlertDialog.Builder(this@PairedFieldActivity).setTitle(scene.title)
                    .setMessage("请确认参与者同意本次课程测试。两种配置在内存中处理相同前摄帧，只在本机保存检测人数、匹配与活体分数、判定及场景。图像、视频和新身份特征均不保存。")
                    .setNegativeButton("取消", null).setPositiveButton("同意并打开预览") { _, _ -> prepare(scene) }.show()
            }
        }.also { root.addView(it) }
        status = TextView(this).apply { text = "选好场景后准备；预览就绪再开始 15 秒记录。" }.also { root.addView(it) }
        val buttons = LinearLayout(this)
        start = Button(this).apply { text = "开始 15 秒"; isEnabled = false; setOnClickListener { trial?.let(::begin) } }
        stop = Button(this).apply { text = "提前结束"; isEnabled = false; setOnClickListener { trial?.let { end(it,"MANUAL_STOP") } } }
        buttons.addView(start); buttons.addView(stop); root.addView(buttons)
        preview = PreviewView(this)
        root.addView(preview, LinearLayout.LayoutParams(-1,0,1f))
        setContentView(root)
        refreshCounts()
    }

    private fun refreshCounts() {
        worker.execute {
            val text = try {
                val n = FieldRecord.counts(FieldRecord.directory(this))
                "已满 15 秒的记录：" + FieldScene.values().joinToString(" · ") { "${it.title} ${n[it.name] ?: 0}" }
            } catch (_: Exception) { "历史记录读取失败" }
            main.post { if (!isDestroyed) progress.text = text }
        }
    }

    private fun prepare(scene: FieldScene) {
        if (trial != null) return
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            status.text = "请返回实时页授予前摄权限"; return
        }
        val t = Trial(scene)
        trial = t
        scenarios.isEnabled = false; prepare.isEnabled = false; stop.isEnabled = true
        status.text = "正在准备两组模型和课堂模板…"
        worker.execute {
            try {
                t.engine = PairedFieldEngine(this, IdentityRepository.classroom(this))
                main.post { if (!t.stopped) bind(t) }
            } catch (e: Exception) {
                main.post { end(t,"PREPARE_ERROR", if (e is IllegalArgumentException) "请先确认课堂库有一个本人身份" else "模型准备失败") }
            }
        }
    }

    private fun bind(t: Trial) {
        val future = ProcessCameraProvider.getInstance(this)
        future.addListener({
            if (t.stopped) return@addListener
            try {
                val p = future.get()
                provider = p
                val rotation = preview.display.rotation
                val view = Preview.Builder().setTargetRotation(rotation).build()
                cameraPreview = view
                view.setSurfaceProvider(preview.surfaceProvider)
                val use = ImageAnalysis.Builder().setTargetResolution(Size(640,480)).setTargetRotation(rotation)
                    .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST).build()
                analysis = use
                use.setAnalyzer(worker) { image -> analyze(t, image) }
                p.bindToLifecycle(this, CameraSelector.DEFAULT_FRONT_CAMERA, view, use)
            } catch (_: Exception) { end(t,"CAMERA_ERROR","无法启动前摄") }
        }, ContextCompat.getMainExecutor(this))
    }

    private fun begin(t: Trial) {
        start.isEnabled = false
        worker.execute {
            if (t.stopped) return@execute
            try {
                val record = FieldRecord(FieldRecord.directory(this), t.scene, checkNotNull(t.engine).version)
                record.save("STARTED", 0)
                t.record = record
                main.post {
                    if (!t.stopped) {
                        t.startMs = SystemClock.elapsedRealtime()
                        tick.run()
                    }
                }
            } catch (_: Exception) { main.post { end(t,"SAVE_ERROR","无法创建本次记录") } }
        }
    }

    private fun analyze(t: Trial, image: ImageProxy) {
        try {
            if (t.stopped) return
            if (!t.sawFrame) {
                t.sawFrame = true
                main.post { if (!t.stopped) { status.text = "预览就绪。请摆好当前场景，点开始。"; start.isEnabled = true } }
            }
            val since = t.startMs
            if (since < 0) return
            val elapsed = SystemClock.elapsedRealtime() - since
            if (elapsed !in 0 until FieldRecord.WINDOW_MS) return
            val record = checkNotNull(t.record)
            val engine = checkNotNull(t.engine)
            val index = t.frames + 1
            val crop = image.cropRect
            val rgb = try {
                FrameTransformer.rgb(crop.width(),crop.height(),image.planes.map {
                    FrameTransformer.Plane(it.buffer.duplicate(),it.rowStride,it.pixelStride)
                },image.imageInfo.rotationDegrees,crop.left,crop.top)
            } catch (e: Exception) {
                engine.reset()
                record.rows.put(JSONObject().put("frame",index).put("elapsed_ms",elapsed).put("error","INPUT_ERROR"))
                t.frames = index
                return
            }
            try {
                record.rows.put(engine.pair(rgb,index,elapsed))
                t.frames = index
            } catch (_: IllegalStateException) {
                record.rows.put(JSONObject().put("frame",index).put("elapsed_ms",elapsed).put("error","PAIR_INVALID"))
                t.frames = index
                main.post { end(t,"PAIR_INVALID","模板或配对状态已变化，本次提前结束") }
            } finally { rgb.bytes.fill(0) }
        } finally { image.close() }
    }

    private fun end(t: Trial, reason: String, message: String? = null) {
        if (trial !== t || t.stopped) return
        t.stopped = true
        main.removeCallbacks(tick)
        val duration = if (t.startMs < 0) 0L else SystemClock.elapsedRealtime()-t.startMs
        start.isEnabled = false; stop.isEnabled = false
        analysis?.clearAnalyzer()
        listOfNotNull(analysis,cameraPreview).forEach { provider?.unbind(it) }
        analysis = null; cameraPreview = null
        status.text = "正在结束…"
        worker.execute {
            var text = message ?: "预览已关闭"
            try {
                t.record?.let {
                    val finalReason = if (reason == "WINDOW_COMPLETE" && t.frames == 0) "NO_FRAMES" else reason
                    it.save(finalReason, duration)
                    val label = when(finalReason) { "WINDOW_COMPLETE" -> "已完成"; "NO_FRAMES" -> "无输入帧"; else -> "提前结束" }
                    text = "${t.scene.title} · $label · 已保存 ${t.frames} 帧的数值记录"
                }
            } catch (_: Exception) { text = "记录保存失败，未确认完成" }
            finally { t.engine?.close(); t.engine = null }
            main.post {
                if (!isDestroyed && !worker.isShutdown) {
                    trial = null; scenarios.isEnabled = true; prepare.isEnabled = true
                    status.text = text; refreshCounts()
                }
            }
        }
    }
    override fun onStop() { trial?.let { end(it,"PAGE_STOP") }; super.onStop() }
    override fun onDestroy() { worker.shutdown(); super.onDestroy() }
}
