package com.faceoslab.identity

import android.content.Context
import android.os.Build
import android.system.Os
import android.system.OsConstants
import org.json.JSONObject

internal object ClassroomDemo {
    const val EXTRA = "classroom_single_identity"
    const val SHOW_MONITOR = "show_classroom_monitor"

    fun supported(context: Context) = context.packageName == "com.faceoslab" &&
        Build.MODEL == "25102RKBEC" && Build.VERSION.RELEASE == "17" &&
        Build.SUPPORTED_ABIS.firstOrNull() == "arm64-v8a" &&
        Os.sysconf(OsConstants._SC_PAGESIZE) == 4096L

    // The model loaders separately verify the ONNX bytes against each asset manifest.
    fun verifyModels(context: Context) {
        check(supported(context)) { "当前设备不在课堂联调范围内" }
        val manifests = mapOf(
            "m3/spec.json" to "5be7001c439eb8f0aab9a10df436796a5d0a49773d956c19edda12c851897200",
            "m4/edgeface_xxs.json" to "efa9d628a5178df6de7f3ce2dcfb3c867ff7820c18ed402541e417d1a900a43f",
            "m4/minifas_v2.json" to "317044e4f465d2d3045ef7890c1e3293b8963f61d132d9503a6076f2ed286465"
        )
        for ((path, expected) in manifests) {
            val manifest = context.assets.open(path).bufferedReader().use { JSONObject(it.readText()) }
            check(manifest.getString("onnx_sha256") == expected) { "课堂模型版本不匹配" }
        }
    }
}
