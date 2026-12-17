package com.faceoslab.ui

import android.content.Context
import android.view.Gravity
import android.widget.LinearLayout
import android.widget.TextView
import com.faceoslab.R

/** Creates fixed views once. Each screen updates their text from its existing readings. */
internal class TelemetryCard(c: Context) : LinearLayout(c) {
    val badge = ClassroomStyle.badge(c)
    private val grid = LinearLayout(c)

    init {
        orientation = VERTICAL
        background = ClassroomStyle.card(c)
        val inset = resources.getDimensionPixelSize(R.dimen.lab_card_padding)
        setPadding(inset,inset,inset,inset)
        addView(badge,LayoutParams(-2,-2))
        addView(grid, row())
    }
    private fun row() = LayoutParams(-1,-2).apply { topMargin = ClassroomStyle.dp(context,12) }
    fun metric(title: String): TextView {
        val column = LinearLayout(context).apply { orientation = VERTICAL }
        grid.addView(column,LayoutParams(0,-2,1f))
        column.addView(ClassroomStyle.label(TextView(context),13f).apply { text = title })
        return ClassroomStyle.label(TextView(context),17f,true).also { column.addView(it) }
    }
    /** Left-aligned heading above a full-width block of readings. */
    fun section(title: String): TextView {
        addView(ClassroomStyle.label(TextView(context), 16f, true).apply { text = title }, row())
        return ClassroomStyle.label(TextView(context), 15f).also {
            it.setTextColor(context.getColor(R.color.classroom_ink))
            it.setLineSpacing(ClassroomStyle.dp(context, 3).toFloat(), 1f)
            addView(it, LayoutParams(-1, -2).apply { topMargin = ClassroomStyle.dp(context, 4) })
        }
    }

    fun reading(title: String): TextView {
        val line = LinearLayout(context)
        addView(line,row())
        line.addView(ClassroomStyle.label(TextView(context),14f).apply { text = title },LayoutParams(0,-2,0.8f))
        return ClassroomStyle.label(TextView(context),15f,true).apply {
            gravity = Gravity.END
            line.addView(this,LayoutParams(0,-2,1.2f))
        }
    }
}

internal fun TextView.showReadingRows(rows: String) {
    val tab = kotlin.math.ceil(paint.measureText("当前应用任务")).toInt() + ClassroomStyle.dp(context, 16)
    text = android.text.SpannableString(rows).apply {
        setSpan(android.text.style.TabStopSpan.Standard(tab), 0, length, android.text.Spanned.SPAN_INCLUSIVE_EXCLUSIVE)
    }
}
