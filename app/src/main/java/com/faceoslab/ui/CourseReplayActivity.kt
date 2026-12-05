package com.faceoslab.ui

import android.os.Bundle
import android.webkit.WebView
import android.widget.Button
import android.widget.LinearLayout
import androidx.activity.ComponentActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import com.faceoslab.R

class CourseReplayActivity : ComponentActivity() {
    private lateinit var page: WebView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val layout = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        ViewCompat.setOnApplyWindowInsetsListener(layout) { view, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            view.setPadding(bars.left, bars.top, bars.right, bars.bottom)
            insets
        }
        layout.addView(ClassroomStyle.button(Button(this).apply {
            setText(R.string.course_replay_back)
            setOnClickListener { finish() }
        }))
        page = WebView(this).apply {
            settings.useWideViewPort = true
            settings.blockNetworkLoads = true
            loadUrl("file:///android_asset/course/replay.html")
        }
        layout.addView(page, LinearLayout.LayoutParams(-1, 0, 1f))
        setContentView(layout)
    }

    override fun onDestroy() {
        (page.parent as? LinearLayout)?.removeView(page)
        page.destroy()
        super.onDestroy()
    }
}
