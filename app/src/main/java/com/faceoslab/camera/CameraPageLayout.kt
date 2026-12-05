package com.faceoslab.camera

import android.content.Context
import android.content.res.Configuration
import android.view.Gravity
import android.widget.*
import com.faceoslab.R
import com.faceoslab.ui.ClassroomStyle

/** Keep the overlay and preview in the same viewport as controls scroll independently. */
internal open class CameraPageLayout(context: Context) : LinearLayout(context) {
    val camera = FrameLayout(context)
    val content = LinearLayout(context).apply { orientation = VERTICAL }

    init {
        val wide = resources.configuration.orientation == Configuration.ORIENTATION_LANDSCAPE
        orientation = if (wide) HORIZONTAL else VERTICAL
        setBackgroundColor(context.getColor(R.color.classroom_canvas))
        camera.background = ClassroomStyle.shape(context, R.color.classroom_preview, R.dimen.lab_card_radius)
        camera.clipToOutline = true
        addView(camera, if (wide) LayoutParams(0,-1,1f) else LayoutParams(-1,0,.44f))
        val scroll = ScrollView(context).apply { addView(content); isFillViewport = true }
        val gap = resources.getDimensionPixelSize(R.dimen.lab_page_margin)
        val pane = if (wide) LayoutParams(0,-1,1f).apply { marginStart = gap }
            else LayoutParams(-1,0,.56f).apply { topMargin = gap }
        addView(scroll,pane)
    }

    fun previewBadge(): TextView {
        val label = ClassroomStyle.label(TextView(context),13f,true).apply {
            background = ClassroomStyle.shape(context,R.color.classroom_overlay,R.dimen.lab_pill_radius)
            setTextColor(context.getColor(R.color.classroom_on_accent))
            setPadding(ClassroomStyle.dp(context,12),ClassroomStyle.dp(context,4),ClassroomStyle.dp(context,12),ClassroomStyle.dp(context,4))
            text = "前摄 · 等待画面"
        }
        val margin = ClassroomStyle.dp(context,12)
        camera.addView(label,FrameLayout.LayoutParams(-2,-2,Gravity.TOP or Gravity.START).apply {
            topMargin = margin
            marginStart = margin
        })
        return label
    }
}
