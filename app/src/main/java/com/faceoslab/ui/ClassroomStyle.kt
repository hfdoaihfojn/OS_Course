package com.faceoslab.ui

import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.widget.Button
import android.widget.TextView
import com.faceoslab.R
import kotlin.math.roundToInt

internal object ClassroomStyle {
    fun dp(context: Context, value: Int) = (value * context.resources.displayMetrics.density).roundToInt()

    fun surface(context: Context, color: Int, radius: Int) = GradientDrawable().apply {
        setColor(color)
        cornerRadius = dp(context, radius).toFloat()
    }

    fun label(view: TextView, size: Float, heading: Boolean = false) = view.apply {
        textSize = size
        setTextColor(context.getColor(if (heading) R.color.classroom_ink else R.color.classroom_secondary))
        if (heading) typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
        includeFontPadding = false
    }

    fun button(view: Button, primary: Boolean = false) = view.apply {
        isAllCaps = false
        textSize = 16f
        minimumHeight = dp(context, 48)
        minimumWidth = 0
        minWidth = 0
        setPadding(dp(context, 12), dp(context, 6), dp(context, 12), dp(context, 6))
        stateListAnimator = null
        val states = arrayOf(intArrayOf(-android.R.attr.state_enabled), intArrayOf())
        val secondaryFill = context.getColor(R.color.classroom_accent_soft)
        val accent = context.getColor(R.color.classroom_accent)
        val fill = surface(context, secondaryFill, 12).apply {
            color = ColorStateList(states, intArrayOf(context.getColor(R.color.classroom_canvas), if (primary) accent else secondaryFill))
        }
        backgroundTintList = null
        val foreground = context.getColor(if (primary) R.color.classroom_on_accent else R.color.classroom_on_soft)
        val ripple = androidx.core.graphics.ColorUtils.setAlphaComponent(foreground, 32)
        background = RippleDrawable(ColorStateList.valueOf(ripple), fill, null)
        setTextColor(ColorStateList(states, intArrayOf(context.getColor(R.color.classroom_secondary), foreground)))
    }
}
