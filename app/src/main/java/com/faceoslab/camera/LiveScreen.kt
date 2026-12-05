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
import com.faceoslab.R
import com.faceoslab.ui.ClassroomStyle
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong

@androidx.annotation.OptIn(androidx.camera.view.TransformExperimental::class)
class LiveScreen:ComponentActivity(){
 private val analysis=Executors.newSingleThreadExecutor{r->Thread(r,"faceos-camera")}
 private val inference=Executors.newSingleThreadExecutor{r->Thread(r,"faceos-inference")}
 private val resetBeforeInference=AtomicBoolean(false)
 private val gate=CameraFrameGate();private val ids=AtomicLong();private val alive=AtomicBoolean(true);private val generation=AtomicLong()
 @Volatile private var active=false
 private var cameraUseCase:ImageAnalysis?=null;private var previewUseCase:Preview?=null;private var orientation:android.view.OrientationEventListener?=null
 @Volatile private var ready=false
 @Volatile private var modelFailure:String?=null
 private lateinit var retryStartup:Button
 private var bindEpoch:Long?=null
 private var modelStarts=0;private var cameraBindings=0
 internal fun diagnostics()=Triple(modelStarts,cameraBindings,status.text.toString())
 internal fun sessionForTest()=session
 internal fun busyForTest()=gate.available == 0
 internal fun beginScoreTest():Long {captureStart=SystemClock.elapsedRealtime();return scoreCapture.start()}
 internal fun endScoreTest()=scoreCapture.stop()
 internal fun invalidateEpochForTest(){generation.incrementAndGet();clearResults()}
 internal fun seedOverlayForTest(){overlay.faces=listOf(Triple(RectF(0f,0f,1f,1f),FloatArray(10),.9f))}
 internal fun faceCountForTest()=overlay.faces.size
 internal fun rejectInferenceForTest(){inference.shutdown()}
 private val main=android.os.Handler(android.os.Looper.getMainLooper())
 private var business:com.faceoslab.identity.BusinessPipeline?=null
 private var businessText:String?=null
 private val classroom by lazy { intent.getBooleanExtra(com.faceoslab.identity.ClassroomDemo.EXTRA,false) }
 @Volatile private var monitor:ClassroomMonitor?=null
 private var renderListener:android.view.Window.OnFrameMetricsAvailableListener?=null
 private fun observeWindowFrames(current:ClassroomMonitor){
  window.decorView.post {
   if(monitor!==current || !window.decorView.isHardwareAccelerated)return@post
   val listener=android.view.Window.OnFrameMetricsAvailableListener { _,metrics,dropped ->
    if(monitor===current){
     val budget=if(android.os.Build.VERSION.SDK_INT>=31) metrics.getMetric(android.view.FrameMetrics.DEADLINE) else -1L
     current.windowFrames.record(metrics.getMetric(android.view.FrameMetrics.FIRST_DRAW_FRAME),
      metrics.getMetric(android.view.FrameMetrics.TOTAL_DURATION),budget,dropped)
    }
   }
   window.addOnFrameMetricsAvailableListener(listener,main)
   renderListener=listener
  }
 }
 private var monitorButton:Button?=null
 private var classroomView:ClassroomLiveView?=null
 private val refreshMonitor=object:Runnable {
  override fun run(){
   val current=monitor?:return
   classroomView?.showMonitor(current.readings(gate.available))
   main.postDelayed(this,500)
  }
 }
 private fun closeMonitor(){
  monitor=null
  renderListener?.let { window.removeOnFrameMetricsAvailableListener(it) }
  renderListener=null
  main.removeCallbacks(refreshMonitor)
  classroomView?.hideMonitor()
  monitorButton?.text="系统状态"
 }
 private var waitingForSave:Long?=null
 private val scoreCapture=com.faceoslab.identity.ScoreCapture()
 private var captureAttempt:String?=null
 private val captureDeadline=com.faceoslab.identity.CaptureDeadline()
 private var captureTimeout:Runnable?=null
 private fun armCaptureTimeout(attempt:String){
  captureDeadline.arm(attempt,captureStart)
  val task=object:Runnable { override fun run(){
   val remaining=captureDeadline.remaining(attempt,SystemClock.elapsedRealtime())?:return
   if(remaining==0L)stopScoreCapture("WINDOW_COMPLETE") else main.postDelayed(this,remaining)
  }}
  captureTimeout=task
  main.postDelayed(task,15_000L)
 }
 private var capturePurpose=com.faceoslab.identity.ScoreCapture.Purpose.SELF
 @Volatile private var captureStart=0L
 private val scoreWriter=Executors.newSingleThreadExecutor()
 private lateinit var captureStatus:TextView
 private fun stopScoreCapture(reason:String){
  val attempt=captureAttempt?:return;captureAttempt=null
  captureDeadline.cancel();captureTimeout?.let{main.removeCallbacks(it)};captureTimeout=null
  val rows=scoreCapture.stop();val captureEndMs=(SystemClock.elapsedRealtime()-captureStart).coerceAtLeast(0);val purpose=capturePurpose;val candidateMap=business?.privateCandidateMap().orEmpty()
  captureStatus.text="采集已停止，正在保存分数…"
  scoreWriter.execute{try{com.faceoslab.identity.ScoreCaptureStore.save(applicationContext,attempt,rows,reason,purpose,cameraSession=session,candidateMap=candidateMap,captureEndMs=captureEndMs);main.post{if(alive.get())captureStatus.text="已保存${rows.size}条分数；未保存图像；待USB导出"}}catch(e:Exception){main.post{if(alive.get())captureStatus.text="分数保存失败：${e.javaClass.simpleName}"}}}
 }

