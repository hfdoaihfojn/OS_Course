package com.faceoslab.ipc

import android.Manifest
import android.content.pm.PackageManager
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.util.Log
import android.widget.*
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.core.ImageProxy
import androidx.camera.view.CameraController
import androidx.camera.view.LifecycleCameraController
import androidx.camera.view.PreviewView
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import kotlin.math.roundToInt
import androidx.core.content.ContextCompat
import com.faceoslab.camera.FrameTransformer
import com.faceoslab.camera.FrameRelease
import java.lang.ref.WeakReference
import java.util.UUID
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicLong
import java.util.concurrent.atomic.AtomicReference

/** Keep even an unconfirmed gateway owned across page changes. Only UNBOUND clears it. */
private object CameraSlotOwner {
    val gateway = AtomicReference<PoolGateway?>()
}

class CameraDiagnosticActivity : ComponentActivity() {
    private val analysis = Executors.newSingleThreadExecutor()
    private val main = Handler(Looper.getMainLooper())
    private val epoch = AtomicLong()
    private val frames = AtomicLong()
    private val session = UUID.randomUUID().toString()
    @Volatile private var pool:PoolGateway? = null
    @Volatile private var monitor:DiagnosticMonitor?=null
    private lateinit var monitorView:TextView
    private var sampler:java.util.concurrent.ScheduledExecutorService?=null
    private var producer:java.util.concurrent.ScheduledExecutorService?=null
    private var uiSink:((Map<String,Any>)->Unit)?=null
    private var controller:LifecycleCameraController? = null
    private var releaseFixedCamera:(()->Unit)?=null
    private lateinit var preview:PreviewView
    private lateinit var status:TextView
    private var rotation:Int? = null // analyzer thread only
    private val permission = registerForActivityResult(ActivityResultContracts.RequestPermission()) {
        status.text = if(it) "权限已开启，可开始无人场景诊断" else "请允许前摄后再试"
    }

    override fun onCreate(savedInstanceState:Bundle?) {
        super.onCreate(savedInstanceState)
        WindowCompat.setDecorFitsSystemWindows(window,false)
        val layout=LinearLayout(this).apply { orientation=LinearLayout.VERTICAL }
        ViewCompat.setOnApplyWindowInsetsListener(layout) { view,insets ->
            val safe=insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            view.setPadding(safe.left,safe.top,safe.right,safe.bottom)
            insets
        }
        val density=resources.displayMetrics.density
        val side=(20*density).roundToInt()
        val controls=LinearLayout(this).apply {
            orientation=LinearLayout.VERTICAL
            setPadding(side,(12*density).roundToInt(),side,(8*density).roundToInt())
        }
        layout.addView(controls)
        status=TextView(this).apply { text="M5c 单槽诊断。请将前摄朝向无人墙面。" }
        preview=PreviewView(this).apply { scaleType=PreviewView.ScaleType.FIT_CENTER }
        controls.addView(status)
        controls.addView(Button(this).apply { text="M6 系统监控 · 合成输入";setOnClickListener { startPattern() } })
        monitorView=TextView(this).apply { textSize=13f;text="系统监控待启动" }
        controls.addView(monitorView)
        controls.addView(Button(this).apply { text="开始相机诊断";setOnClickListener { startDiagnostic() } })
        controls.addView(Button(this).apply { text="停止并释放";setOnClickListener { stopDiagnostic("已停止") } })
        layout.addView(preview,LinearLayout.LayoutParams(-1,0,1f))
        setContentView(layout)
        ViewCompat.requestApplyInsets(layout)
    }

    internal fun startPattern(observe:(Map<String,Any>)->Unit={}) {
        if(pool!=null)return
        val bytes=assets.open("m6/pattern.rgb").use { it.readBytes() }
        startDiagnostic(com.faceoslab.core.inference.ModelPreprocessing.Rgb(320,240,bytes),syntheticOnly=true,observe=observe)
    }
    internal fun diagnosticPreview()=preview
    internal fun monitorText()=monitorView.text.toString()
    internal fun activeGateway() = pool
    internal fun diagnosticText() = status.text.toString()

