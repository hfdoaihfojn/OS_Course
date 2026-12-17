package com.faceoslab.ipc

import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.Process
import android.os.SystemClock
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.activity.ComponentActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import com.faceoslab.R
import com.faceoslab.ui.showReadingRows
import com.faceoslab.ui.TelemetryCard
import com.faceoslab.ui.ClassroomStyle
import com.faceoslab.ipc.RecoveryCycle.Phase
import org.json.JSONObject
import java.lang.ref.WeakReference

/** Foreground, fixed-input experiment. A new gateway never shares a session or slot with its predecessor. */
class RecoveryActivity : ComponentActivity() {
    private val main = Handler(Looper.getMainLooper())
    private val cycle = RecoveryCycle()
    private var gateway: PoolGateway? = null
    private var remotePid: Int? = null
    private var request: Long? = null
    private var started = 0L
    private var timeout: Runnable? = null
    private var cleanupMessage = ""
    private var readings = RecoveryReadings()
    private var mode = ProbeMode.VERIFY
    private lateinit var dashboard: TelemetryCard
    private lateinit var localPid: TextView
    private lateinit var servicePid: TextView
    private lateinit var traffic: TextView
    private lateinit var ipcTimes: TextView
    private lateinit var status: TextView
    private lateinit var log: TextView
    private lateinit var connect: Button
    private lateinit var fault: Button
    private lateinit var slow: Button
    private lateinit var repeatProbe: Button
    private lateinit var cleanup: Button
    private val lines = ArrayDeque<String>()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val content = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        val scroll = ScrollView(this).apply { addView(content) }
        fun row(top: Int) = LinearLayout.LayoutParams(-1, -2).apply {
            topMargin = ClassroomStyle.dp(this@RecoveryActivity, top)
        }
        fun button(title: String, primary: Boolean = false, action: () -> Unit) = Button(this).apply {
            text = title
            setOnClickListener { action() }
            ClassroomStyle.button(this, primary)
            content.addView(this, row(8))
        }
        content.addView(ClassroomStyle.label(TextView(this), 15f).apply { setText(R.string.ipc_model_recovery_scope) }, row(8))
        dashboard = TelemetryCard(this)
        localPid = dashboard.metric("本机应用")
        servicePid = dashboard.metric("推理服务")
        traffic = dashboard.section("请求统计")
        ipcTimes = dashboard.section("IPC 耗时")
        status = dashboard.reading("异常与恢复")
        content.addView(dashboard, row(16))
        connect = button("连接并验证三模型", primary = true) {
            if (cycle.start()) { lines.clear(); started = SystemClock.elapsedRealtime(); bindEpoch() }
        }
        repeatProbe = button("再运行一次固定输入", primary = true) {
            if (cycle.verifyAgain()) { submit(ProbeMode.VERIFY); render() }
        }
        fault = button("模拟推理服务意外退出") {
            if (cycle.inject()) { submit(ProbeMode.EXIT); render() }
        }
        slow = button("模拟请求超时") {
            if (cycle.inject()) { submit(ProbeMode.SLOW); render() }
        }
        cleanup = button("重试旧会话清理") { gateway?.retryRecoveryCleanup() }
        log = ClassroomStyle.label(TextView(this), 14f).also { content.addView(it, row(12)) }
        setContentView(ClassroomStyle.page(this, "推理服务恢复实验", scroll) { finish() })
        render()
    }

    private fun bindEpoch() {
        val tag = cycle.epoch
        remotePid = null
        request = null
        readings = RecoveryReadings()
        cleanupMessage = ""
        val owner = WeakReference(this)
        val handler = main
        val next = PoolGateway.recoveryProbe(this) { row ->
            handler.post { owner.get()?.onEvent(tag, row) }
        }
        gateway = next
        next.timeoutMs = 45_000
        append("开始连接 · ${next.session}")
        watch(15_000, "服务连接或共享槽注册超时")
        next.bind()
        render()
    }

    private fun watch(ms: Long, reason: String) {
        cancelWatch()
        val tag = cycle.epoch
        timeout = Runnable {
            if (tag == cycle.epoch) { cycle.fail(tag, reason); drain(); render() }
        }.also { main.postDelayed(it, ms) }
    }
    private fun cancelWatch() { timeout?.let(main::removeCallbacks); timeout = null }
    private fun submit(probe: ProbeMode) {
        mode = probe
        request = gateway?.submitRecoveryProbe(probe)
        if (request == null) {
            cycle.fail(cycle.epoch, "推理服务已不可用")
            drain()
        } else watch(45_000, if (probe == ProbeMode.EXIT) "等待服务退出通知超时" else "三模型结果或释放凭据等待超时")
    }
    private fun drain() {
        if (cycle.phase != Phase.DRAINING) return
        cancelWatch()
        gateway?.close()
        val tag = cycle.epoch
        timeout = Runnable {
            if (tag == cycle.epoch && cycle.phase == Phase.DRAINING) {
                cleanupMessage = "清理等待超过 8 秒，仍在等待旧槽的释放凭据"
                render()
            }
        }.also { main.postDelayed(it, 8000) }
    }

    private fun onEvent(tag: Long, row: Map<String, Any>) {
        if (tag != cycle.epoch || isDestroyed) return
        val observedMs = SystemClock.elapsedRealtime()
        val id = row["request"] as? Long
        when (val state = row["state"]) {
            "REMOTE_READY" -> { remotePid = row["remote_pid"] as? Int; append("服务握手 · PID $remotePid") }
            "REMOTE_REGISTERED" -> if (cycle.registered(tag)) {
                append("共享槽就绪，开始三模型固定输入")
                submit(ProbeMode.VERIFY)
            }
            "SENT" -> if (id != null) readings.dispatch(id, row.getValue("sent_ns") as Long)
            "REMOTE_ACCEPTED" -> if (id != null) readings.accept(id, row.getValue("remote_ns") as Long)
            "REMOTE_RUN_START" -> append("请求 $id 开始 · 服务 PID ${row["remote_pid"]}")
            "REMOTE_MODELS_LOADED" -> if (id == request && cycle.phase == Phase.WARMING) append("三模型已加载 · 请求 $id")
            "PROBE_OUTPUT" -> if (id == request && cycle.phase == Phase.WARMING) {
                readings.output(checkNotNull(id), row.getValue("remote_ns") as Long, row.getValue("received_ns") as Long)
                val fields = runCatching {
                    val json = JSONObject(row["digest"] as String)
                    json.keys().asSequence().associateWith { json.get(it).toString() }
                }.getOrDefault(emptyMap())
                cycle.output(tag, RecoveryFixture.matches(fields))
                drain()
            }
            "TIMEOUT" -> if (id != null && id == request) {
                readings.timeout(id)
                append("请求 $id 超时，等待共享槽释放")
                cycle.observedFailure(tag, "请求 $id 超时（TIMEOUT）", observedMs, remotePid)
                drain()
            }
            "LATE_PROBE_RESULT" -> if (id != null && id == request) {
                readings.lateResult(id)
                append("请求 $id 迟到结果已丢弃")
            }
            "LOCAL_CLOSED" -> append("旧槽本地映射和描述符已关闭")
            "PHYSICAL_RELEASED" -> if (id == request && cycle.phase == Phase.WARMING) {
                cycle.released(tag, observedMs, remotePid)
                if (cycle.phase == Phase.READY) { cancelWatch(); append("请求 $id 输出已核对，槽已释放") }
                else drain()
            }
            "BINDER_DEAD", "BINDING_DIED", "DISCONNECTED" -> {
                append("服务连接中断 · $state · 原 PID ${remotePid ?: "—"}")
                cycle.observedFailure(tag, "推理服务连接中断（$state），旧请求已作废", observedMs, remotePid)
                drain()
            }
            "BIND_FAILED","NULL_BINDING","HELLO_FAILED","REGISTER_FAILED","REGISTER_REJECTED_RELEASED",
            "REMOTE_REGISTER_REJECTED_RELEASED","REMOTE_REGISTER_REJECTED_UNCONFIRMED","FAILED_RUN",
            "FAILED_EXECUTOR","FAILED_NO_RESULT","REJECTED","TRANSPORT_UNCONFIRMED" -> {
                cycle.fail(tag, "推理请求或连接失败（$state）")
                drain()
            }
            "RETAINED_UNCONFIRMED","LOCAL_CLOSE_FAILED","UNBIND_FAILED","CLOSE_UNCONFIRMED" -> {
                cleanupMessage = "旧连接或资源尚未确认释放（$state）"
            }
            "UNBOUND" -> {
                cancelWatch()
                gateway = null
                remotePid = null
                cleanupMessage = ""
                append("旧会话已解绑")
                cycle.retired(tag)?.let { delay ->
                    append("${delay} ms 后重连")
                    main.postDelayed({ if (cycle.reconnect(tag)) bindEpoch() }, delay)
                }
            }
            else -> return
        }
        render()
    }

    private fun append(message: String) {
        val line = "+${SystemClock.elapsedRealtime()-started} ms · 第 ${cycle.epoch} 代 · $message"
        android.util.Log.i("FaceOSRecovery", line)
        if (lines.size == 32) lines.removeFirst()
        lines.addLast(line)
        log.text = lines.joinToString("\n")
    }
    private fun render() {
        val state = when (cycle.phase) {
            Phase.IDLE -> "等待连接"
            Phase.CONNECTING -> "正在连接推理服务"
            Phase.WARMING -> "正在运行三模型并验证固定输入"
            Phase.READY -> if (cycle.retries == 0) "三模型推理已就绪" else "重连成功，三模型输出已核对"
            Phase.INJECTING -> if (mode == ProbeMode.SLOW) "超时实验：请求期限 100 ms，服务端等待 500 ms" else "已提交故障请求，等待服务退出"
            Phase.DRAINING -> "正在收回旧会话"
            Phase.BACKOFF -> "等待第 ${cycle.retries} 次自动重连"
            Phase.STOPPED -> "已停止，可手动重新连接"
        }
        fun ms(ns:Long?) = ns?.let{java.lang.String.format(java.util.Locale.ROOT,"%.2f ms",it/1_000_000.0)} ?: "—"
        val bound = cycle.phase == Phase.WARMING || cycle.phase == Phase.READY || cycle.phase == Phase.INJECTING
        val link = when {
            bound -> "BOUND"
            cycle.phase == Phase.CONNECTING -> "BINDING"
            cycle.phase == Phase.DRAINING -> "DRAINING"
            else -> "UNBOUND"
        }
        ClassroomStyle.badgeState(dashboard.badge, "$link · $state", if (bound) R.color.classroom_success else R.color.classroom_secondary)
        localPid.text = "主 PID ${Process.myPid()}"
        servicePid.text = "服务 PID ${remotePid ?: "—"} · 第 ${cycle.epoch} 代"
        traffic.showReadingRows("本代已发送\t${readings.sent}\n按期返回\t${readings.returned}\n超时\t${readings.timeouts}\n迟到丢弃\t${readings.late}")
        ipcTimes.showReadingRows("请求\t${readings.id.takeIf { it > 0 } ?: "—"}\n发送至接纳\t${ms(readings.acceptNs)}\n结果回传\t${ms(readings.replyNs)}\n往返\t${ms(readings.totalNs)}")
        status.text = listOf(
            cycle.failure.takeIf { it.isNotEmpty() }?.let { "最近异常：$it" }.orEmpty(),
            cycle.incident?.let {
                if (it.durationMs == null) "原服务 PID ${it.fromPid ?: "—"} · 尚无恢复读数"
                else "故障通知至验证恢复 ${it.durationMs} ms · 服务 PID ${it.fromPid ?: "—"} → ${it.recoveredPid ?: "—"}"
            }.orEmpty(),
            cleanupMessage).filter { it.isNotBlank() }.joinToString("\n").ifEmpty { "—" }
        connect.isEnabled = cycle.phase == Phase.IDLE || cycle.phase == Phase.STOPPED
        fault.isEnabled = cycle.phase == Phase.READY
        slow.isEnabled = fault.isEnabled
        repeatProbe.isEnabled = fault.isEnabled
        cleanup.visibility = if (cycle.phase == Phase.DRAINING && cleanupMessage.isNotEmpty())
            android.view.View.VISIBLE else android.view.View.GONE
    }
    override fun onStop() {
        cancelWatch()
        cycle.stop()
        gateway?.close()
        render()
        super.onStop()
    }
    override fun onStart() {
        super.onStart()
        if (cycle.phase == Phase.DRAINING) drain()
    }
}
