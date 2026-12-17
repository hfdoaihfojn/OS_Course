package com.faceoslab.camera

import android.content.Context
import android.content.res.Configuration
import android.graphics.Color
import android.view.View
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import com.faceoslab.R
import com.faceoslab.identity.DecisionPolicy
import com.faceoslab.ui.showReadingRows
import com.faceoslab.ui.TelemetryCard
import com.faceoslab.ui.ClassroomStyle

/** Camera and overlay share one viewport. Scrolling controls never resizes that viewport. */
internal class ClassroomLiveView(context: Context, enrolling: Boolean) : CameraPageLayout(context) {
    constructor(context: Context) : this(context, false)
    val headline = ClassroomStyle.label(TextView(context), 23f, heading = true)
    val controls = column()
    private val measurements = column()
    private val details = column()
    private val frame = label(14f)
    private val detection = label(19f, true)
    private val latency = label(19f, true)
    private val process: TextView
    private val resourcesText: TextView
    private val stages: TextView
    private val models: TextView

    private fun dp(value: Int) = ClassroomStyle.dp(context, value)
    private fun label(size: Float, heading: Boolean = false) =
        ClassroomStyle.label(TextView(context), size, heading)
    private fun column() = LinearLayout(context).apply { orientation = VERTICAL }
    private fun space(height: Int) = LayoutParams(-1, -2).apply { topMargin = dp(height) }
    private fun card() = column().apply {
        background = ClassroomStyle.card(context)
        setPadding(dp(16), dp(16), dp(16), dp(16))
    }

    init {
        val result = card()
        result.addView(label(14f).apply { text = if (enrolling) "课堂注册" else "识别结果" })
        result.addView(headline, space(4))
        result.addView(measurements)
        measurements.addView(frame, space(8))
        val row = LinearLayout(context)
        measurements.addView(row, space(12))
        for ((name, value) in listOf("检测阶段" to detection, "回调至应用" to latency)) {
            val metric = column()
            metric.addView(label(13f).apply { text = name })
            metric.addView(value, space(4))
            row.addView(metric, LayoutParams(0, -2, 1f))
        }
        clearFrame()
        content.addView(result)
        content.addView(controls, space(8))
        content.addView(details, space(16))
        val monitorCard = TelemetryCard(context)
        ClassroomStyle.badgeState(monitorCard.badge, "课堂单进程 · 本地运行", R.color.classroom_success)
        process = monitorCard.section("进程与帧队列")
        resourcesText = monitorCard.section("性能与资源")
        stages = monitorCard.section("最近一帧")
        models = monitorCard.section("模型阶段统计")
        // The outer camera pane already reserves the navigation inset.
        details.setPadding(0, 0, 0, dp(24))
        details.addView(monitorCard)
        hideMonitor()
    }

    fun showFrame(id: Long, count: Int, detectionMs: Long?, elapsedMs: Long) {
        frame.text = context.getString(R.string.classroom_frame_count, count, id)
        detection.text = detectionMs?.let { context.getString(R.string.classroom_duration_ms, it) } ?: "—"
        latency.text = context.getString(R.string.classroom_duration_ms, elapsedMs)
        measurements.visibility = View.VISIBLE
    }

    fun showDecision(status: DecisionPolicy.Status?) {
        val color = when (status) {
            DecisionPolicy.Status.MATCH -> R.color.classroom_match
            DecisionPolicy.Status.UNKNOWN, DecisionPolicy.Status.UNCERTAIN -> R.color.classroom_unknown
            DecisionPolicy.Status.ATTACK_SUSPECTED -> R.color.classroom_attack
            else -> R.color.classroom_ink
        }
        headline.setTextColor(context.getColor(color))
    }

    fun clearFrame() {
        showDecision(null)
        measurements.visibility = View.GONE
        frame.text = ""
        detection.text = ""
        latency.text = ""
    }

    fun showMonitor(snapshot: ClassroomMonitor.Readings) {
        process.showReadingRows(snapshot.queue)
        resourcesText.text = snapshot.performance
        stages.text = snapshot.stages
        models.text = snapshot.models
        details.visibility = View.VISIBLE
    }

    fun hideMonitor() {
        details.visibility = View.GONE
        process.text = ""
        resourcesText.text = ""
        stages.text = ""
        models.text = ""
    }
}