    internal fun startDiagnostic(
        fixture:com.faceoslab.core.inference.ModelPreprocessing.Rgb? = null,
        proxyObserver:((Map<String,Any>)->Unit)? = null,
        syntheticOnly:Boolean=false,
        directCamera:Boolean=false,
        intraOp:Int?=null,
        queueCapacity:Int=2,
        dropNew:Boolean=false,
        benchmarkMode:String?=null,
        exactPreflight:Boolean=false,
        expectedRotation:Int?=null,
        rotationFrame:((ImageProxy)->Unit)?=null,
        observe:(Map<String,Any>) -> Unit = {}
    ) {
        if(pool!=null)return
        if(!syntheticOnly && ContextCompat.checkSelfPermission(this,Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED) {
            permission.launch(Manifest.permission.CAMERA);return
        }
        val measured=benchmarkMode!=null || syntheticOnly || (fixture==null && proxyObserver==null)
        val weak=WeakReference(this)
        val listener:(Map<String,Any>) -> Unit = { e ->
            if(measured)weak.get()?.monitor?.event(e)
            observe(e)
            val state=e["state"]
            val source=e["session"] as String
            Log.i("FaceOSCameraIPC",e.filterKeys { it!="digest" }.toString())
            if(state=="UNBOUND") {
                val owner=CameraSlotOwner.gateway.get()
                if(owner?.session==source)CameraSlotOwner.gateway.compareAndSet(owner,null)
            }
            if(state in setOf("CAMERA_RESULT","TIMEOUT","FAILED_RUN","FAILED_EXECUTOR","BIND_FAILED",
                "HELLO_FAILED","BINDING_DIED","DISCONNECTED","NULL_BINDING","REGISTER_FAILED","TRANSPORT_UNCONFIRMED",
                "REMOTE_VERSION_MISMATCH","REMOTE_REGISTER_REJECTED_RELEASED","REMOTE_REGISTER_REJECTED_UNCONFIRMED")) {
                weak.get()?.let { page -> page.main.post { page.handle(source,e) } }
            }
        }
        val gateway=if(fixture==null) PoolGateway.camera(applicationContext,listener,queueCapacity,dropNew) else PoolGateway.syntheticCameraReference(applicationContext,listener,queueCapacity,dropNew)
        if(!CameraSlotOwner.gateway.compareAndSet(null,gateway)) {
            gateway.close();status.text="上次诊断资源尚未确认释放";return
        }
        epoch.incrementAndGet()
        pool=gateway
        gateway.directCamera=directCamera
        gateway.measured=measured
        gateway.preflightIntra=intraOp
        if(measured){
            uiSink=observe
            val current=DiagnosticMonitor(gateway.session)
            monitor=current
            val mainProc=ProcReader();val svcProc=ProcReader()
            sampler=Executors.newSingleThreadScheduledExecutor().also { executor->
                executor.scheduleWithFixedDelay({
                    if(current.active && pool===gateway){
                        val a=mainProc.read(android.os.Process.myPid())
                        val b=current.service?.let{svcProc.read(it)}
                        val snap=gateway.snapshot()
                        val value=current.text(snap,mainProc.label(a),b?.let{svcProc.label(it)} ?: "不可用")
                        observe(mapOf("state" to "MONITOR_SAMPLE","session" to gateway.session,"ns" to android.os.SystemClock.elapsedRealtimeNanos(),"main_proc" to a,"service_proc" to (b ?: emptyMap<String,Any>()),"queued" to snap.queued,"logical_free" to snap.logicalFree,"physical_free" to snap.physicalFree,"running" to snap.running,"physical" to snap.physical))
                        if(benchmarkMode!="regular")main.post{if(pool===gateway && monitor===current)monitorView.text=if(current.active)value else "会话已停止 · 指标不可用"}
                    }
                },0,if(benchmarkMode=="regular") 1000L else 500L,java.util.concurrent.TimeUnit.MILLISECONDS)
            }
        }
        gateway.timeoutMs=10000
        try {
            if(benchmarkMode!=null)observe(mapOf("state" to "QUEUE_CONFIG","session" to gateway.session,"ns" to android.os.SystemClock.elapsedRealtimeNanos(),"pid" to android.os.Process.myPid(),"tid" to android.os.Process.myTid(),"capacity" to gateway.queueCapacity,"drop_new" to dropNew))
            gateway.bind()
            if(syntheticOnly){
                val input=checkNotNull(fixture)
                status.text="M6 · 固定合成图 · K=1"
                producer=Executors.newSingleThreadScheduledExecutor().also{executor->
                    executor.scheduleWithFixedDelay({if(pool===gateway && gateway.isReady()){
                        val now=android.os.SystemClock.elapsedRealtimeNanos()
                        gateway.offerCamera(input.bytes,input.width,input.height,RequestLedger.Frame(session,epoch.get(),frames.incrementAndGet(),now))
                    }},0,70,java.util.concurrent.TimeUnit.MILLISECONDS)
                }
                return
            }
            if(expectedRotation!=null){
                require(exactPreflight)
                val future=ProcessCameraProvider.getInstance(this)
                future.addListener({
                    if(pool===gateway)try {
                        val provider=future.get()
                        val front=CameraSelector.DEFAULT_FRONT_CAMERA
                        val info=front.filter(provider.availableCameraInfos).first()
                        val target=(0..3).single { info.getSensorRotationDegrees(it)==expectedRotation }
                        val selector=androidx.camera.core.resolutionselector.ResolutionSelector.Builder()
                            .setResolutionFilter { sizes, _ -> sizes.filter { it.width==640 && it.height==480 } }.build()
                        val useCase=ImageAnalysis.Builder().setTargetRotation(target).setResolutionSelector(selector)
                            .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST).build()
                        val view=Preview.Builder().setTargetRotation(windowManager.defaultDisplay.rotation).build()
                        releaseFixedCamera={
                            try {useCase.clearAnalyzer()} finally {provider.unbind(useCase,view)}
                        }
                        view.setSurfaceProvider(preview.surfaceProvider)
                        useCase.setAnalyzer(analysis){image->consume(gateway,image,fixture,proxyObserver,true,expectedRotation)}
                        observe(mapOf("state" to "CAMERA_TARGET_CONFIGURED","session" to gateway.session,
                            "ns" to android.os.SystemClock.elapsedRealtimeNanos(),"pid" to android.os.Process.myPid(),
                            "tid" to android.os.Process.myTid(),"target" to target,"expected_rotation" to expectedRotation))
                        val bound=provider.bindToLifecycle(this,front,view,useCase)
                        check(bound.cameraInfo.getSensorRotationDegrees(useCase.targetRotation)==expectedRotation)
                    }catch(e:Exception){stopDiagnostic("相机绑定失败 "+e.javaClass.simpleName)}
                },ContextCompat.getMainExecutor(this))
            } else {
            val camera=LifecycleCameraController(this)
            controller=camera
            camera.cameraSelector=CameraSelector.DEFAULT_FRONT_CAMERA
            camera.setEnabledUseCases(CameraController.IMAGE_ANALYSIS)
            if(exactPreflight) {
                camera.imageAnalysisResolutionSelector=androidx.camera.core.resolutionselector.ResolutionSelector.Builder()
                    .setResolutionFilter { sizes, _ -> sizes.filter { it.width==640 && it.height==480 } }.build()
            } else if(benchmarkMode!=null)camera.imageAnalysisTargetSize=CameraController.OutputSize(android.util.Size(640,480))
            camera.imageAnalysisBackpressureStrategy=ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST
            camera.setImageAnalysisAnalyzer(analysis){ image ->
                if(rotationFrame==null) consume(gateway,image,fixture,proxyObserver,exactPreflight,expectedRotation)
                else try { rotationFrame(image) } finally { image.close() }
            }
            preview.controller=camera
            camera.bindToLifecycle(this)
            val initialization=camera.initializationFuture
            initialization.addListener({
                if(pool===gateway)try { initialization.get() }catch(e:Exception){stopDiagnostic("相机启动失败")}
            },ContextCompat.getMainExecutor(this))
            }
            status.text="诊断已启动，等待远端结果"
            main.postDelayed({ if(pool===gateway && !gateway.isReady())stopDiagnostic("服务注册未完成") },10000)
        } catch(e:Exception) { stopDiagnostic("启动失败 "+e.javaClass.simpleName) }
    }

