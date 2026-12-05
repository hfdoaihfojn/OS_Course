package com.faceoslab.ipc

import android.os.Debug
import android.os.Process
import android.os.SystemClock
import android.view.WindowManager
import androidx.test.runner.lifecycle.ActivityLifecycleMonitorRegistry
import androidx.test.runner.lifecycle.Stage
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.core.inference.ModelPreprocessing.Rgb
import java.io.File
import java.util.concurrent.CopyOnWriteArrayList
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test

class CameraIpcTest {
    private val inst get()=InstrumentationRegistry.getInstrumentation()
    private val ctx get()=inst.targetContext
    private inner class ForegroundPage(val page:CameraDiagnosticActivity):AutoCloseable {
        fun onActivity(action:(CameraDiagnosticActivity)->Unit) = inst.runOnMainSync { action(page) }
        override fun close() = onActivity { if(!it.isFinishing) it.finish() }
    }
    private fun activity():ForegroundPage {
        require(ctx.packageName=="com.faceoslab.diagnostic")
        // Instrumentation restarts its target, so launch from the test shell after that restart.
        val component=ctx.packageName+"/"+CameraDiagnosticActivity::class.java.name
        val fd=inst.uiAutomation.executeShellCommand("am start -W -n $component")
        val result=android.os.ParcelFileDescriptor.AutoCloseInputStream(fd).bufferedReader().use { it.readText() }
        assertTrue(result,result.contains("Status: ok"))
        var resumed:CameraDiagnosticActivity?=null
        waitFor("diagnostic activity resumed") {
            inst.runOnMainSync {
                resumed=ActivityLifecycleMonitorRegistry.getInstance().getActivitiesInStage(Stage.RESUMED)
                    .filterIsInstance<CameraDiagnosticActivity>().singleOrNull()
            }
            resumed!=null
        }
        return ForegroundPage(checkNotNull(resumed)).also { foreground ->
            foreground.onActivity { it.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) }
        }
    }
    private fun fixture():Rgb = Rgb(320,240,inst.context.assets.open("m5c/pattern.rgb").use {
        it.readBytes()
    })
    private fun waitFor(label:String,test:()->Boolean) {
        val deadline=SystemClock.elapsedRealtime()+30000
        while(!test() && SystemClock.elapsedRealtime()<deadline) Thread.sleep(20)
        assertTrue(label,test())
    }
    private fun sample(stage:String) {
        android.util.Log.i("FaceOSCameraMem","stage=$stage pid=${Process.myPid()} pss_kib=${Debug.getPss()} fds=${File("/proc/self/fd").list()?.size} threads=${File("/proc/self/task").list()?.size}")
    }
    @Test fun measuredSyntheticPage() {
        val dir=File(ctx.filesDir,"m6-"+java.util.UUID.randomUUID())
        val journal=TrialJournal(dir)
        val samples=java.util.concurrent.atomic.AtomicInteger()
        val applied=java.util.concurrent.atomic.AtomicInteger()
        val closed=java.util.concurrent.CountDownLatch(1)
        val hook:(Map<String,Any>)->Unit={ row ->
            val state=row["state"]
            journal.add(if(state=="MONITOR_SAMPLE") "sample" else "ledger",row)
            if(state=="MONITOR_SAMPLE" && (row["service_proc"] as Map<*,*>).containsKey("cpu_pct"))samples.incrementAndGet()
            if(state=="UI_APPLIED")applied.incrementAndGet()
            if(state=="UNBOUND")closed.countDown()
        }
        try {
            activity().use { page ->
                page.onActivity { it.startPattern(hook) }
                waitFor("applied outputs and paired CPU samples"){applied.get()>=8 && samples.get()>=3}
                page.onActivity {
                    val text=it.monitorText()
                    assertTrue(text,text.contains("槽已注册") && text.contains("工作 TID"))
                    File(dir,"panel.txt").writeText(text)
                    it.stopDiagnostic("已停止")
                    assertEquals("会话已停止 · 指标不可用",it.monitorText())
                }
                assertTrue(closed.await(10,java.util.concurrent.TimeUnit.SECONDS))
            }
        } finally { journal.close();android.util.Log.i("FaceOSM6","sealed="+dir.name) }
    }
    @Test fun monitorRejectsOldSessionAndDisconnect() {
        val monitor=DiagnosticMonitor("current")
        val ledger=RequestLedger(1,2)
        fun event(state:String,source:String="current")=mapOf<String,Any>(
            "state" to state,"ns" to SystemClock.elapsedRealtimeNanos(),"session" to source,"remote_pid" to 321)
        monitor.event(event("REMOTE_READY","old"))
        assertNull(monitor.service)
        monitor.event(event("REMOTE_READY"))
        assertEquals(321,monitor.service)
        ledger.offer(byteArrayOf(1))
        assertTrue(monitor.text(ledger.snapshot(),"不可用","不可用").contains("队列 1/2"))
        val work=checkNotNull(ledger.take())
        val active=monitor.text(ledger.snapshot(),"不可用","不可用")
        assertTrue(active,active.contains("队列 0/2") && active.contains("逻辑/物理许可 0/0"))
        monitor.event(event("DISCONNECTED"))
        monitor.event(event("REMOTE_READY"))
        assertNull(monitor.service)
        assertEquals("会话已停止 · 指标不可用",monitor.text(ledger.snapshot(),"不可用","不可用"))
        ledger.released(work.id,work.slot,work.generation)
    }

    @Test fun wallConfigurationPreflight() {
        require(InstrumentationRegistry.getArguments().getString("wallReady")=="yes")
        activity().use { page ->
            repeat(2) {
                val journal=TrialJournal(File(ctx.filesDir,"preflight-"+java.util.UUID.randomUUID()))
                val stop=java.util.concurrent.atomic.AtomicReference<String?>()
                val good=java.util.concurrent.atomic.AtomicInteger()
                lateinit var gateway:PoolGateway
                try {
                    page.onActivity { camera ->
                        camera.startDiagnostic(proxyObserver={ row ->
                            journal.add("proxy",row)
                            if(row["close"]!="ok" || row["outcome"] !in setOf("SKIPPED","OFFERED","CLOSED"))
                                stop.compareAndSet(null,row["outcome"].toString())
                        },benchmarkMode="regular",exactPreflight=true,expectedRotation=0){row ->
                            val state=row["state"]
                            journal.add(if(state=="MONITOR_SAMPLE") "sample" else "ledger",row)
                            when(state){
                                "REMOTE_RESULT" -> if(row["digest"]!="NO_FACE")stop.compareAndSet(null,row["digest"].toString())
                                "CAMERA_RESULT" -> if(row["summary"]=="NO_FACE") good.incrementAndGet()
                                    else stop.compareAndSet(null,row["summary"].toString())
                                "TIMEOUT","FAILED_RUN","FAILED_EXECUTOR","DISCONNECTED","BINDING_DIED","TRANSPORT_UNCONFIRMED" ->
                                    stop.compareAndSet(null,state.toString())
                                "UNBOUND" -> if(good.get()<3)stop.compareAndSet(null,state.toString())
                            }
                        }
                        gateway=checkNotNull(camera.activeGateway())
                    }
                    try {waitFor("three NO_FACE results or stop"){good.get()>=3 || stop.get()!=null}}
                    finally {
                        page.onActivity { it.stopDiagnostic("配置预检结束") }
                        waitFor("physical cleanup"){gateway.workersShutdown() && gateway.localDescriptors()==0}
                        page.page.analyzerBarrier().get(5,java.util.concurrent.TimeUnit.SECONDS)
                    }
                    check(stop.get()==null){stop.get().toString()}
                    assertEquals(1,gateway.snapshot().physicalFree)
                } finally {journal.close()}
            }
        }
    }

    /** Read the pinned camera-view 1.4.2 state without adding a rotation listener or setting a target. */
    @Test fun coldRotationTimeline() {
        val args=InstrumentationRegistry.getArguments()
        require(args.getString("wallReady")=="yes")
        val count=checkNotNull(args.getString("bindings")).toInt()
        require(count in 1..2)
        val dir=File(ctx.filesDir,"rotation-"+java.util.UUID.randomUUID())
        check(dir.mkdir())
        val rows=java.util.concurrent.ConcurrentLinkedQueue<Map<String,Any>>()
        val cameraClass=androidx.camera.view.CameraController::class.java
        fun field(type:Class<*>,name:String)=type.getDeclaredField(name).apply{isAccessible=true}
        val controllerField=field(CameraDiagnosticActivity::class.java,"controller")
        val analysisField=field(cameraClass,"mImageAnalysis")
        val providerField=field(cameraClass,"mRotationProvider")
        fun save(){File(dir,"timeline.json").writeText(org.json.JSONArray(rows.map{JSONObject(it)}).toString())}
        try {activity().use { page ->
            repeat(count){ index ->
                val frames=java.util.concurrent.atomic.AtomicInteger()
                val begin=SystemClock.elapsedRealtimeNanos()
                lateinit var gateway:PoolGateway
                lateinit var sample:()->Unit
                page.onActivity { activity ->
                    activity.startDiagnostic(benchmarkMode="regular",exactPreflight=true,rotationFrame={image ->
                        val n=frames.incrementAndGet()
                        rows.add(mapOf("bind" to index,"ns" to SystemClock.elapsedRealtimeNanos(),"kind" to "frame",
                            "frame" to n,"rotation" to image.imageInfo.rotationDegrees,"width" to image.width,"height" to image.height))
                    })
                    gateway=checkNotNull(activity.activeGateway())
                    val ctl=controllerField.get(activity) as androidx.camera.view.CameraController
                    val provider=providerField.get(ctl)
                    val listener=field(provider.javaClass,"mOrientationListener").get(provider)
                    val rotation=field(listener.javaClass,"mRotation")
                    sample={
                        val analysis=analysisField.get(ctl) as androidx.camera.core.ImageAnalysis
                        val info=ctl.cameraInfo
                        val target=analysis.targetRotation
                        rows.add(mapOf("bind" to index,"kind" to "state","ns" to SystemClock.elapsedRealtimeNanos(),
                            "display" to activity.windowManager.defaultDisplay.rotation,
                            "target" to target,"provider" to rotation.getInt(listener),
                            "sensor_at_0" to (info?.getSensorRotationDegrees(0) ?: -1),
                            "expected" to (info?.getSensorRotationDegrees(target) ?: -1),
                            "pid" to Process.myPid(),"session" to gateway.session))
                    }
                    sample()
                }
                try {
                    val deadline=begin+8_000_000_000L
                    while(frames.get()<40 && SystemClock.elapsedRealtimeNanos()<deadline){
                        page.onActivity{sample()};Thread.sleep(10)
                    }
                    assertTrue("insufficient frames",frames.get()>=10)
                } finally {
                    page.onActivity{sample();it.stopDiagnostic("旋转短测结束")}
                    waitFor("release"){gateway.workersShutdown() && gateway.localDescriptors()==0}
                    page.page.analyzerBarrier().get(5,java.util.concurrent.TimeUnit.SECONDS)
                }
            }
        }} finally {save()}
    }

    /** Isolated feasibility probe. Set the real analysis target before binding; observe every frame. */
    @Test fun fixedRotationTimeline() {
        val args=InstrumentationRegistry.getArguments()
        require(args.getString("wallReady")=="yes")
        val count=checkNotNull(args.getString("bindings")).toInt()
        require(count in 1..2)
        val dir=File(ctx.filesDir,"rotation-"+java.util.UUID.randomUUID())
        check(dir.mkdir())
        val rows=java.util.concurrent.ConcurrentLinkedQueue<Map<String,Any>>()
        val executor=java.util.concurrent.Executors.newSingleThreadExecutor()
        try {activity().use { page ->
            val provider=androidx.camera.lifecycle.ProcessCameraProvider.getInstance(ctx).get(8,java.util.concurrent.TimeUnit.SECONDS)
            repeat(count){ index ->
                val frames=java.util.concurrent.atomic.AtomicInteger()
                val closed=java.util.concurrent.atomic.AtomicInteger()
                val bad=java.util.concurrent.atomic.AtomicBoolean()
                lateinit var analysis:androidx.camera.core.ImageAnalysis
                lateinit var view:androidx.camera.core.Preview
                val session=java.util.UUID.randomUUID().toString()
                try {
                    page.onActivity { activity ->
                        val front=androidx.camera.core.CameraSelector.DEFAULT_FRONT_CAMERA
                        val info=front.filter(provider.availableCameraInfos).first()
                        val target=(0..3).single{info.getSensorRotationDegrees(it)==0}
                        val selector=androidx.camera.core.resolutionselector.ResolutionSelector.Builder()
                            .setResolutionFilter{sizes,_->sizes.filter{it.width==640 && it.height==480}}.build()
                        analysis=androidx.camera.core.ImageAnalysis.Builder().setTargetRotation(target)
                            .setResolutionSelector(selector)
                            .setBackpressureStrategy(androidx.camera.core.ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST).build()
                        view=androidx.camera.core.Preview.Builder().setTargetRotation(activity.windowManager.defaultDisplay.rotation).build()
                        view.setSurfaceProvider(activity.diagnosticPreview().surfaceProvider)
                        rows.add(mapOf("kind" to "before_bind","bind" to index,"session" to session,
                            "pid" to Process.myPid(),"ns" to SystemClock.elapsedRealtimeNanos(),"target" to analysis.targetRotation,
                            "sensor_at_0" to info.getSensorRotationDegrees(0),"expected" to info.getSensorRotationDegrees(target)))
                        analysis.setAnalyzer(executor){image ->
                            try {
                                val n=frames.incrementAndGet()
                                val ok=image.width==640 && image.height==480 && image.imageInfo.rotationDegrees==0 &&
                                    image.cropRect==android.graphics.Rect(0,0,640,480) && image.format==android.graphics.ImageFormat.YUV_420_888
                                rows.add(mapOf("kind" to "frame","bind" to index,"session" to session,"n" to n,
                                    "ns" to SystemClock.elapsedRealtimeNanos(),"rotation" to image.imageInfo.rotationDegrees,
                                    "width" to image.width,"height" to image.height,"full_crop_yuv" to ok))
                                if(!ok)bad.set(true)
                            } finally {image.close();closed.incrementAndGet()}
                        }
                        val bound=provider.bindToLifecycle(activity,front,view,analysis)
                        check(bound.cameraInfo.getSensorRotationDegrees(analysis.targetRotation)==0)
                    }
                    waitFor("40 frames or first mismatch"){closed.get()>=40 || bad.get()}
                } finally {
                    page.onActivity{analysis.clearAnalyzer();provider.unbind(analysis,view)}
                    executor.submit{}.get(3,java.util.concurrent.TimeUnit.SECONDS)
                    rows.add(mapOf("kind" to "closed","bind" to index,"session" to session,"frames" to frames.get(),"closed" to closed.get()))
                }
                assertFalse("frame contract mismatch",bad.get())
                assertTrue(closed.get()>=40 && closed.get()==frames.get())
            }
        }} finally {
            executor.shutdown()
            File(dir,"timeline.json").writeText(org.json.JSONArray(rows.map{JSONObject(it)}).toString())
        }
    }

    @Test fun formalCameraWindow() {
        val args=InstrumentationRegistry.getArguments()
        require(args.getString("wallReady")=="yes")
        val mode=checkNotNull(args.getString("mode"))
        val source=checkNotNull(args.getString("source"))
        require(mode in setOf("regular","monitor","trace") && source in setOf("wall","combined"))
        val intra=args.getString("e4_intra")?.toInt()
        val aiPid=java.util.concurrent.atomic.AtomicInteger()
        val direct=args.getString("execution","remote")=="local"
        val expectedRotation=checkNotNull(args.getString("rotation")).toInt()
        require(expectedRotation in setOf(0,90,180,270))
        val image=if(source=="combined")fixture() else null
        val ref=if(image!=null)JSONObject(File(ctx.filesDir,"camera-synthetic-local.json").readText()) else null
        val dir=File(ctx.filesDir,"m6-"+java.util.UUID.randomUUID())
        val journal=TrialJournal(dir)
        val first=java.util.concurrent.atomic.AtomicLong(0)
        val error=java.util.concurrent.atomic.AtomicReference<String?>()
        val over=java.util.concurrent.atomic.AtomicInteger()
        val manager=ctx.getSystemService(android.app.ActivityManager::class.java)
        val power=ctx.getSystemService(android.os.PowerManager::class.java)
        try {activity().use { page ->
            lateinit var gateway:PoolGateway
            page.onActivity { activity ->
                activity.startDiagnostic(image,proxyObserver={ proxy ->
                    journal.add("proxy",proxy)
                    if(proxy["close"]!="ok" || proxy["outcome"] !in setOf("OFFERED","CLOSED","SKIPPED"))
                        error.compareAndSet(null,"proxy "+proxy["frame"]+": "+proxy["outcome"])
                },intraOp=intra,directCamera=direct,queueCapacity=args.getString("queue","2").toInt(),dropNew=args.getString("policy","old")=="new",benchmarkMode=mode,exactPreflight=true,expectedRotation=expectedRotation){row ->
                    val state=row["state"]
                    if(state=="REMOTE_READY")aiPid.set((row["remote_pid"] as Number).toInt())
                    if(state=="MONITOR_SAMPLE"){
                        val mem=android.app.ActivityManager.MemoryInfo().also(manager::getMemoryInfo)
                        val thermal=power.currentThermalStatus
                        journal.add("sample",row+mapOf("available" to mem.availMem,"low" to mem.lowMemory,"thermal" to thermal))
                        val pss=(row[if(direct)"main_proc" else "service_proc"] as? Map<*,*>)?.get("pss_kib") as? Long
                        if(pss!=null && pss>365762)over.incrementAndGet() else over.set(0)
                        if(mem.lowMemory || thermal>=3 || over.get()>=2)error.compareAndSet(null,"resource stop")
                    }else{
                        journal.add("ledger",row)
                        if(state=="UI_APPLIED")first.compareAndSet(0,row["ns"] as Long)
                        if(state=="CAMERA_RESULT" || state=="REMOTE_RESULT" || state=="LOCAL_RESULT"){
                            val value=row[if(state=="REMOTE_RESULT") "digest" else "summary"].toString()
                            val matches=if(ref==null)value=="NO_FACE" else runCatching{
                                val got=JSONObject(value)
                                ref.keys().asSequence().toSet()==got.keys().asSequence().toSet() && ref.keys().asSequence().all{ref.getString(it)==got.getString(it)}
                            }.getOrDefault(false)
                            if(!matches)error.compareAndSet(null,"unexpected model result")
                        }
                        if(state in setOf("TIMEOUT","FAILED_RUN","FAILED_EXECUTOR","DISCONNECTED","BINDING_DIED","TRANSPORT_UNCONFIRMED"))error.compareAndSet(null,state.toString())
                    }
                }
                gateway=checkNotNull(activity.activeGateway())
            }
            try {
                waitFor("first UI or failure"){first.get()!=0L || error.get()!=null}
                while(error.get()==null && SystemClock.elapsedRealtimeNanos()<first.get()+7_000_000_000L){journal.checkHealthy();Thread.sleep(20)}
            }finally{
                page.onActivity{it.stopDiagnostic("诊断计量结束")}
                waitFor("released/closed"){gateway.workersShutdown() && gateway.localDescriptors()==0}
                page.page.analyzerBarrier().get(5,java.util.concurrent.TimeUnit.SECONDS)
            }
            if(intra!=null){
                val pid=aiPid.get()
                val samples=org.json.JSONArray()
                val clock=SystemClock.elapsedRealtime()
                val reader=ProcReader()
                for(offset in listOf(0L,2000L,5000L)){
                    Thread.sleep((clock+offset-SystemClock.elapsedRealtime()).coerceAtLeast(0))
                    samples.put(JSONObject(reader.read(pid)).put("requested_offset_ms",offset)
                        .put("actual_offset_ms",SystemClock.elapsedRealtime()-clock))
                }
                File(ctx.filesDir,"e4-post-"+gateway.session+".json").writeText(samples.toString())
            }
            check(error.get()==null){error.get().toString()}
            assertEquals(1,gateway.snapshot().physicalFree)
        }}finally{journal.close()}
    }

    @Test fun localSynthetic() {
        activity().use {
            val local=RgbProbeEngine(ctx).use { engine -> JSONObject(engine.syntheticCameraSignature(fixture())) }
            assertEquals("THREE_MODELS_RAN",local.getString("status"))
            assertEquals(12,local.length())
            File(ctx.filesDir,"camera-synthetic-local.json").writeText(local.toString())
        }
    }
    @Test fun e4SerialPreflight() {
        val intra=InstrumentationRegistry.getArguments().getString("e4_intra")!!.toInt()
        require(intra in 1..2)
        val input=fixture()
        val events=CopyOnWriteArrayList<Map<String,Any>>()
        val gateway=PoolGateway.syntheticCameraReference(ctx,events::add)
        gateway.measured=true
        gateway.preflightIntra=intra
        gateway.timeoutMs=10000
        try {
            gateway.bind()
            waitFor("registration"){gateway.isReady()}
            repeat(2){ index ->
                val frame=RequestLedger.Frame("e4-fixture",1,index+1L,SystemClock.elapsedRealtimeNanos())
                val id=checkNotNull(gateway.offerCamera(input.bytes,input.width,input.height,frame))
                waitFor("physical release"){events.any{it["state"]=="PHYSICAL_RELEASED" && it["request"]==id}}
                check(events.any{it["state"]=="CAMERA_RESULT" && it["request"]==id})
            }
        } finally {
            gateway.close()
            try {waitFor("close"){events.any{it["state"]=="UNBOUND"}}}
            finally {File(ctx.filesDir,"e4-arm-$intra.json").writeText(org.json.JSONArray(events.map{JSONObject(it)}).toString())}
        }
    }

    @Test fun remoteSyntheticAndInflightStop() {
        val image=fixture()
        val local=JSONObject(File(ctx.filesDir,"camera-synthetic-local.json").readText())
        val events=CopyOnWriteArrayList<Map<String,Any>>()
        activity().use {
            val args=InstrumentationRegistry.getArguments()
            val gateway=PoolGateway.syntheticCameraReference(ctx,events::add,args.getString("queue","2").toInt(),args.getString("policy","old")=="new")
            gateway.timeoutMs=15000
            fun seen(name:String,id:Long)=events.any{it["state"]==name && it["request"]==id}
            try {
                gateway.bind();waitFor("registered"){gateway.isReady()}
                fun submit(frame:Long)=checkNotNull(gateway.offerCamera(image.bytes,320,240,RequestLedger.Frame("synthetic",1,frame,frame)))
                val id=submit(1)
                waitFor("release"){seen("PHYSICAL_RELEASED",id)}
                val result=events.single{it["state"]=="REMOTE_RESULT" && it["request"]==id}
                assertNotEquals(Process.myPid(),result["remote_pid"])
                val remote=JSONObject(result["digest"] as String)
                assertEquals(local.keys().asSequence().toSet(),remote.keys().asSequence().toSet())
                local.keys().forEach { k -> assertEquals(k,local.getString(k),remote.getString(k)) }
                assertTrue(seen("CAMERA_RESULT",id))
                gateway.delayMs=500
                val inflight=submit(2)
                waitFor("in flight"){seen("REMOTE_RUN_START",inflight)}
                gateway.close()
                waitFor("unbound"){events.any{it["state"]=="UNBOUND"}}
                assertTrue(seen("CANCELLED_CLOSE",inflight))
                assertFalse(seen("CAMERA_RESULT",inflight))
                assertTrue(seen("PHYSICAL_RELEASED",inflight))
                assertEquals(1,gateway.snapshot().physicalFree)
                assertEquals(1,gateway.snapshot().logicalFree)
                assertEquals(0,gateway.localDescriptors())
                File(ctx.filesDir,"camera-synthetic-events.json").writeText(org.json.JSONArray(events.map{JSONObject(it)}).toString())
            } finally {gateway.close()}
        }
    }

    @Test fun sustainedSingleWorker() {
        val image = fixture()
        val reference = JSONObject(File(ctx.filesDir,"camera-synthetic-local.json").readText())
        val events = CopyOnWriteArrayList<Map<String,Any>>()
        val trace = File(ctx.filesDir,"sustained-" + java.util.UUID.randomUUID() + ".jsonl")
        val manager = ctx.getSystemService(android.app.ActivityManager::class.java)
        var servicePid: Int? = null
        var aboveLimit = 0
        activity().use {
            val gateway = PoolGateway.syntheticCameraReference(ctx,events::add)
            gateway.timeoutMs = 15000
            try {
                gateway.bind()
                waitFor("registered") { gateway.isReady() }
                for (frame in 1L..24L) {
                    val id = checkNotNull(gateway.offerCamera(image.bytes,320,240,RequestLedger.Frame("sustained",1,frame,frame)))
                    waitFor("release $id") { events.any { it["state"]=="PHYSICAL_RELEASED" && it["request"]==id } }
                    val result = events.single { it["state"]=="REMOTE_RESULT" && it["request"]==id }
                    val pid = (result["remote_pid"] as Number).toInt()
                    assertNotEquals(Process.myPid(),pid)
                    if (servicePid==null) servicePid=pid else assertEquals(servicePid,pid)
                    val got = JSONObject(result["digest"] as String)
                    assertEquals(reference.keys().asSequence().toSet(),got.keys().asSequence().toSet())
                    reference.keys().forEach { assertEquals(it,reference.getString(it),got.getString(it)) }
                    val start = SystemClock.elapsedRealtime()
                    val command = "run-as com.faceoslab.diagnostic cat /proc/$pid/smaps_rollup"
                    val fd = inst.uiAutomation.executeShellCommand(command)
                    val raw = android.os.ParcelFileDescriptor.AutoCloseInputStream(fd).bufferedReader().use { it.readText() }
                    val pss = checkNotNull(Regex("(?m)^Pss:\\s+(\\d+)").find(raw)) { "missing service PSS" }.groupValues[1].toLong()
                    val memory = android.app.ActivityManager.MemoryInfo().also(manager::getMemoryInfo)
                    trace.appendText(JSONObject().put("frame",frame).put("request",id).put("pid",pid)
                        .put("sample_start_ms",start).put("pss_kib",pss).put("main_pss_kib",Debug.getPss())
                        .put("sample_end_ms",SystemClock.elapsedRealtime()).put("low_memory",memory.lowMemory).toString()+"\n")
                    aboveLimit = if (pss>365762L) aboveLimit+1 else 0
                    assertFalse("system low memory",memory.lowMemory)
                    assertTrue("two successive over-budget service samples",aboveLimit<2)
                    assertEquals(1,gateway.snapshot().physicalFree)
                    assertEquals(1,gateway.snapshot().logicalFree)
                }
            } finally {
                gateway.close()
                waitFor("physical shutdown") { gateway.workersShutdown() && gateway.localDescriptors()==0 }
            }
        }
    }

    @Test fun combinedWallAndPattern() {
        require(InstrumentationRegistry.getArguments().getString("wallReady")=="yes")
        val image=fixture()
        val reference=JSONObject(File(ctx.filesDir,"camera-synthetic-local.json").readText())
        require(reference.length()==12 && reference.getString("status")=="THREE_MODELS_RAN")
        val events=java.util.concurrent.ArrayBlockingQueue<Map<String,Any>>(512)
        val overflow=java.util.concurrent.atomic.AtomicBoolean(false)
        val journal=InstrumentationRegistry.getArguments().getString("journalId")?.let {
            TrialJournal(File(ctx.filesDir,"trial-"+java.util.UUID.fromString(it)))
        }
        val manager=ctx.getSystemService(android.app.ActivityManager::class.java)
        try { activity().use { foreground ->
            sample("main_before")
            lateinit var gateway:PoolGateway
            foreground.onActivity { it.startDiagnostic(image,proxyObserver={row->journal?.add("proxy",row)}){e ->
                journal?.add("ledger",e)
                if(e["state"] !in setOf("CAMERA_OFFER","QUEUED","DROPPED_QUEUED") && !events.offer(e))overflow.set(true)
            };gateway=checkNotNull(it.activeGateway()) }
            var high=0
            var completed=0
            val extended=InstrumentationRegistry.getArguments().getString("combinedProfile")=="sustained45"
            var firstSample:Long?=null
            var sampleEnd=0L
            var servicePid=0
            val power=ctx.getSystemService(android.os.PowerManager::class.java)
            val end=SystemClock.elapsedRealtime()+if(extended)60000 else 30000
            try {
                while(if(extended) firstSample==null || sampleEnd-firstSample<45000 else completed<12) {
                    check(SystemClock.elapsedRealtime()<end){"combined deadline"}
                    val e=events.poll(250,java.util.concurrent.TimeUnit.MILLISECONDS) ?: continue
                    journal?.checkHealthy();check(!overflow.get())
                    val state=e["state"]
                    if(state=="REMOTE_READY")servicePid=(e["remote_pid"] as Number).toInt()
                    check(state !in setOf("TIMEOUT","DISCONNECTED","BINDING_DIED","REMOTE_FAILED_RUN","FAILED_EXECUTOR","TRANSPORT_UNCONFIRMED","UNBOUND")){"failed event $state"}
                    if(state!="CAMERA_RESULT")continue
                    val actual=JSONObject(e["summary"] as String)
                    assertEquals(reference.keys().asSequence().toSet(),actual.keys().asSequence().toSet())
                    reference.keys().forEach { assertEquals(it,reference.getString(it),actual.getString(it)) }
                    val pid=servicePid
                    check(pid>0)
                    try {
                    val start=SystemClock.elapsedRealtime()
                    val fd=inst.uiAutomation.executeShellCommand("run-as com.faceoslab.diagnostic cat /proc/$pid/smaps_rollup")
                    val raw=android.os.ParcelFileDescriptor.AutoCloseInputStream(fd).bufferedReader().use { it.readText() }
                    val pss=raw.lineSequence().first { it.startsWith("Pss:") }.substringAfter(":").trim().substringBefore(" ").toLong()
                    if(firstSample==null)firstSample=start
                    val mainPss=Debug.getPss()
                    val memory=android.app.ActivityManager.MemoryInfo().also(manager::getMemoryInfo)
                    completed++
                    sampleEnd=SystemClock.elapsedRealtime()
                    journal?.add("sample",mapOf("count" to completed,"request" to e.getValue("request"),"session" to gateway.session,
                        "begin_ms" to start,"end_ms" to sampleEnd,"main_pss" to mainPss,"svc_pss" to pss,"pid" to pid,
                        "available_bytes" to memory.availMem,"low" to memory.lowMemory,"thermal" to power.currentThermalStatus,"status" to "OK"))
                    android.util.Log.i("FaceOSCameraMem","stage=combined count=$completed request=${e["request"]} pid=$pid svc_pss=$pss main_pss=$mainPss begin_ms=$start end_ms=${SystemClock.elapsedRealtime()} available_bytes=${memory.availMem} low=${memory.lowMemory} thermal=${power.currentThermalStatus}")
                    high=if(pss>365762) high+1 else 0
                    check(!memory.lowMemory && high<2){"combined resource stop"}
                    if(extended)check(power.currentThermalStatus<android.os.PowerManager.THERMAL_STATUS_SEVERE){"severe thermal status"}
                    if(completed==1)sample("main_consuming")
                    } catch(t:Throwable){
                        journal?.add("error",mapOf("request" to e.getValue("request"),"session" to gateway.session,"reason" to t.toString()))
                        throw t
                    }
                }
            } finally {
                foreground.onActivity{it.stopDiagnostic("组合诊断结束")}
                waitFor("physical shutdown"){gateway.workersShutdown() && gateway.localDescriptors()==0}
                foreground.page.analyzerBarrier().get(5,java.util.concurrent.TimeUnit.SECONDS)
                sample("main_closed")
                if(extended){Thread.sleep(3000);sample("main_closed_3s")}
            }
            assertEquals(1,gateway.snapshot().physicalFree)
            assertEquals(1,gateway.snapshot().logicalFree)
        } } finally { journal?.close() }
    }

    @Test fun emptySceneLifecycle() {
        assumeTrue(InstrumentationRegistry.getArguments().getString("wallReady")=="yes")
        activity().use { scenario ->
            sample("main_before")
            lateinit var gateway:PoolGateway
            scenario.onActivity { it.startDiagnostic();gateway=checkNotNull(it.activeGateway()) }
            var text=""
            waitFor("remote empty scene"){scenario.onActivity { text=it.diagnosticText() };text.contains("无人脸")}
            sample("main_consuming")
            Thread.sleep(3000)
            scenario.onActivity { it.finish() }
            waitFor("physical shutdown") {gateway.workersShutdown() && gateway.localDescriptors()==0}
            assertEquals(1,gateway.snapshot().physicalFree)
            assertEquals(1,gateway.snapshot().logicalFree)
            sample("main_closed")
        }
    }
}
