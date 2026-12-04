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
    private var controller:LifecycleCameraController? = null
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
        controls.addView(Button(this).apply { text="开始相机诊断";setOnClickListener { startDiagnostic() } })
        controls.addView(Button(this).apply { text="停止并释放";setOnClickListener { stopDiagnostic("已停止") } })
        layout.addView(preview,LinearLayout.LayoutParams(-1,0,1f))
        setContentView(layout)
        ViewCompat.requestApplyInsets(layout)
    }

    internal fun activeGateway() = pool
    internal fun diagnosticText() = status.text.toString()

    internal fun startDiagnostic(
        fixture:com.faceoslab.core.inference.ModelPreprocessing.Rgb? = null,
        proxyObserver:((Map<String,Any>)->Unit)? = null,
        observe:(Map<String,Any>) -> Unit = {}
    ) {
        if(pool!=null)return
        if(ContextCompat.checkSelfPermission(this,Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED) {
            permission.launch(Manifest.permission.CAMERA);return
        }
        val weak=WeakReference(this)
        val listener:(Map<String,Any>) -> Unit = { e ->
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
        val gateway=if(fixture==null) PoolGateway.camera(applicationContext,listener) else PoolGateway.syntheticCameraReference(applicationContext,listener)
        if(!CameraSlotOwner.gateway.compareAndSet(null,gateway)) {
            gateway.close();status.text="上次诊断资源尚未确认释放";return
        }
        epoch.incrementAndGet()
        pool=gateway
        gateway.timeoutMs=10000
        try {
            gateway.bind()
            val camera=LifecycleCameraController(this)
            controller=camera
            camera.cameraSelector=CameraSelector.DEFAULT_FRONT_CAMERA
            camera.setEnabledUseCases(CameraController.IMAGE_ANALYSIS)
            camera.imageAnalysisBackpressureStrategy=ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST
            camera.setImageAnalysisAnalyzer(analysis){ image -> consume(gateway,image,fixture,proxyObserver) }
            preview.controller=camera
            camera.bindToLifecycle(this)
            val initialization=camera.initializationFuture
            initialization.addListener({
                if(pool===gateway)try { initialization.get() }catch(e:Exception){stopDiagnostic("相机启动失败")}
            },ContextCompat.getMainExecutor(this))
            status.text="诊断已启动，等待远端结果"
            main.postDelayed({ if(pool===gateway && !gateway.isReady())stopDiagnostic("服务注册未完成") },10000)
        } catch(e:Exception) { stopDiagnostic("启动失败 "+e.javaClass.simpleName) }
    }

    private fun handle(source:String,e:Map<String,Any>) {
        if(pool?.session!=source)return
        if(e["state"]!="CAMERA_RESULT"){stopDiagnostic("诊断已停止 "+e["state"]);return}
        if(e["camera_session"]!=session || e["epoch"]!=epoch.get())return
        status.text=when(e["summary"]) {
            "NO_FACE" -> "远端 SCRFD 已执行，无人脸"
            "MULTIPLE_FACES" -> "远端检测到多人，跳过下游"
            "SMALL_FACE","POOR_GEOMETRY" -> "检测几何不足，跳过下游"
            "THREE_MODELS_RAN" -> "远端三模型已执行"
            else -> "远端诊断结果无效"
        }
    }

    private fun consume(source:PoolGateway,image:ImageProxy,fixture:com.faceoslab.core.inference.ModelPreprocessing.Rgb?,proxyObserver:((Map<String,Any>)->Unit)?) {
        val id=frames.incrementAndGet()
        var closeStatus="pending"
        val release=FrameRelease {
            try { image.close();closeStatus="ok" }
            catch(e:Exception){closeStatus="failed";throw e}
        }
        var outcome="SKIPPED"
        try {
            if(pool!==source || !source.isReady())return
            val degrees=image.imageInfo.rotationDegrees
            if(rotation!=degrees){rotation=degrees;epoch.incrementAndGet()}
            val generation=epoch.get()
            val crop=image.cropRect
            val w=crop.width();val h=crop.height()
            if(!RgbSlot.valid(w,h,w*h*3)){outcome="OVERSIZE";return}
            require(image.format==android.graphics.ImageFormat.YUV_420_888)
            val stamp=image.imageInfo.timestamp
            val rgb=FrameTransformer.rgb(w,h,image.planes.map {
                FrameTransformer.Plane(it.buffer.duplicate(),it.rowStride,it.pixelStride)
            },degrees,crop.left,crop.top)
            release.attempt()?.let { throw it }
            if(pool===source && epoch.get()==generation) {
                val metadata=RequestLedger.Frame(session,generation,id,stamp)
                val payload=fixture ?: rgb
                outcome=if(source.offerCamera(payload.bytes,payload.width,payload.height,metadata)!=null)"OFFERED" else "CLOSED"
            }
        } catch(e:Exception){outcome="FAILED_"+e.javaClass.simpleName}
        finally {
            release.attempt()
            proxyObserver?.invoke(mapOf("session" to source.session,"frame" to id,"outcome" to outcome,"close" to closeStatus,"ns" to android.os.SystemClock.elapsedRealtimeNanos()))
            Log.i("FaceOSCameraIPC","proxy session=${source.session} frame=$id outcome=$outcome close=$closeStatus")
        }
    }

    internal fun analyzerBarrier() = analysis.submit {}

    internal fun stopDiagnostic(message:String) {
        val old=pool
        pool=null
        epoch.incrementAndGet()
        try { controller?.clearImageAnalysisAnalyzer(); controller?.unbind() }
        finally {controller=null;try { preview.controller=null } finally {old?.close();status.text=message}}
    }
    override fun onStop(){stopDiagnostic("已停止");super.onStop()}
    override fun onDestroy(){analysis.shutdown();main.removeCallbacksAndMessages(null);super.onDestroy()}
}
