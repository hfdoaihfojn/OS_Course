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
 private var detector:ScrfdDetector?=null;private var provider:ProcessCameraProvider?=null
 private lateinit var preview:PreviewView;private lateinit var overlay:Overlay;private lateinit var status:TextView
 private val session=java.util.UUID.randomUUID().toString()
 private fun event(id:Long,name:String){android.util.Log.i("FaceOSFrame","session=$session frameId=$id requestId=$id event=$name ns=${SystemClock.elapsedRealtimeNanos()} pid=${android.os.Process.myPid()} tid=${android.os.Process.myTid()}")}
 override fun onCreate(savedInstanceState:Bundle?){super.onCreate(savedInstanceState)
  val layout=LinearLayout(this).apply{orientation=LinearLayout.VERTICAL};status=TextView(this).apply{text="仅本地实时检测，不保存图像。准备模型…"};layout.addView(status)
  layout.addView(Button(this).apply{text="关闭检测";setOnClickListener{finish()}})
  val frame=FrameLayout(this);preview=PreviewView(this).apply{implementationMode=PreviewView.ImplementationMode.COMPATIBLE;scaleType=PreviewView.ScaleType.FIT_CENTER};overlay=Overlay();frame.addView(preview);frame.addView(overlay);layout.addView(frame,LinearLayout.LayoutParams(-1,0,1f));setContentView(layout)
  androidx.core.view.ViewCompat.setOnApplyWindowInsetsListener(layout){v,insets->val bars=insets.getInsets(androidx.core.view.WindowInsetsCompat.Type.systemBars() or androidx.core.view.WindowInsetsCompat.Type.displayCutout());val margin=(16*resources.displayMetrics.density).toInt();v.setPadding(bars.left+margin,bars.top,bars.right+margin,bars.bottom);insets}
  androidx.core.view.ViewCompat.requestApplyInsets(layout)
  orientation=object:android.view.OrientationEventListener(this){override fun onOrientationChanged(degrees:Int){if(degrees<0)return;val rotation=when(degrees){in 45..134->android.view.Surface.ROTATION_270;in 135..224->android.view.Surface.ROTATION_180;in 225..314->android.view.Surface.ROTATION_90;else->android.view.Surface.ROTATION_0};if(cameraUseCase?.targetRotation!=rotation){generation.incrementAndGet();cameraUseCase?.targetRotation=rotation;previewUseCase?.targetRotation=rotation;overlay.faces=emptyList();overlay.invalidate()}}}
  if(ContextCompat.checkSelfPermission(this,Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED){status.text="未授权相机，请返回实时页申请";return}
  inference.execute{try{detector=ScrfdDetector(this);runOnUiThread{if(alive.get())preview.post{bind()}}}catch(e:Exception){event(0,"MODEL_FAILED_${e.javaClass.simpleName}");runOnUiThread{status.text="模型加载失败"}}}
 }
 private fun bind(){if(!alive.get())return
  val future=ProcessCameraProvider.getInstance(this)
  future.addListener({if(!alive.get())return@addListener
   try{val p=future.get();provider=p;val rotation=preview.display?.rotation?:android.view.Surface.ROTATION_0
    val view=Preview.Builder().setTargetRotation(rotation).build();view.setSurfaceProvider(preview.surfaceProvider)
    val camera=ImageAnalysis.Builder().setTargetRotation(rotation).setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST).build()
    cameraUseCase=camera;previewUseCase=view
    camera.setAnalyzer(analysis){image->consume(image)}
    val group=UseCaseGroup.Builder().addUseCase(view).addUseCase(camera).setViewPort(checkNotNull(preview.viewPort)).build()
    p.bindToLifecycle(this,CameraSelector.DEFAULT_FRONT_CAMERA,group);status.text="前摄已开启；等待真实检测";event(0,"CAMERA_BOUND")
   }catch(e:Exception){status.text="相机启动失败：${e.javaClass.simpleName}";event(0,"CAMERA_FAILED")}
  },ContextCompat.getMainExecutor(this))
 }
 private fun consume(image:ImageProxy){val id=ids.incrementAndGet();val epoch=generation.get();event(id,"CALLBACK")
  if(!active||!alive.get()||!busy.compareAndSet(false,true)){image.close();event(id,"DROPPED_BUSY_OR_INACTIVE");return}
  var released=false
  try{val start=SystemClock.elapsedRealtimeNanos();val rotation=image.imageInfo.rotationDegrees
   // Shared viewport crop, rotated upright; source transform uses identical cropped coordinates.
   val source=ImageProxyTransformFactory().apply{isUsingRotationDegrees=true;isUsingCropRect=true}.getOutputTransform(image)
   val crop=image.cropRect
   val rgb=FrameTransformer.rgb(crop.width(),crop.height(),image.planes.map{FrameTransformer.Plane(it.buffer.duplicate(),it.rowStride,it.pixelStride)},rotation,crop.left,crop.top)
   event(id,"CONVERTED");image.close();released=true;event(id,"SUBMITTED")
   inference.execute{try{if(!alive.get()||!active||epoch!=generation.get()){event(id,"CANCELLED_BEFORE_RUN");busy.set(false);return@execute};event(id,"RUN_START");val faces=checkNotNull(detector).detect(rgb){stage->event(id,stage)};event(id,"RUN_END")
    runOnUiThread{try{if(!alive.get()||!active||epoch!=generation.get()){event(id,"CANCELLED_BEFORE_APPLY")}else{val target=preview.outputTransform;if(target==null){event(id,"DROPPED_NO_TRANSFORM")}else{
     val transform=CoordinateTransform(source,target);overlay.faces=faces.map{f->val rect=RectF(f.box[0],f.box[1],f.box[2],f.box[3]);transform.mapRect(rect);val points=f.points.copyOf();transform.mapPoints(points);Triple(rect,points,f.score)};overlay.invalidate();status.text="检测 ${faces.size} 人；回调至应用 ${(SystemClock.elapsedRealtimeNanos()-start)/1000000} ms；帧 $id";event(id,"APPLIED")}}
    }finally{busy.set(false)}}
   }catch(e:Exception){event(id,"FAILED_${e.javaClass.simpleName}");busy.set(false)}}
  }catch(e:Exception){if(!released)image.close();busy.set(false);event(id,"FAILED_CONVERT_${e.javaClass.simpleName}")}
 }
 override fun onStart(){super.onStart();active=true;orientation?.enable();event(0,"START")}
 override fun onStop(){generation.incrementAndGet();orientation?.disable();active=false;overlay.faces=emptyList();overlay.invalidate();event(0,"STOP");super.onStop()}
 override fun onDestroy(){alive.set(false);active=false;provider?.unbindAll();analysis.shutdown();inference.execute{detector?.close();detector=null;event(0,"MODEL_CLOSED")};inference.shutdown();super.onDestroy()}
 inner class Overlay:View(this@LiveScreen){var faces:List<Triple<RectF,FloatArray,Float>> = emptyList();private val pen=Paint().apply{color=Color.GREEN;strokeWidth=3f;textSize=32f}
  override fun onDraw(canvas:Canvas){super.onDraw(canvas);for((box,points,score) in faces){pen.style=Paint.Style.STROKE;canvas.drawRect(box,pen);pen.style=Paint.Style.FILL;for(i in 0..4)canvas.drawCircle(points[2*i],points[2*i+1],4f,pen);canvas.drawText("%.2f".format(score),box.left,box.top.coerceAtLeast(32f),pen)}}
 }
}
