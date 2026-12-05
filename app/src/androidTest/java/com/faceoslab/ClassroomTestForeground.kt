package com.faceoslab

import android.os.ParcelFileDescriptor
import androidx.test.platform.app.InstrumentationRegistry

internal fun openClassroomHomeForTest() {
    val instrumentation = InstrumentationRegistry.getInstrumentation()
    val context = instrumentation.targetContext
    val home = checkNotNull(context.packageManager.getLaunchIntentForPackage(context.packageName)?.component)
    val output = instrumentation.uiAutomation.executeShellCommand("am start -W -n ${home.flattenToString()}")
    ParcelFileDescriptor.AutoCloseInputStream(output).bufferedReader().use {
        check("Status: ok" in it.readText()) { "课堂首页未能置前" }
    }
}
