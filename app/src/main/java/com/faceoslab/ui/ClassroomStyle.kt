package com.faceoslab.ui

import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.widget.Button
import android.widget.TextView
import kotlin.math.roundToInt

internal object ClassroomStyle {
    val canvas = Color.rgb(243, 245, 247)
    val ink = Color.rgb(26, 35, 42)
    val secondary = Color.rgb(70, 85, 94)
    val accent = Color.rgb(19, 91, 95)
    private val secondaryFill = Color.rgb(222, 234, 234)

    fun dp(context: Context, value: Int) = (value * context.resources.displayMetrics.density).roundToInt()

    fun surface(context: Context, color: Int, radius: Int) = GradientDrawable().apply {
        setColor(color)
        cornerRadius = dp(context, radius).toFloat()
    }

    fun label(view: TextView, size: Float, heading: Boolean = false) = view.apply {
        textSize = size
        setTextColor(if (heading) ink else secondary)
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
        val fill = surface(context, secondaryFill, 12).apply {
            color = ColorStateList(states, intArrayOf(canvas, if (primary) accent else secondaryFill))
        }
        backgroundTintList = null
        background = RippleDrawable(ColorStateList.valueOf(0x24004444), fill, null)
        setTextColor(ColorStateList(states, intArrayOf(secondary, if (primary) Color.WHITE else accent)))
    }
}
