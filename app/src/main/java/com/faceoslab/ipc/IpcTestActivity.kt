package com.faceoslab.ipc

import android.os.Bundle
import android.os.Process
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.activity.ComponentActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import com.faceoslab.R
import com.faceoslab.ui.TelemetryCard
import com.faceoslab.ui.ClassroomStyle
import java.util.Locale

class IpcTestActivity : ComponentActivity() {
    private lateinit var gateway: RemoteGateway
    private val stats = IpcDisplayStats()
    private val lines = ArrayDeque<String>()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        val scroll = ScrollView(this)
        val content = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        fun row() = LinearLayout.LayoutParams(-1,-2).apply { topMargin = ClassroomStyle.dp(this@IpcTestActivity,8) }
        val dashboard = TelemetryCard(this)
        val main = dashboard.metric("主进程 PID")
        val service = dashboard.metric("服务 PID")
        val counts = dashboard.reading("已发送 / 成功返回")
        val request = dashboard.reading("最近请求")
        val accept = dashboard.reading("发送至服务接纳")
        val callback = dashboard.reading("结果回传")
        val roundTrip = dashboard.reading("往返 · 含服务端等待 100 ms")
        val log = ClassroomStyle.label(TextView(this),14f)
        content.addView(dashboard, row())
        fun render() {
            val ready = stats.connection == "READY"
            ClassroomStyle.badgeState(dashboard.badge, if (ready) "BOUND · READY" else stats.connection,
                if (ready) R.color.classroom_success else R.color.classroom_secondary)
            main.text = Process.myPid().toString()
            service.text = stats.servicePid?.toString() ?: "—"
            counts.text = "${stats.sent} / ${stats.completed}"
            request.text = stats.requestId?.toString() ?: "—"
            accept.text = duration(stats.acceptNs)
            callback.text = duration(stats.callbackNs)
            roundTrip.text = duration(stats.roundTripNs)
        }
        gateway = RemoteGateway(this) { event ->
            stats.record(event)
            render()
            if (lines.size >= 80) lines.removeFirst()
            lines.addLast("${event.state} id=${event.requestId} value=${event.value} PID/TID=${event.pid}/${event.tid}")
            log.text = lines.joinToString("\n")
        }
        fun button(label: Int, action: () -> Unit) {
            val control = Button(this).apply { setText(label); setOnClickListener { action() } }
            content.addView(ClassroomStyle.button(control, primary = label == R.string.ipc_connect), row())
        }
        button(R.string.ipc_connect) { gateway.close(); gateway.bind() }
        button(R.string.ipc_send) { gateway.submit(7, 100) }
        button(R.string.ipc_fail) { gateway.submit(7, 100, true) }
        button(R.string.ipc_unbind) { gateway.close() }
        content.addView(log)
        scroll.addView(content)
        setContentView(ClassroomStyle.page(this, getString(R.string.ipc_test_title), scroll, getString(R.string.ipc_back)) { finish() })
        render()
    }

    private fun duration(ns: Long?): String =
        ns?.let { String.format(Locale.ROOT, "%.3f ms", it / 1_000_000.0) } ?: "—"

    override fun onStop() {
        gateway.close()
        super.onStop()
    }
}
