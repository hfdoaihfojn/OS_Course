package com.faceoslab.camera

import android.os.Process
import android.os.SystemClock
import java.util.Locale

/** One observation window per open panel. Only completed UI updates publish stage timings. */
internal class ClassroomMonitor {
    private val started = SystemClock.elapsedRealtime()
    private var lastSample = started
    private var lastCpu = Process.getElapsedCpuTime()
    private var admitted = 0L
    private var droppedBusy = 0L
    private var applied = 0L
    private var last: Frame? = null
    private var current: Frame? = null
    private var appliedAt = 0L
    private var detectedMs = 0L
    private var handoffs: FrameHandoffTimes.Durations? = null
    private val requestTimes = RecentRequestTimes()
    private val detectionTimes = RecentRequestTimes()
    private val padTimes = RecentRequestTimes()
    private val featureTimes = RecentRequestTimes()
    val windowFrames = WindowFrameCounts()

    class Frame(val id: Long, val cameraTid: Int, val callbackNs: Long) {
        val timing = FrameHandoffTimes(callbackNs)
        @Volatile var phase = "准备相机输入"
        val cameraThread = Thread.currentThread().name
        var workerThread = ""
            private set
        var inferenceTid = 0
            private set
        var padNs: Long? = null
            private set
        var embedNs: Long? = null
            private set
        private var padStart = 0L
        private var embedStart = 0L

        fun startInference() {
            phase = "推理线程处理"
            timing.workerStarted = SystemClock.elapsedRealtimeNanos()
            inferenceTid = Process.myTid()
            workerThread = Thread.currentThread().name
        }

        fun stage(name: String) {
            when (name) {
                "M4_PAD_START" -> padStart = SystemClock.elapsedRealtimeNanos()
                "M4_PAD_END" -> padNs = SystemClock.elapsedRealtimeNanos() - padStart
                "M4_EMBED_START" -> embedStart = SystemClock.elapsedRealtimeNanos()
                "M4_EMBED_END" -> embedNs = SystemClock.elapsedRealtimeNanos() - embedStart
            }
        }
    }

    @Synchronized fun admit(id: Long, callbackNs: Long = SystemClock.elapsedRealtimeNanos()): Frame {
        admitted++
        return Frame(id, Process.myTid(), callbackNs).also { current = it }
    }

    @Synchronized fun finish(id: Long) {
        if (current?.id == id) current = null
    }

    @Synchronized fun awaitingUi(id: Long) {
        current?.takeIf { it.id == id }?.phase = "等待主线程应用"
    }

    @Synchronized fun dropBusy() { droppedBusy++ }

    @Synchronized fun publish(frame: Frame, detectorNs: Long) {
        val appliedNs = SystemClock.elapsedRealtimeNanos()
        requestTimes.add(appliedNs - frame.callbackNs)
        detectionTimes.add(detectorNs)
        padTimes.add(frame.padNs)
        featureTimes.add(frame.embedNs)
        handoffs = frame.timing.finish(appliedNs)
        applied++
        last = frame
        detectedMs = detectorNs / 1_000_000
        appliedAt = SystemClock.elapsedRealtime()
    }

    @Synchronized fun invalidateFrame() { last = null }

    data class Readings(val queue: String, val performance: String, val stages: String, val models: String)

    /** Sample once on the UI thread for all three visible groups. */
    @Synchronized fun readings(available: Int): Readings {
        val now = SystemClock.elapsedRealtime()
        val cpu = Process.getElapsedCpuTime()
        val interval = now - lastSample
        val cpuText = if (interval > 0) "${(cpu - lastCpu) * 100 / interval}%" else "采样中"
        lastSample = now
        lastCpu = cpu
        val runtime = Runtime.getRuntime()
        val heapMiB = (runtime.totalMemory() - runtime.freeMemory()) / (1024 * 1024)
        val fps = if (now > started) String.format(Locale.ROOT, "%.1f", applied * 1000.0 / (now - started)) else "—"
        val queue = buildString {
            append("课堂单进程  PID ${Process.myPid()} · UI TID ${Process.myTid()}\n")
            append("准入 $admitted · 忙丢弃 $droppedBusy · 已应用 $applied · 占用 ${1 - available}/1\n")
            val offered = admitted + droppedBusy
            val dropRate = if (offered == 0L) "等待回调" else
                String.format(Locale.ROOT, "%.1f%%", 100.0 * droppedBusy / offered)
            append("本进程信号量 · 可用许可 $available/1 · 忙丢弃率 $dropRate（应用不排队）")
            val task = current
            val phase = task?.let { "帧 ${it.id} · ${it.phase}" }
                ?: if (available == 0) "已占用，等待本窗任务记录" else "空闲"
            append("\n当前应用任务：$phase\n执行器：相机分析 1 线程 · 推理 1 线程")
        }
        val performance = buildString {
            append("开窗平均 $fps 结果/秒 · 进程 CPU $cpuText · Java 堆 $heapMiB MiB\n")
            val latency = requestTimes.summary()?.let { "${millisText(it.p50)} / ${millisText(it.p95)} ms" } ?: "等待结果"
            append("回调至应用 P50 / P95：$latency（最近 ${requestTimes.size} 帧）\n")
            val count = windowFrames.comparable
            val budget = when {
                android.os.Build.VERSION.SDK_INT < 31 -> "此系统无逐帧预算"
                count == 0L -> "等待有效窗口帧"
                else -> "${windowFrames.overBudget}/$count"
            }
            append("窗口绘制超预算：$budget · 漏收绘制报告 ${windowFrames.droppedReports}")
        }
        val stages = buildString {
            val f = last
            if (f == null) append("等待可显示的帧")
            else {
                append("最近应用帧 ${f.id}（${now-appliedAt} ms 前）\n")
                append("分析 TID ${f.cameraTid} ${f.cameraThread} · 推理 TID ${f.inferenceTid} ${f.workerThread}\n")
                handoffs?.let {
                    append("输入准备 ${millisText(it.input)} ms · 等待工作线程 ${millisText(it.waitForWorker)} ms\n")
                    append("工作线程处理 ${millisText(it.worker)} ms · 回传至界面应用 ${millisText(it.returnToUi)} ms\n")
                }
                append("检测 $detectedMs ms · 活体 ${duration(f.padNs)} · 特征 ${duration(f.embedNs)}")
            }
        }
        val models = listOf("检测" to detectionTimes, "活体" to padTimes, "特征" to featureTimes).joinToString("\n") { (label, times) ->
            val summary = times.summary()
            if (summary == null) "$label　0/${times.size} 帧"
            else String.format(Locale.ROOT, "%s　%d/%d 帧　%.1f / %.1f / %.1f", label, summary.count, times.size,
                summary.meanNs / 1e6, summary.p50 / 1e6, summary.p95 / 1e6)
        }
        return Readings(queue, performance, stages, "执行帧／最近应用帧 · 均值 / P50 / P95（ms）\n$models")
    }

    private fun duration(ns: Long?) = ns?.let { "${millisText(it)} ms" } ?: "未执行"
}