 private var reviewing=false
 private var reviewDialog:android.app.AlertDialog?=null
 private var detector:ScrfdDetector?=null;private var provider:ProcessCameraProvider?=null
 private lateinit var preview:PreviewView;private lateinit var overlay:Overlay;private lateinit var status:TextView
 private val session=java.util.UUID.randomUUID().toString()
 private fun event(id:Long,name:String){M3TestHooks.event?.invoke(session,id,name);android.util.Log.i("FaceOSFrame","session=$session frameId=$id requestId=$id event=$name ns=${SystemClock.elapsedRealtimeNanos()} generation=${generation.get()} pid=${android.os.Process.myPid()} tid=${android.os.Process.myTid()}")}
 override fun onCreate(savedInstanceState:Bundle?){super.onCreate(savedInstanceState)
  val room=if(classroom)ClassroomLiveView(this,intent.hasExtra("enroll")) else null
  classroomView=room
  val pane=room ?: CameraPageLayout(this)
  val layout=room?.controls ?: pane.content
  status=room?.headline ?: ClassroomStyle.label(TextView(this),17f,true).also {
   it.background=ClassroomStyle.card(this)
   val inset=resources.getDimensionPixelSize(R.dimen.lab_card_padding)
   it.setPadding(inset,inset,inset,inset)
   layout.addView(it)
  }
  status.text="仅本地实时检测，不保存图像。准备模型…"
  val actions=LinearLayout(this)
  layout.addView(actions)
  val close=Button(this).apply{text="关闭检测";setOnClickListener{finish()}}
  if(room==null)actions.addView(ClassroomStyle.button(close))
  retryStartup=Button(this).apply {
   id=R.id.retry_startup
   visibility=View.GONE
   setOnClickListener {
    if(!active || !alive.get() || visibility!=View.VISIBLE)return@setOnClickListener
    visibility=View.GONE
    if(ContextCompat.checkSelfPermission(this@LiveScreen,Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED){
     status.text="未授权相机，请返回实时页申请"
    }else if(ready)bind() else startModels()
   }
  }
  if(room==null)actions.addView(ClassroomStyle.button(retryStartup))
  if(room!=null){
   monitorButton=Button(this).apply {
    text="系统状态"
    setOnClickListener {
     if(monitor==null){
      val current=ClassroomMonitor()
      monitor=current
      observeWindowFrames(current)
      text="收起系统状态"
      refreshMonitor.run()
     }else closeMonitor()
    }
   }
   actions.addView(ClassroomStyle.button(checkNotNull(monitorButton),primary=true),LinearLayout.LayoutParams(0,-2,1f))
   actions.addView(ClassroomStyle.button(close),LinearLayout.LayoutParams(0,-2,1f).apply{marginStart=ClassroomStyle.dp(this@LiveScreen,8)})
   layout.addView(ClassroomStyle.button(retryStartup),LinearLayout.LayoutParams(-1,-2).apply{topMargin=ClassroomStyle.dp(this@LiveScreen,8)})
   if(intent.getBooleanExtra(com.faceoslab.identity.ClassroomDemo.SHOW_MONITOR,false))monitorButton?.performClick()
  }
  if(intent.hasExtra("enroll")){
   val sample=Button(this).apply{text="开始/重新采样3帧";setOnClickListener{if(!ready){status.text="正在准备模型，请稍候再开始";return@setOnClickListener};business?.enrollment?.arm();waitingForSave=null;reviewing=false;status.text=if(classroom)"请保持本人单独入镜，正在核验活体" else "请保持本人单独入镜，采样不代表活体通过"}}
   if(room!=null)layout.addView(ClassroomStyle.button(sample,primary=true),0,LinearLayout.LayoutParams(-1,-2).apply{bottomMargin=ClassroomStyle.dp(this@LiveScreen,8)}) else layout.addView(ClassroomStyle.button(sample,primary=true))
  }
  if(!classroom && intent.getBooleanExtra("m4",false) && !intent.hasExtra("enroll")){
   captureStatus=ClassroomStyle.label(TextView(this),15f).apply{text="分数采集未开启"};layout.addView(captureStatus)
   layout.addView(ClassroomStyle.button(Button(this),primary=true).apply{text="实验分数采集 / 停止";setOnClickListener{
    if(captureAttempt!=null)stopScoreCapture("USER_STOP") else {
     val choices=com.faceoslab.identity.ScoreCapture.Purpose.entries
     android.app.AlertDialog.Builder(this@LiveScreen).setTitle("选择本次已授权用途")
      .setItems(choices.map{it.title}.toTypedArray()){_,index->val selected=choices[index]
       android.app.AlertDialog.Builder(this@LiveScreen).setTitle(selected.title)
        .setMessage("请核对当前对象与所选用途一致。只保存匿名分数和实验元数据，不保存图像或额外特征，不注册参与者模板。屏幕模式仅使用已准备的本人照片。15秒自动停止，最多300条，退出即提前停止并保留记录；标签来自你的选择，不是模型判断。")
        .setNegativeButton("取消",null).setPositiveButton("确认并开始"){_,_->if(active && ready && captureAttempt==null){val epoch=generation.get();captureStatus.text="正在清空旧PAD历史…";try{inference.execute{business?.reset();main.post{if(valid(epoch) && captureAttempt==null){capturePurpose=selected;captureAttempt=java.util.UUID.randomUUID().toString();captureStart=SystemClock.elapsedRealtime();scoreCapture.start();armCaptureTimeout(checkNotNull(captureAttempt));captureStatus.text="正在采集：${selected.title}（15秒自动停止，最多300条）"}}}}catch(_:java.util.concurrent.RejectedExecutionException){captureStatus.text="采集任务不可用，请重新打开"}}else captureStatus.text="模型未就绪或已有采集"}.show()
      }.setNegativeButton("取消",null).show()
    }
   }})
  }
  if(!classroom && intent.getBooleanExtra("m4",false) && !intent.hasExtra("enroll"))layout.addView(ClassroomStyle.button(Button(this),danger=true).apply{text="删除手机上的实验分数";setOnClickListener{
   android.app.AlertDialog.Builder(this@LiveScreen).setTitle("删除实验分数？").setMessage("停止采集并删除手机私有目录中的分数文件。不删除身份模板；已导出D盘的副本需另行删除。")
    .setNegativeButton("取消",null).setPositiveButton("删除"){_,_->stopScoreCapture("DELETE");scoreWriter.execute{
     try{for(name in listOf("m4-private-scores","m4-private-maps")){val root=java.io.File(filesDir,name);root.listFiles()?.forEach{file->check(file.isFile && file.delete())}};main.post{if(alive.get())captureStatus.text="手机实验分数已删除"}}catch(_:Exception){main.post{if(alive.get())captureStatus.text="删除未完整完成，请重试"}}
    }}.show()
  }})
  val frame=pane.camera;preview=PreviewView(this).apply{implementationMode=PreviewView.ImplementationMode.COMPATIBLE;scaleType=PreviewView.ScaleType.FIT_CENTER};overlay=Overlay();frame.addView(preview);frame.addView(overlay)
  val previewState=pane.previewBadge()
  preview.previewStreamState.observe(this){stream->
   previewState.text=if(stream==PreviewView.StreamState.STREAMING)"前摄 · 实时预览" else "前摄 · 等待画面"
  }
  if(room==null){
   for(index in 1 until layout.childCount){
    val child=layout.getChildAt(index)
    child.layoutParams=LinearLayout.LayoutParams(-1,-2).apply{topMargin=ClassroomStyle.dp(this@LiveScreen,8)}
   }
  }
  setContentView(pane)
  androidx.core.view.ViewCompat.setOnApplyWindowInsetsListener(pane){v,insets->
   val bars=insets.getInsets(androidx.core.view.WindowInsetsCompat.Type.systemBars() or androidx.core.view.WindowInsetsCompat.Type.displayCutout())
   val margin=resources.getDimensionPixelSize(R.dimen.lab_page_margin)
   v.setPadding(bars.left+margin,bars.top+margin,bars.right+margin,bars.bottom+margin)
   insets
  }
  androidx.core.view.ViewCompat.requestApplyInsets(pane)
  orientation=object:android.view.OrientationEventListener(this){override fun onOrientationChanged(degrees:Int){if(degrees<0)return;val rotation=when(degrees){in 45..134->android.view.Surface.ROTATION_270;in 135..224->android.view.Surface.ROTATION_180;in 225..314->android.view.Surface.ROTATION_90;else->android.view.Surface.ROTATION_0};val currentCamera=cameraUseCase?:return;if(currentCamera.targetRotation!=rotation){closeMonitor();generation.incrementAndGet();cameraUseCase?.targetRotation=rotation;previewUseCase?.targetRotation=rotation;clearResults();event(0,"INVALIDATED")}}}
  if(ContextCompat.checkSelfPermission(this,Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED){status.text="未授权相机，请返回实时页申请";return}
  startModels()
 }
 private fun startModels(){
  modelFailure=null
  status.setText(R.string.preparing_models)
  modelStarts++
  event(0,"MODEL_START")
  try { inference.execute {
   try {
    M3TestHooks.beforeModel?.invoke()
    detector=ScrfdDetector(this)
    if(intent.getBooleanExtra("m4",false))business=if(classroom)com.faceoslab.identity.BusinessPipeline.classroom(this) else com.faceoslab.identity.BusinessPipeline(this)
    ready=true
    event(0,"MODEL_READY")
    main.post { if(alive.get() && active) preview.post { bind() } }
   } catch(e:Exception) {
    // A later model may fail after SCRFD opened. Release that session before offering a retry.
    val released=try { detector?.close();detector=null;true } catch(closeError:Exception){
     event(0,"CLOSE_FAILED_${closeError.javaClass.simpleName}");false
    }
    main.post {
     if(alive.get()){
      modelFailure=getString(if(released)R.string.model_load_failed else R.string.model_close_required)
      clearResults()
      if(released){retryStartup.setText(R.string.retry_models);retryStartup.visibility=View.VISIBLE}
     }
     event(0,"MODEL_FAILED_${e.javaClass.simpleName}")
    }
   }
  }} catch(e:java.util.concurrent.RejectedExecutionException) { modelFailure=getString(R.string.model_close_required);event(0,"MODEL_REJECTED");clearResults() }
 }
 private fun clearResults(){monitor?.invalidateFrame();classroomView?.clearFrame();businessUiSequence++;business?.enrollment?.clear();reviewDialog?.dismiss();reviewDialog=null;reviewing=false;waitingForSave=null;businessText=null;overlay.faces=emptyList();overlay.invalidate();status.text=modelFailure ?: "等待新的检测结果"}
 private fun valid(epoch:Long)=alive.get() && active && epoch==generation.get()
 private fun bind(){if(!alive.get() || !active || !ready || bindEpoch!=null || cameraUseCase!=null)return
  retryStartup.visibility=View.GONE
  event(0,"BIND_ELIGIBLE");if(M3TestHooks.suppressCamera)return
  if(ContextCompat.checkSelfPermission(this,Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED){clearResults();status.text="未授权相机，请返回实时页申请";return}
  val epoch=generation.get();bindEpoch=epoch
  status.setText(R.string.opening_front_camera)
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
   }catch(e:Exception){cameraStartupFailed(e)}
  },ContextCompat.getMainExecutor(this))
  }catch(e:Exception){if(bindEpoch==epoch)cameraStartupFailed(e)}
 }
 private fun cameraStartupFailed(error:Exception){
  unbindOwned()
  clearResults()
  status.setText(R.string.camera_start_failed)
  retryStartup.setText(R.string.retry_camera)
  retryStartup.visibility=View.VISIBLE
  event(0,"CAMERA_FAILED_${error.javaClass.simpleName}")
 }
 internal fun consume(image:ImageProxy){val callbackNs=SystemClock.elapsedRealtimeNanos();val scoreToken=scoreCapture.token();val captureConfig=business?.policyVersion() ?: "unconfigured";val id=ids.incrementAndGet();val epoch=generation.get();event(id,"CALLBACK")
  val observation=monitor
  val release=FrameRelease{image.close()}
  val accepting=active && alive.get()
  val permit=if(accepting) gate.tryEnter() else null
  if(permit==null){
   if(accepting)observation?.dropBusy()
   val error=release.attempt();event(id,if(error==null)"DROPPED_BUSY_OR_INACTIVE" else "FAILED_CLOSE_${error.javaClass.simpleName}");return}
  try {
   val measured=observation?.admit(id,callbackNs)
   if(scoreToken!=null)scoreCapture.begin(scoreToken,com.faceoslab.identity.ScoreCapture.Sample(id,(SystemClock.elapsedRealtime()-captureStart).coerceAtLeast(0),epoch,-1,-1,"PENDING",configVersion=captureConfig))
   val rotation=image.imageInfo.rotationDegrees
   // Shared viewport crop, rotated upright; source transform uses identical cropped coordinates.
   val source=ImageProxyTransformFactory().apply{isUsingRotationDegrees=true;isUsingCropRect=true}.getOutputTransform(image)
   val crop=image.cropRect
   val rgb=FrameTransformer.rgb(crop.width(),crop.height(),image.planes.map{FrameTransformer.Plane(it.buffer.duplicate(),it.rowStride,it.pixelStride)},rotation,crop.left,crop.top)
   event(id,"CONVERTED");release.attempt()?.let{throw it};event(id,"SUBMITTED")
   measured?.phase="等待推理线程"
   measured?.timing?.submitted=SystemClock.elapsedRealtimeNanos()
   inference.execute{try{if(!alive.get()||!active||epoch!=generation.get()){event(id,"CANCELLED_BEFORE_RUN");if(scoreToken!=null)scoreCapture.add(scoreToken,com.faceoslab.identity.ScoreCapture.Sample(id,(SystemClock.elapsedRealtime()-captureStart).coerceAtLeast(0),epoch,-1,-1,"CANCELLED_BEFORE_RUN",configVersion=captureConfig));observation?.finish(id);permit.close();return@execute};measured?.startInference();event(id,"RUN_START");beforeInferenceFrame { business?.reset() };M3TestHooks.beforeRun?.invoke();val (faces,policyTime,decision,detectorNs)=evaluateDetectedFrame(rgb,checkNotNull(detector),business,epoch,scoreToken!=null,SystemClock::elapsedRealtime){stage->measured?.stage(stage);event(id,stage)}
    if(scoreToken!=null){val observed=decision?.scores?.copy(frame=id,elapsedMs=policyTime-captureStart) ?: com.faceoslab.identity.ScoreCapture.Sample(id,policyTime-captureStart,epoch,-1,-1,if(faces.size==1)"NO_RESULT" else if(faces.isEmpty())"NO_FACE" else "MULTIPLE_FACES",configVersion=captureConfig)
     main.post{val current=valid(epoch) && (decision==null || business?.isCurrent(decision)!=false)
      scoreCapture.add(scoreToken,if(current)observed else observed.copy(outcome="CANCELLED_STALE_RESULT",pad=null,cosine=null,gap=null,candidates=0,topCandidate=null))
      if(scoreCapture.isFull() && scoreCapture.token()==scoreToken)stopScoreCapture("LIMIT") }}
    event(id,"RUN_END")
    measured?.timing?.postedToUi=SystemClock.elapsedRealtimeNanos()
    postOutcome(id,epoch,permit,observation) {
     val target=preview.outputTransform
     if(target==null){resetBeforeInference.set(true);clearResults();status.text="等待预览坐标变换";event(id,"DROPPED_NO_TRANSFORM")}
     else {
      val transform=CoordinateTransform(source,target)
      val mapped=faces.map{f->val rect=RectF(f.box[0],f.box[1],f.box[2],f.box[3]);transform.mapRect(rect);val points=f.points.copyOf();transform.mapPoints(points);require(floatArrayOf(rect.left,rect.top,rect.right,rect.bottom).all{it.isFinite()} && points.all{it.isFinite()});Triple(rect,points,f.score)}
      updateBusiness(decision,epoch,business)
      showResult(id,mapped,(SystemClock.elapsedRealtimeNanos()-callbackNs)/1000000,detectorNs/1_000_000)
      if(measured!=null)observation.publish(measured,detectorNs)
     }
    }
   }catch(e:Exception){
    try {
     business?.reset()
     if(scoreToken!=null)scoreCapture.add(scoreToken,com.faceoslab.identity.ScoreCapture.Sample(id,(SystemClock.elapsedRealtime()-captureStart).coerceAtLeast(0),epoch,-1,-1,"MODEL_ERROR",configVersion=captureConfig))
    } finally {
     postOutcome(id,epoch,permit,observation){failFrame(id,"RUN",e)}
    }
   }}
  }catch(e:Exception){
   resetBeforeInference.set(true)
   release.attempt()?.let{if(it!==e)e.addSuppressed(it)}
   try {
    if(scoreToken!=null)scoreCapture.add(scoreToken,com.faceoslab.identity.ScoreCapture.Sample(id,(SystemClock.elapsedRealtime()-captureStart).coerceAtLeast(0),epoch,-1,-1,"INPUT_ERROR",configVersion=captureConfig))
   } finally {
    postOutcome(id,epoch,permit,observation){failFrame(id,"CONVERT_OR_SUBMIT",e)}
   }
  }
 }
 private var businessUiSequence=0L
 internal fun updateBusiness(decision:com.faceoslab.identity.BusinessPipeline.Result?,epoch:Long,pipeline:com.faceoslab.identity.BusinessPipeline?){
  val sequence=++businessUiSequence
  if(!valid(epoch)){businessText=null;return}
      val currentDecision=decision?.takeIf{pipeline?.isCurrent(it)==true}
      if(classroom && currentDecision?.classroomSaved==true){
       Toast.makeText(this,"课堂身份已加密保存",Toast.LENGTH_SHORT).show()
       finish()
       return
      }
      waitingForSave?.let { token ->
       if(pipeline?.enrollment?.current(token)==true && currentDecision?.sampleCount==3){
        businessText="请继续单独入镜，正在确认新的真人证据"
       }else{
        waitingForSave=null
        reviewing=false
        businessText="本次确认已失效，请重新采样"
       }
       return
      }
      businessText=currentDecision?.text
      if (!intent.hasExtra("enroll")) classroomView?.showDecision(currentDecision?.policyStatus)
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
    if(classroom){
     val nickname=checkNotNull(intent.getStringExtra("enroll"))
     val dialog=android.app.AlertDialog.Builder(this)
      .setTitle("保存课堂身份“$nickname”？")
      .setMessage("请确认采样全程为本人。确认后请保持单独入镜，取得新的连续真人证据后才会写入本机。")
      .setNegativeButton("取消"){_,_->pipeline.enrollment.clear();reviewing=false}
      .setPositiveButton("确认并核验"){_,_->
       waitingForSave=review.token
       inference.execute {
        try{check(valid(epoch));pipeline.confirmClassroomEnrollment(review,nickname)}
        catch(e:IllegalStateException){main.post{if(valid(epoch) && waitingForSave==review.token){
         waitingForSave=null;reviewing=false;status.text="确认已失效，请重新采样"
        }}}
       }
      }
     reviewDialog=dialog.create().also{it.setOnCancelListener{pipeline.enrollment.clear();reviewing=false};it.show()}
     return@post
    }
    val near=review.nearestName?.let{"最相似已存模板：$it，相似度${"%.3f".format(review.score)}。未标定，不自动认定重复。"}?:"模板库为空。"
    fun save(replace:Boolean){try{inference.execute{try{check(valid(epoch));pipeline.save(review,intent.getStringExtra("enroll")?:"",replace);main.post{if(valid(epoch)){status.text="模板已加密保存；身份阈值仍未标定";finish()}}}catch(e:Exception){main.post{if(valid(epoch)){status.text="保存失败或采样失效，请重新采样";reviewing=false}}}}}catch(_:java.util.concurrent.RejectedExecutionException){pipeline.enrollment.clear();reviewing=false}}
    val dialog=android.app.AlertDialog.Builder(this).setTitle("确认保存3个研究模板").setMessage(near+"\n仅保存特征，不保存图像。确认采样全程为你本人。").setNegativeButton("取消"){_,_->pipeline.enrollment.clear();reviewing=false}.setPositiveButton("新建保存"){_,_->save(false)}
    if(review.nearestId!=null)dialog.setNeutralButton("替换该身份"){_,_->save(true)}
    reviewDialog=dialog.create().also{it.setOnCancelListener{pipeline.enrollment.clear();reviewing=false};it.show()}
   }
  }catch(e:Exception){main.post{if(valid(epoch)){status.text="采样已失效，请重新采样";reviewing=false}}}}}catch(_:java.util.concurrent.RejectedExecutionException){reviewing=false}
 }
 private fun showResult(id:Long,faces:List<Triple<RectF,FloatArray,Float>>,elapsedMs:Long,detectorMs:Long?=null){
  overlay.faces=faces;overlay.invalidate()
  val room=classroomView
  if(room!=null){
   status.text=businessText ?: if(faces.isEmpty())"无人脸" else "等待有效判定"
   room.showFrame(id,faces.size,detectorMs,elapsedMs)
  }else{
   val stage=detectorMs?.let{"；检测阶段 $it ms"}.orEmpty()
   status.text="检测 ${faces.size} 人$stage；回调至应用 $elapsedMs ms；帧 $id"+(businessText?.let{"\n$it"}?:"")
  }
  event(id,"APPLIED")
 }
 internal fun epochForTest()=generation.get()
 internal fun applyForTest(id:Long,epoch:Long){postOutcome(id,epoch,checkNotNull(gate.tryEnter())){showResult(id,listOf(Triple(RectF(0f,0f,1f,1f),FloatArray(10),.9f)),1)}}
 internal fun bindingPendingForTest()=bindEpoch!=null
 internal fun retryBindingForTest(){bind()}
 // The UI publishes an invalidation before returning the frame permit. Only the inference worker mutates PAD history.
 internal fun beforeInferenceFrame(reset:()->Unit) {
  if(resetBeforeInference.getAndSet(false))reset()
 }
 private fun failFrame(id:Long,stage:String,e:Exception){
  if(stage=="APPLY")resetBeforeInference.set(true)
  try {clearResults();status.text=getString(com.faceoslab.R.string.detection_failed_stage,stage)}
  catch(_:Exception){event(0,"ERROR_PRESENTATION_FAILED")}
  finally {event(id,"FAILED_${stage}_${e.javaClass.simpleName}")}
 }
 private fun postOutcome(id:Long,epoch:Long,permit:CameraFrameGate.Permit,observation:ClassroomMonitor?=null,apply:()->Unit){
  observation?.awaitingUi(id)
  val accepted=main.post {
   try {if(!valid(epoch))event(id,"CANCELLED_BEFORE_APPLY") else try{M3TestHooks.beforeApply?.invoke();apply()}catch(e:Exception){failFrame(id,"APPLY",e)}}
   finally {observation?.finish(id);permit.close()}
  }
  if(!accepted){resetBeforeInference.set(true);observation?.finish(id);permit.close();event(id,"CANCELLED_UI_REJECTED")}
 }
 private fun unbindOwned(){
  cameraUseCase?.clearAnalyzer()
  val owned=listOfNotNull(cameraUseCase,previewUseCase).toTypedArray()
  if(owned.isNotEmpty())provider?.unbind(*owned)
  cameraUseCase=null;previewUseCase=null;bindEpoch=null
 }

 override fun onStart(){super.onStart();active=true;clearResults();if(ContextCompat.checkSelfPermission(this,Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED)status.text="未授权相机，请返回实时页申请";orientation?.enable();event(0,"START");if(ready)preview.post{bind()}}
 override fun onStop(){closeMonitor();stopScoreCapture("PAGE_STOP");generation.incrementAndGet();orientation?.disable();active=false;unbindOwned();clearResults();event(0,"STOP");super.onStop()}
 override fun onDestroy(){alive.set(false);active=false;generation.incrementAndGet();unbindOwned();analysis.shutdown();scoreWriter.shutdown()
  try {inference.execute{closeModel()}} catch(e:java.util.concurrent.RejectedExecutionException){
   event(0,"CLOSE_QUEUE_REJECTED")
   Thread({inference.awaitTermination(Long.MAX_VALUE,java.util.concurrent.TimeUnit.NANOSECONDS);closeModel()},"faceos-close").start()
  } finally {inference.shutdown()};event(0,"DESTROY");super.onDestroy()}
 private fun closeModel(){try{try{business?.close()}finally{business=null;detector?.close()}}catch(e:Exception){event(0,"CLOSE_FAILED_${e.javaClass.simpleName}")}finally{detector=null;ready=false;event(0,"MODEL_CLOSED")}}
 inner class Overlay:View(this@LiveScreen){
  var faces:List<Triple<RectF,FloatArray,Float>> = emptyList()
  private val density=resources.displayMetrics.density
  private val outline=Paint(Paint.ANTI_ALIAS_FLAG).apply {
   color=context.getColor(R.color.classroom_success);style=Paint.Style.STROKE;strokeWidth=2*density
  }
  private val point=Paint(Paint.ANTI_ALIAS_FLAG).apply { color=outline.color }
  private val backdrop=Paint(Paint.ANTI_ALIAS_FLAG).apply { color=context.getColor(R.color.classroom_overlay) }
  private val caption=Paint(Paint.ANTI_ALIAS_FLAG).apply {
   color=context.getColor(R.color.classroom_on_accent)
   textSize=android.util.TypedValue.applyDimension(android.util.TypedValue.COMPLEX_UNIT_SP,13f,resources.displayMetrics)
  }
  override fun onDraw(canvas:Canvas){
   super.onDraw(canvas)
   for((box,points,score) in faces){
    canvas.drawRect(box,outline)
    for(i in 0..4)canvas.drawCircle(points[2*i],points[2*i+1],2.5f*density,point)
    val text=String.format(java.util.Locale.ROOT,"检测 %.2f",score)
    val padding=3*density
    val w=caption.measureText(text)+2*padding
    val h=caption.descent()-caption.ascent()+2*padding
    val label=DetectionLabel.place(box.left,box.top,box.right,box.bottom,width,height,w,h)?:continue
    canvas.drawRoundRect(label.x,label.y,label.x+w,label.y+h,padding,padding,backdrop)
    canvas.drawText(text,label.x+padding,label.y+padding-caption.ascent(),caption)
   }
  }
 }
}
