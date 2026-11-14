package com.faceoslab.camera
import android.Manifest
import android.content.pm.PackageManager
import android.os.Bundle
import android.os.SystemClock
import android.graphics.*
import android.view.View
import android.widget.*
import androidx.activity.ComponentActivity
import androidx.camera.core.*
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.camera.view.transform.*
import androidx.core.content.ContextCompat
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong

@androidx.annotation.OptIn(androidx.camera.view.TransformExperimental::class)
class LiveScreen:ComponentActivity(){
 private val analysis=Executors.newSingleThreadExecutor{r->Thread(r,"faceos-camera")}
 private val inference=Executors.newSingleThreadExecutor{r->Thread(r,"faceos-inference")}
 private val busy=AtomicBoolean(false);private val ids=AtomicLong();private val alive=AtomicBoolean(true);private val generation=AtomicLong()
 @Volatile private var active=false
 private var cameraUseCase:ImageAnalysis?=null;private var previewUseCase:Preview?=null;private var orientation:android.view.OrientationEventListener?=null
 @Volatile private var ready=false
 @Volatile private var modelFailure:String?=null
 private var bindEpoch:Long?=null
 private var modelStarts=0;private var cameraBindings=0
 internal fun diagnostics()=Triple(modelStarts,cameraBindings,status.text.toString())
 internal fun sessionForTest()=session
 internal fun busyForTest()=busy.get()
 internal fun seedOverlayForTest(){overlay.faces=listOf(Triple(RectF(0f,0f,1f,1f),FloatArray(10),.9f))}
 internal fun faceCountForTest()=overlay.faces.size
 internal fun rejectInferenceForTest(){inference.shutdown()}
 private val main=android.os.Handler(android.os.Looper.getMainLooper())
 private var business:com.faceoslab.identity.BusinessPipeline?=null
 private var businessText:String?=null
 private var reviewing=false
 private var reviewDialog:android.app.AlertDialog?=null
 private var detector:ScrfdDetector?=null;private var provider:ProcessCameraProvider?=null
 private lateinit var preview:PreviewView;private lateinit var overlay:Overlay;private lateinit var status:TextView
 private val session=java.util.UUID.randomUUID().toString()
 private fun event(id:Long,name:String){M3TestHooks.event?.invoke(session,id,name);android.util.Log.i("FaceOSFrame","session=$session frameId=$id requestId=$id event=$name ns=${SystemClock.elapsedRealtimeNanos()} generation=${generation.get()} pid=${android.os.Process.myPid()} tid=${android.os.Process.myTid()}")}
 override fun onCreate(savedInstanceState:Bundle?){super.onCreate(savedInstanceState)
  val layout=LinearLayout(this).apply{orientation=LinearLayout.VERTICAL};status=TextView(this).apply{text="仅本地实时检测，不保存图像。准备模型…"};layout.addView(status)
  layout.addView(Button(this).apply{text="关闭检测";setOnClickListener{finish()}})
  if(intent.hasExtra("enroll"))layout.addView(Button(this).apply{text="开始/重新采样3帧";setOnClickListener{business?.enrollment?.arm();reviewing=false;status.text="请保持本人单独入镜，采样不代表活体通过"}})
  val frame=FrameLayout(this);preview=PreviewView(this).apply{implementationMode=PreviewView.ImplementationMode.COMPATIBLE;scaleType=PreviewView.ScaleType.FIT_CENTER};overlay=Overlay();frame.addView(preview);frame.addView(overlay);layout.addView(frame,LinearLayout.LayoutParams(-1,0,1f));setContentView(layout)
  androidx.core.view.ViewCompat.setOnApplyWindowInsetsListener(layout){v,insets->val bars=insets.getInsets(androidx.core.view.WindowInsetsCompat.Type.systemBars() or androidx.core.view.WindowInsetsCompat.Type.displayCutout());val margin=(16*resources.displayMetrics.density).toInt();v.setPadding(bars.left+margin,bars.top,bars.right+margin,bars.bottom);insets}
  androidx.core.view.ViewCompat.requestApplyInsets(layout)
  orientation=object:android.view.OrientationEventListener(this){override fun onOrientationChanged(degrees:Int){if(degrees<0)return;val rotation=when(degrees){in 45..134->android.view.Surface.ROTATION_270;in 135..224->android.view.Surface.ROTATION_180;in 225..314->android.view.Surface.ROTATION_90;else->android.view.Surface.ROTATION_0};val currentCamera=cameraUseCase?:return;if(currentCamera.targetRotation!=rotation){generation.incrementAndGet();cameraUseCase?.targetRotation=rotation;previewUseCase?.targetRotation=rotation;clearResults();event(0,"INVALIDATED")}}}
  if(ContextCompat.checkSelfPermission(this,Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED){status.text="未授权相机，请返回实时页申请";return}
  try { modelStarts++;event(0,"MODEL_START");inference.execute {
   try { M3TestHooks.beforeModel?.invoke();detector=ScrfdDetector(this);if(intent.getBooleanExtra("m4",false))business=com.faceoslab.identity.BusinessPipeline(this);ready=true;event(0,"MODEL_READY")
    main.post { if(alive.get() && active) preview.post { bind() } }
   } catch(e:Exception) { modelFailure="模型加载失败，请关闭后重试";event(0,"MODEL_FAILED_${e.javaClass.simpleName}");main.post { if(alive.get()){clearResults()} } }
  }} catch(e:java.util.concurrent.RejectedExecutionException) { modelFailure="模型任务不可用，请关闭后重试";event(0,"MODEL_REJECTED");clearResults() }
 }
 private fun clearResults(){businessUiSequence++;business?.enrollment?.clear();reviewDialog?.dismiss();reviewDialog=null;reviewing=false;businessText=null;overlay.faces=emptyList();overlay.invalidate();status.text=modelFailure ?: "等待新的检测结果"}
 private fun valid(epoch:Long)=alive.get() && active && epoch==generation.get()
 private fun bind(){if(!alive.get() || !active || !ready || bindEpoch!=null || cameraUseCase!=null)return
  event(0,"BIND_ELIGIBLE");if(M3TestHooks.suppressCamera)return
  if(ContextCompat.checkSelfPermission(this,Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED){clearResults();status.text="未授权相机，请返回实时页申请";return}
  val epoch=generation.get();bindEpoch=epoch
  try {
  M3TestHooks.beforeProvider?.invoke()
  val future=ProcessCameraProvider.getInstance(this)
  M3TestHooks.beforeListener?.invoke()
  future.addListener({if(!valid(epoch) || bindEpoch!=epoch)return@addListener
   bindEpoch=null
   try{val p=future.get();provider=p;val rotation=preview.display?.rotation?:android.view.Surface.ROTATION_0
    val view=Preview.Builder().setTargetRotation(rotation).build();view.setSurfaceProvider(preview.surfaceProvider)
    val camera=ImageAnalysis.Builder().setTargetRotation(rotation).setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST).build()
    cameraUseCase=camera;previewUseCase=view
    camera.setAnalyzer(analysis){image->consume(image)}
    val group=UseCaseGroup.Builder().addUseCase(view).addUseCase(camera).setViewPort(checkNotNull(preview.viewPort)).build()
    p.bindToLifecycle(this,CameraSelector.DEFAULT_FRONT_CAMERA,group);cameraBindings++;status.text="前摄已开启；等待真实检测";event(0,"CAMERA_BOUND")
   }catch(e:Exception){unbindOwned();clearResults();status.text="相机启动失败：${e.javaClass.simpleName}";event(0,"CAMERA_FAILED_${e.javaClass.simpleName}")}
  },ContextCompat.getMainExecutor(this))
  }catch(e:Exception){if(bindEpoch==epoch){unbindOwned();clearResults();status.text="相机启动失败：${e.javaClass.simpleName}";event(0,"CAMERA_FAILED_${e.javaClass.simpleName}")}}
 }
 internal fun consume(image:ImageProxy){val id=ids.incrementAndGet();val epoch=generation.get();event(id,"CALLBACK")
  val release=FrameRelease{image.close()}
  if(!active||!alive.get()||!busy.compareAndSet(false,true)){val error=release.attempt();event(id,if(error==null)"DROPPED_BUSY_OR_INACTIVE" else "FAILED_CLOSE_${error.javaClass.simpleName}");return}
  try{val start=SystemClock.elapsedRealtimeNanos();val rotation=image.imageInfo.rotationDegrees
   // Shared viewport crop, rotated upright; source transform uses identical cropped coordinates.
   val source=ImageProxyTransformFactory().apply{isUsingRotationDegrees=true;isUsingCropRect=true}.getOutputTransform(image)
   val crop=image.cropRect
   val rgb=FrameTransformer.rgb(crop.width(),crop.height(),image.planes.map{FrameTransformer.Plane(it.buffer.duplicate(),it.rowStride,it.pixelStride)},rotation,crop.left,crop.top)
   event(id,"CONVERTED");release.attempt()?.let{throw it};event(id,"SUBMITTED")
   inference.execute{try{if(!alive.get()||!active||epoch!=generation.get()){event(id,"CANCELLED_BEFORE_RUN");busy.set(false);return@execute};event(id,"RUN_START");M3TestHooks.beforeRun?.invoke();val faces=checkNotNull(detector).detect(rgb){stage->event(id,stage)};val decision=business?.process(rgb,faces,epoch,SystemClock.elapsedRealtime()){stage->event(id,"M4_$stage")};event(id,"RUN_END")
    postOutcome(id,epoch) {
     val target=preview.outputTransform
     if(target==null){clearResults();status.text="等待预览坐标变换";event(id,"DROPPED_NO_TRANSFORM")}
     else {
      val transform=CoordinateTransform(source,target)
      val mapped=faces.map{f->val rect=RectF(f.box[0],f.box[1],f.box[2],f.box[3]);transform.mapRect(rect);val points=f.points.copyOf();transform.mapPoints(points);require(floatArrayOf(rect.left,rect.top,rect.right,rect.bottom).all{it.isFinite()} && points.all{it.isFinite()});Triple(rect,points,f.score)}
      updateBusiness(decision,epoch,business)
      showResult(id,mapped,(SystemClock.elapsedRealtimeNanos()-start)/1000000)
     }
    }
   }catch(e:Exception){postOutcome(id,epoch){failFrame(id,"RUN",e)}}}
  }catch(e:Exception){release.attempt()?.let{if(it!==e)e.addSuppressed(it)};postOutcome(id,epoch){failFrame(id,"CONVERT_OR_SUBMIT",e)}}
 }
 private var businessUiSequence=0L
 internal fun updateBusiness(decision:com.faceoslab.identity.BusinessPipeline.Result?,epoch:Long,pipeline:com.faceoslab.identity.BusinessPipeline?){
  val sequence=++businessUiSequence
  if(!valid(epoch)){businessText=null;return}
      val currentDecision=decision?.takeIf{pipeline?.isCurrent(it)==true}
      businessText=currentDecision?.text
      if(intent.hasExtra("enroll") && currentDecision!=null){businessText=currentDecision.text+"；采样 ${currentDecision.sampleCount}/3";if(currentDecision.sampleCount==3 && !reviewing)reviewEnrollment(currentDecision.enrollmentToken,epoch)}
  if(currentDecision!=null && currentDecision.validUntilMs!=Long.MAX_VALUE){
   val wait=(currentDecision.validUntilMs-android.os.SystemClock.elapsedRealtime()).coerceAtLeast(1)
   main.postDelayed({if(valid(epoch) && sequence==businessUiSequence && pipeline?.isCurrent(currentDecision)!=true){clearResults();status.text="业务证据已过期，等待新结果"}},wait)
  }

 }
 internal fun businessStateForTest()=businessText to reviewing
 private fun reviewEnrollment(token:Long,epoch:Long){
  reviewing=true
  try{inference.execute{try{val pipeline=checkNotNull(business);val review=pipeline.review(token)
   main.post{if(!valid(epoch) || !pipeline.isCurrent(review)){reviewing=false;return@post}
    val near=review.nearestName?.let{"最相似已存模板：$it，相似度${"%.3f".format(review.score)}。未标定，不自动认定重复。"}?:"模板库为空。"
    fun save(replace:Boolean){try{inference.execute{try{check(valid(epoch));pipeline.save(review,intent.getStringExtra("enroll")?:"",replace);main.post{if(valid(epoch)){status.text="模板已加密保存；身份阈值仍未标定";finish()}}}catch(e:Exception){main.post{if(valid(epoch)){status.text="保存失败或采样失效，请重新采样";reviewing=false}}}}}catch(_:java.util.concurrent.RejectedExecutionException){pipeline.enrollment.clear();reviewing=false}}
    val dialog=android.app.AlertDialog.Builder(this).setTitle("确认保存3个研究模板").setMessage(near+"\n仅保存特征，不保存图像。确认采样全程为你本人。").setNegativeButton("取消"){_,_->pipeline.enrollment.clear();reviewing=false}.setPositiveButton("新建保存"){_,_->save(false)}
    if(review.nearestId!=null)dialog.setNeutralButton("替换该身份"){_,_->save(true)}
    reviewDialog=dialog.create().also{it.setOnCancelListener{pipeline.enrollment.clear();reviewing=false};it.show()}
   }
  }catch(e:Exception){main.post{if(valid(epoch)){status.text="采样已失效，请重新采样";reviewing=false}}}}}catch(_:java.util.concurrent.RejectedExecutionException){reviewing=false}
 }
 private fun showResult(id:Long,faces:List<Triple<RectF,FloatArray,Float>>,elapsedMs:Long){overlay.faces=faces;overlay.invalidate();status.text="检测 ${faces.size} 人；回调至应用 $elapsedMs ms；帧 $id"+(businessText?.let{"\n$it"}?:"");event(id,"APPLIED")}
 internal fun epochForTest()=generation.get()
 internal fun applyForTest(id:Long,epoch:Long){postOutcome(id,epoch){showResult(id,listOf(Triple(RectF(0f,0f,1f,1f),FloatArray(10),.9f)),1)}}
 internal fun bindingPendingForTest()=bindEpoch!=null
 internal fun retryBindingForTest(){bind()}
 private fun failFrame(id:Long,stage:String,e:Exception){
  try {clearResults();status.text=getString(com.faceoslab.R.string.detection_failed_stage,stage)}
  catch(_:Exception){event(0,"ERROR_PRESENTATION_FAILED")}
  finally {event(id,"FAILED_${stage}_${e.javaClass.simpleName}")}
 }
 private fun postOutcome(id:Long,epoch:Long,apply:()->Unit){
  val accepted=main.post {
   try {if(!valid(epoch))event(id,"CANCELLED_BEFORE_APPLY") else try{M3TestHooks.beforeApply?.invoke();apply()}catch(e:Exception){failFrame(id,"APPLY",e)}}
   finally {busy.set(false)}
  }
  if(!accepted){event(id,"CANCELLED_UI_REJECTED");busy.set(false)}
 }
 private fun unbindOwned(){
  cameraUseCase?.clearAnalyzer()
  val owned=listOfNotNull(cameraUseCase,previewUseCase).toTypedArray()
  if(owned.isNotEmpty())provider?.unbind(*owned)
  cameraUseCase=null;previewUseCase=null;bindEpoch=null
 }

 override fun onStart(){super.onStart();active=true;clearResults();if(ContextCompat.checkSelfPermission(this,Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED)status.text="未授权相机，请返回实时页申请";orientation?.enable();event(0,"START");if(ready)preview.post{bind()}}
 override fun onStop(){generation.incrementAndGet();orientation?.disable();active=false;unbindOwned();clearResults();event(0,"STOP");super.onStop()}
 override fun onDestroy(){alive.set(false);active=false;generation.incrementAndGet();unbindOwned();analysis.shutdown()
  try {inference.execute{closeModel()}} catch(e:java.util.concurrent.RejectedExecutionException){
   event(0,"CLOSE_QUEUE_REJECTED")
   Thread({inference.awaitTermination(Long.MAX_VALUE,java.util.concurrent.TimeUnit.NANOSECONDS);closeModel()},"faceos-close").start()
  } finally {inference.shutdown()};event(0,"DESTROY");super.onDestroy()}
 private fun closeModel(){try{try{business?.close()}finally{business=null;detector?.close()}}catch(e:Exception){event(0,"CLOSE_FAILED_${e.javaClass.simpleName}")}finally{detector=null;ready=false;event(0,"MODEL_CLOSED")}}
 inner class Overlay:View(this@LiveScreen){var faces:List<Triple<RectF,FloatArray,Float>> = emptyList();private val pen=Paint().apply{color=Color.GREEN;strokeWidth=3f;textSize=32f}
  override fun onDraw(canvas:Canvas){super.onDraw(canvas);for((box,points,score) in faces){pen.style=Paint.Style.STROKE;canvas.drawRect(box,pen);pen.style=Paint.Style.FILL;for(i in 0..4)canvas.drawCircle(points[2*i],points[2*i+1],4f,pen);canvas.drawText("%.2f".format(score),box.left,box.top.coerceAtLeast(32f),pen)}}
 }
}
