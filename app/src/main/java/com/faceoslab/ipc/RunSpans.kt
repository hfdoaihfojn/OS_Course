package com.faceoslab.ipc

import android.os.SystemClock
import android.os.Trace
import org.json.JSONObject

/** Owned by one diagnostic worker request. All boundaries use BOOTTIME. */
internal class RunSpans(private val key:String) {
    val data=JSONObject()
    fun <T> timed(name:String, work:()->T):T {
        var start = 0L
        var end: Long? = null
        Trace.beginSection("M6/$key/$name")
        try {
            start = SystemClock.elapsedRealtimeNanos()
            try {
                return work()
            } finally {
                end = SystemClock.elapsedRealtimeNanos()
            }
        } finally {
            Trace.endSection()
            end?.let { record(name, start, it) }
        }
    }
    fun record(name:String,start:Long,end:Long) {
        check(!data.has(name))
        data.put(name,org.json.JSONArray().put(start).put(end))
    }
}
