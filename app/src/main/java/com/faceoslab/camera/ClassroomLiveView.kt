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
import com.faceoslab.ui.ClassroomStyle

/** Camera and overlay share one viewport. Scrolling controls never resizes that viewport. */
internal class ClassroomLiveView(context: Context, enrolling: Boolean) : LinearLayout(context) {
    constructor(context: Context) : this(context, false)
    val camera = FrameLayout(context)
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
        background = ClassroomStyle.surface(context, context.getColor(R.color.classroom_card), 16)
        setPadding(dp(14), dp(12), dp(14), dp(12))
    }

    init {
        val wide = context.resources.configuration.orientation == Configuration.ORIENTATION_LANDSCAPE
        orientation = if (wide) HORIZONTAL else VERTICAL
        setBackgroundColor(context.getColor(R.color.classroom_canvas))
        camera.background = ClassroomStyle.surface(context, Color.rgb(25, 24, 28), 18)
        camera.clipToOutline = true
        addView(camera, if (wide) LayoutParams(0, -1, 1f) else LayoutParams(-1, 0, .44f))
        val content = column()
        val scroll = ScrollView(context).apply { addView(content); isFillViewport = true }
        val pane = if (wide) LayoutParams(0, -1, 1f).apply { marginStart = dp(10) }
                   else LayoutParams(-1, 0, .56f).apply { topMargin = dp(10) }
        addView(scroll, pane)

        val result = card()
        result.addView(label(14f).apply { text = if (enrolling) "课堂注册" else "识别结果" })
        result.addView(headline, space(5))
        result.addView(measurements)
        measurements.addView(frame, space(6))
        val row = LinearLayout(context)
        measurements.addView(row, space(10))
        for ((name, value) in listOf("检测阶段" to detection, "回调至应用" to latency)) {
            val metric = column()
            metric.addView(label(13f).apply { text = name })
            metric.addView(value, space(2))
            row.addView(metric, LayoutParams(0, -2, 1f))
        }
        clearFrame()
        content.addView(result)
        content.addView(controls, space(8))
        content.addView(details, space(8))
        fun section(title: String): TextView {
            val group = card()
            group.addView(label(16f, true).apply { text = title })
            val value = label(15f).apply { setLineSpacing(dp(3).toFloat(), 1f) }
            group.addView(value, space(6))
            details.addView(group, space(4))
            return value
        }
        process = section("进程与帧队列")
        resourcesText = section("性能与资源")
        stages = section("最近一帧")
        models = section("模型阶段统计")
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
        process.text = snapshot.queue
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
