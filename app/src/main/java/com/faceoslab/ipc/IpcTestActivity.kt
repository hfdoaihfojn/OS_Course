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
        val margin = (16 * resources.displayMetrics.density).toInt()
        ViewCompat.setOnApplyWindowInsetsListener(scroll) { view, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            view.setPadding(bars.left + margin, bars.top + margin, bars.right + margin, bars.bottom + margin)
            insets
        }
        fun row() = LinearLayout.LayoutParams(-1, -2).apply { topMargin = ClassroomStyle.dp(this@IpcTestActivity, 8) }
        val summary = ClassroomStyle.label(TextView(this), 16f, true).apply {
            setPadding(margin, margin, margin, margin)
            background = ClassroomStyle.surface(context, context.getColor(R.color.classroom_feature), 16)
            setTextColor(context.getColor(R.color.classroom_on_feature))
        }
        val log = ClassroomStyle.label(TextView(this), 14f)
        content.addView(ClassroomStyle.label(TextView(this), 24f, true).apply { setText(R.string.ipc_test_title) })
        content.addView(summary, row())
        fun render() {
            summary.text = getString(R.string.ipc_summary, stats.connection, Process.myPid(),
                stats.servicePid?.toString() ?: "—", stats.sent, stats.completed,
                stats.requestId?.toString() ?: "—", duration(stats.acceptNs),
                duration(stats.callbackNs), duration(stats.roundTripNs))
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
        button(R.string.ipc_back) { finish() }
        content.addView(log)
        scroll.addView(content)
        setContentView(scroll)
        render()
    }

    private fun duration(ns: Long?): String =
        ns?.let { String.format(Locale.ROOT, "%.3f ms", it / 1_000_000.0) } ?: "—"

    override fun onStop() {
        gateway.close()
        super.onStop()
    }
}
