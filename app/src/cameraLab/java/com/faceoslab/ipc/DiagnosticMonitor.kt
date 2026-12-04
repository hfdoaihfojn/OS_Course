package com.faceoslab.ipc

import android.os.Process
import android.os.SystemClock
import android.system.Os
import android.system.OsConstants
import java.io.File

/** Snapshot adapter for a single PoolGateway. No local permit accounting. */
internal class DiagnosticMonitor(val session:String) {
    private val started=SystemClock.elapsedRealtimeNanos()
    private val recent=ArrayDeque<Long>()
    private val offered=mutableMapOf<Long,Long>()
    private val totals=mutableMapOf<String,Int>()
    private var worker:Int?=null
    private var running=false
    private var loaded=false
    private var gen:Long?=null
    private var latency:Double?=null
    private var ipc="绑定中"
    @Volatile var service:Int?=null
        private set
    @Volatile var active=true
        private set
    @Synchronized fun event(e:Map<String,Any>) {
        if(!active || e["session"]!=session)return
        val state=e["state"].toString()
        val ns=e["ns"] as Long
        val id=(e["request"] as? Number)?.toLong() ?: 0L
        (e["generation"] as? Number)?.toLong()?.takeIf{it>0}?.let{gen=it}
        when(state) {
            "REMOTE_READY"->{service=(e["remote_pid"] as Number).toInt();ipc="已连接"}
            "REMOTE_REGISTERED"->ipc="槽已注册"
            "REMOTE_RUN_START"->{worker=(e["remote_tid"] as Number).toInt();running=true}
            "REMOTE_STAGES"->loaded=true
            "REMOTE_RESULT","REMOTE_FAILED_RUN"->running=false
            "CAMERA_OFFER"->offered[id]=ns
            "CAMERA_RESULT"->{recent.addLast(ns);latency=offered.remove(id)?.let{(ns-it)/1e6}}
            "CLOSING","UNBOUND","DISCONNECTED","BINDING_DIED","NULL_BINDING","BIND_FAILED","TRANSPORT_UNCONFIRMED"->{active=false;service=null}
        }
        if(state in terminals) {
            totals[state]=(totals[state] ?: 0)+1
            if(state!="RESULT")offered.remove(id)
        }
        expire(ns)
    }
    private fun expire(ns:Long){while(recent.isNotEmpty() && recent.first()<ns-2_000_000_000L)recent.removeFirst()}
    @Synchronized fun text(e:RequestLedger.Event,main:String,remote:String):String {
        if(!active)return "会话已停止 · 指标不可用"
        val now=SystemClock.elapsedRealtimeNanos()
        expire(now)
        val span=minOf(now-started,2_000_000_000L)
        val fps=if(span>=1_000_000_000L) "%.1f".format(recent.size*1e9/span) else "不可用"
        val cancel=listOf("CANCELLED","CANCELLED_CLOSE","CANCELLED_QUEUED").sumOf{totals[it] ?: 0}
        return "系统监控  ·  $ipc  ·  模型${if(loaded)"已执行" else "待观测"}\n"+
            "主 PID ${Process.myPid()}　服务 PID ${service ?: "不可用"}　工作 TID ${worker ?: "不可用"} ${if(running)"执行中" else "无应用任务执行"}\n"+
            "逻辑/物理许可 ${e.logicalFree}/${e.physicalFree}　队列 ${e.queued}/2　逻辑/物理在途 ${e.running}/${e.physical}\n"+
            "完成 ${totals["RESULT"] ?: 0}　丢弃 ${totals["DROPPED_QUEUED"] ?: 0}　取消 $cancel　超时 ${totals["TIMEOUT"] ?: 0}\n"+
            "最近延迟 ${latency?.let{"%.1f ms".format(it)} ?: "不可用"}　结果 FPS $fps\n"+
            "主 $main\n服务 $remote\n账本 / proc · ${session.take(8)} · 槽代 ${gen ?: "不可用"} · ${now/1_000_000} ms"
    }
    private val terminals=setOf("RESULT","DROPPED_QUEUED","CANCELLED","CANCELLED_CLOSE","CANCELLED_QUEUED","TIMEOUT","FAILED_RUN","FAILED_EXECUTOR","FAILED_NO_RESULT")
}

internal class ProcReader {
    private var previous:Map<String,Any>?=null
    fun read(pid:Int):Map<String,Any> {
        val dir=File("/proc/$pid")
        val begin=SystemClock.elapsedRealtimeNanos()
        val row=mutableMapOf<String,Any>("pid" to pid,"begin_ns" to begin)
        runCatching {
            val fields=File(dir,"stat").readText().substringAfterLast(") ").trim().split(" ")
            val ticks=fields[11].toLong()+fields[12].toLong()
            val now=SystemClock.elapsedRealtimeNanos()
            val hz=Os.sysconf(OsConstants._SC_CLK_TCK)
            row.putAll(mapOf("ticks" to ticks,"start_ticks" to fields[19].toLong(),"hz" to hz,"cpu_ns" to now))
            previous?.takeIf{it["pid"]==pid && it["start_ticks"]==row["start_ticks"]}?.let{
                val delta=ticks-(it["ticks"] as Long)
                val dt=now-(it["cpu_ns"] as Long)
                if(dt>0 && delta>=0 && hz>0)row["cpu_pct"]=delta*1e11/(dt.toDouble()*hz)
            }
            previous=row.toMap()
        }.onFailure{row["stat_error"]=it.javaClass.simpleName;previous=null}
        runCatching {File(dir,"smaps_rollup").useLines { lines->lines.first{it.startsWith("Pss:")}.substringAfter(':').trim().substringBefore(' ').toLong() }}.onSuccess{row["pss_kib"]=it}.onFailure{row["pss_error"]=it.javaClass.simpleName}
        File(dir,"fd").list()?.let{row["fd"]=it.size}
        File(dir,"task").list()?.let{row["threads"]=it.size}
        row["end_ns"]=SystemClock.elapsedRealtimeNanos()
        return row
    }
    fun label(r:Map<String,Any>)="CPU ${(r["cpu_pct"] as? Double)?.let{"%.0f%%".format(it)} ?: "不可用"}　PSS ${r["pss_kib"] ?: "不可用"} KiB　FD ${r["fd"] ?: "不可用"}　线程 ${r["threads"] ?: "不可用"}"
}