    private fun handle(source:String,e:Map<String,Any>) {
        if(pool?.session!=source)return
        if(e["state"]!="CAMERA_RESULT"){stopDiagnostic("诊断已停止 "+e["state"]);return}
        if(e["camera_session"]!=session || e["epoch"]!=epoch.get())return
        val summary=e["summary"].toString()
        status.text=when(if(summary.startsWith("{"))org.json.JSONObject(summary).optString("status") else summary) {
            "NO_FACE" -> "远端 SCRFD 已执行，无人脸"
            "MULTIPLE_FACES" -> "远端检测到多人，跳过下游"
            "SMALL_FACE","POOR_GEOMETRY" -> "检测几何不足，跳过下游"
            "THREE_MODELS_RAN" -> "远端三模型已执行"
            else -> "远端诊断结果无效"
        }
        uiSink?.invoke(e.filterKeys{it!="summary"}+mapOf("state" to "UI_APPLIED","ns" to android.os.SystemClock.elapsedRealtimeNanos(),"tid" to android.os.Process.myTid()))
    }

    private fun consume(source:PoolGateway,image:ImageProxy,fixture:com.faceoslab.core.inference.ModelPreprocessing.Rgb?,proxyObserver:((Map<String,Any>)->Unit)?,exactPreflight:Boolean,expectedRotation:Int?) {
        val callbackNs=android.os.SystemClock.elapsedRealtimeNanos()
        val id=frames.incrementAndGet()
        var closeStatus="pending"
        var closeNs=0L
        val details=mutableMapOf<String,Any>()
        var rawW=0;var rawH=0;var angle=-1
        val release=FrameRelease {
            try { image.close();closeNs=android.os.SystemClock.elapsedRealtimeNanos();closeStatus="ok" }
            catch(e:Exception){closeStatus="failed";throw e}
        }
        var outcome="SKIPPED"
        try {
            rawW=image.width;rawH=image.height;angle=image.imageInfo.rotationDegrees
            if(exactPreflight){
                val crop=image.cropRect
                details.putAll(mapOf("format" to image.format,"crop" to listOf(crop.left,crop.top,crop.right,crop.bottom),
                    "row_strides" to image.planes.map{it.rowStride},"pixel_strides" to image.planes.map{it.pixelStride},
                    "capacity" to RgbSlot.CAPACITY,"camera_session" to session,"epoch" to epoch.get()))
                if(rawW!=640 || rawH!=480){outcome="SIZE_MISMATCH";return}
                if(expectedRotation!=null){
                    if(angle!=expectedRotation){outcome="ROTATION_MISMATCH";return}
                    if(crop.left!=0 || crop.top!=0 || crop.right!=rawW || crop.bottom!=rawH){
                        outcome="CROP_MISMATCH";return
                    }
                }
            }
            if(pool!==source || !source.isReady())return
            val degrees=image.imageInfo.rotationDegrees
            if(rotation!=degrees){rotation=degrees;epoch.incrementAndGet()}
            val generation=epoch.get()
            val crop=image.cropRect
            val w=crop.width();val h=crop.height()
            if(!RgbSlot.valid(w,h,w*h*3)){outcome="OVERSIZE";return}
            require(image.format==android.graphics.ImageFormat.YUV_420_888)
            val stamp=image.imageInfo.timestamp
            val yuvStart=android.os.SystemClock.elapsedRealtimeNanos()
            val rgb=FrameTransformer.rgb(w,h,image.planes.map {
                FrameTransformer.Plane(it.buffer.duplicate(),it.rowStride,it.pixelStride)
            },degrees,crop.left,crop.top)
            if(exactPreflight)details.putAll(mapOf("epoch" to generation,"rgb_w" to rgb.width,"rgb_h" to rgb.height,"rgb_bytes" to rgb.bytes.size))
            val yuvEnd=android.os.SystemClock.elapsedRealtimeNanos()
            release.attempt()?.let { throw it }
            if(pool===source && epoch.get()==generation) {
                val metadata=RequestLedger.Frame(session,generation,id,stamp,callbackNs,yuvStart,yuvEnd)
                val payload=fixture ?: rgb
                outcome=if(source.offerCamera(payload.bytes,payload.width,payload.height,metadata)!=null)"OFFERED" else "CLOSED"
            }
        } catch(e:Exception){outcome="FAILED_"+e.javaClass.simpleName}
        finally {
            release.attempt()
            proxyObserver?.invoke(details+mapOf("session" to source.session,"frame" to id,"outcome" to outcome,"close" to closeStatus,"callback_ns" to callbackNs,"close_ns" to closeNs,"raw_w" to rawW,"raw_h" to rawH,"rotation" to angle,"ns" to android.os.SystemClock.elapsedRealtimeNanos()))
            Log.i("FaceOSCameraIPC","proxy session=${source.session} frame=$id outcome=$outcome close=$closeStatus")
        }
    }

    internal fun analyzerBarrier() = analysis.submit {}

    internal fun stopDiagnostic(message:String) {
        val old=pool
        pool=null
        producer?.shutdownNow();producer=null
        sampler?.shutdownNow();sampler=null
        monitor=null;uiSink=null
        monitorView.text="会话已停止 · 指标不可用"
        epoch.incrementAndGet()
        try { val release=releaseFixedCamera;releaseFixedCamera=null;release?.invoke();controller?.clearImageAnalysisAnalyzer(); controller?.unbind() }
        finally {controller=null;try { preview.controller=null } finally {old?.close();status.text=message}}
    }
    override fun onStop(){stopDiagnostic("已停止");super.onStop()}
    override fun onDestroy(){analysis.shutdown();main.removeCallbacksAndMessages(null);super.onDestroy()}
}
