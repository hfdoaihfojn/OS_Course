package com.faceoslab.ui

import android.os.Bundle
import android.webkit.WebView
import android.widget.LinearLayout
import androidx.activity.ComponentActivity
import com.faceoslab.R

class CourseReplayActivity : ComponentActivity() {
    private lateinit var page: WebView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        page = WebView(this).apply {
            settings.useWideViewPort = true
            settings.blockNetworkLoads = true
            loadUrl("file:///android_asset/course/replay.html#app")
        }
        setContentView(ClassroomStyle.page(this, getString(R.string.course_replay), page, getString(R.string.course_replay_back)) { finish() })
    }

    override fun onDestroy() {
        (page.parent as? LinearLayout)?.removeView(page)
        page.destroy()
        super.onDestroy()
    }
}
