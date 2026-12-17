package com.faceoslab.ui

import android.app.Activity
import android.view.View
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.ViewCompat
import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.graphics.drawable.StateListDrawable
import android.view.Gravity
import android.widget.*
import android.animation.ObjectAnimator
import android.animation.StateListAnimator
import com.faceoslab.R
import kotlin.math.roundToInt

internal object ClassroomStyle {
    fun dp(context: Context, value: Int) = (value * context.resources.displayMetrics.density).roundToInt()
    fun shape(c: Context, fill: Int, radius: Int, border: Int? = null) = GradientDrawable().apply {
        setColor(c.getColor(fill))
        cornerRadius = c.resources.getDimension(radius)
        if (border != null) setStroke(c.resources.getDimensionPixelSize(R.dimen.lab_border), c.getColor(border))
    }
    fun card(c: Context) = shape(c, R.color.classroom_card, R.dimen.lab_card_radius, R.color.classroom_line)
    fun label(view: TextView, size: Float, heading: Boolean = false) = view.apply {
        textSize = size
        setTextColor(context.getColor(if (heading) R.color.classroom_ink else R.color.classroom_secondary))
        typeface = Typeface.create(if (heading) "sans-serif-medium" else "sans-serif", Typeface.NORMAL)
        includeFontPadding = false
        fontFeatureSettings = "tnum"
    }

    fun button(view: Button, primary: Boolean = false, danger: Boolean = false, plain: Boolean = false) = view.apply {
        val c = context
        val face = when { plain || danger -> android.R.color.transparent; primary -> R.color.classroom_accent; else -> R.color.classroom_accent_soft }
        val ink = when { danger -> R.color.classroom_danger; plain -> R.color.classroom_accent; primary -> R.color.classroom_on_accent; else -> R.color.classroom_ink }
        val disabled = intArrayOf(-android.R.attr.state_enabled)
        val fill = StateListDrawable().apply {
            addState(disabled, shape(c, R.color.classroom_accent_soft, R.dimen.lab_button_radius))
            addState(intArrayOf(android.R.attr.state_pressed), shape(c, if (primary) R.color.classroom_pressed else face, R.dimen.lab_button_radius))
            addState(intArrayOf(android.R.attr.state_focused), shape(c, face, R.dimen.lab_button_radius, R.color.classroom_accent))
            addState(intArrayOf(), shape(c, face, R.dimen.lab_button_radius))
        }
        isAllCaps = false
        textSize = 16f
        minHeight = dp(c,48)
        minimumHeight = dp(c,48)
        minWidth = 0
        minimumWidth = 0
        setPadding(dp(c,12),dp(c,8),dp(c,12),dp(c,8))
        stateListAnimator = StateListAnimator().apply {
            addState(disabled, ObjectAnimator.ofFloat(view, View.ALPHA, .4f).apply { duration = 0 })
            addState(intArrayOf(), ObjectAnimator.ofFloat(view, View.ALPHA, 1f).apply { duration = 0 })
        }
        backgroundTintList = null
        background = RippleDrawable(ColorStateList.valueOf(c.getColor(R.color.classroom_ripple)),fill,null)
        setTextColor(ColorStateList(arrayOf(disabled, intArrayOf()), intArrayOf(c.getColor(R.color.classroom_ink), c.getColor(ink))))
        fontFeatureSettings = "tnum"
    }

    fun input(view: EditText) = view.apply {
        setSingleLine()
        setTextColor(context.getColor(R.color.classroom_ink))
        setHintTextColor(context.getColor(R.color.classroom_secondary))
        backgroundTintList = null
        background = StateListDrawable().apply {
            for ((state, border) in listOf(intArrayOf(android.R.attr.state_focused) to R.color.classroom_accent,
                intArrayOf() to R.color.classroom_input_line)) {
                addState(state, shape(view.context, R.color.classroom_card, R.dimen.lab_button_radius, border))
            }
        }
        setPadding(dp(context,12),dp(context,12),dp(context,12),dp(context,12))
    }

    fun page(activity: Activity, title: String, body: View, back: String = "返回", onBack: () -> Unit) = LinearLayout(activity).apply {
        orientation = LinearLayout.VERTICAL
        setBackgroundColor(activity.getColor(R.color.classroom_canvas))
        WindowCompat.setDecorFitsSystemWindows(activity.window, false)
        val margin = resources.getDimensionPixelSize(R.dimen.lab_page_margin)
        ViewCompat.setOnApplyWindowInsetsListener(this) { view, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout() or WindowInsetsCompat.Type.ime())
            view.setPadding(bars.left + margin, bars.top, bars.right + margin, bars.bottom)
            insets
        }
        addView(topBar(activity,title,back,onBack), LinearLayout.LayoutParams(-1,-2))
        addView(body, LinearLayout.LayoutParams(-1,0,1f))
    }

    fun topBar(c: Context, title: String, back: String = "返回", onBack: () -> Unit) = LinearLayout(c).apply {
        gravity = Gravity.CENTER_VERTICAL
        val control = button(Button(c), plain = true).apply {
            text = back
            setCompoundDrawablesRelativeWithIntrinsicBounds(R.drawable.lab_back,0,0,0)
            compoundDrawableTintList = ColorStateList.valueOf(c.getColor(R.color.classroom_accent))
            setOnClickListener { onBack() }
        }
        addView(control)
        addView(label(TextView(c),20f,true).apply { text = title }, LinearLayout.LayoutParams(0,-2,1f).apply { marginStart = dp(c,12) })
    }

    fun badge(c: Context) = label(TextView(c),14f,true).apply {
        background = shape(c,R.color.classroom_alt,R.dimen.lab_pill_radius)
        setPadding(dp(c,12),dp(c,4),dp(c,12),dp(c,4))
    }
    fun badgeState(v: TextView, title: String, color: Int) {
        v.text = title
        val dot = GradientDrawable().apply {
            shape = GradientDrawable.OVAL
            setColor(v.context.getColor(color))
            setBounds(0,0,dp(v.context,8),dp(v.context,8))
        }
        v.compoundDrawablePadding = dp(v.context,8)
        v.setCompoundDrawablesRelative(dot,null,null,null)
    }
}
