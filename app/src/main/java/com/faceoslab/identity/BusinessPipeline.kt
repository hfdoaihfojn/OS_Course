package com.faceoslab.identity

import android.content.Context
import com.faceoslab.camera.ScrfdDetector
import com.faceoslab.core.inference.ModelPreprocessing.Rgb
import org.json.JSONObject

/** One inference worker owns models and temporal state. No frame or embedding is persisted here. */
class BusinessPipeline(context:Context):java.io.Closeable {
 private val contract=listOf("edgeface_xxs","minifas_v2").joinToString("|"){id->JSONObject(context.assets.open("m4/$id.json").bufferedReader().use{it.readText()}).getString("onnx_sha256")}+"|alignment-similarity-rgb112-v1"
 private val repository=IdentityRepository.get(context)
 private val embedder=Embedder(context)
 private val pad=try{PadClassifier(context)}catch(e:Exception){embedder.close();throw e}
 // Until calibration has independent evidence, scores cannot assert identity or liveness.
 private val identityPolicy:IdentityMatching.Policy?=null
 private val stability=PadStability(null)
 private var session=-1L
 private var lastBox:FloatArray?=null
 private var target=0L
 private var lastTime=-1L
 data class Result(val text:String,val templateVersion:Long)
 fun process(image:Rgb,faces:List<ScrfdDetector.Face>,epoch:Long,timeMs:Long,event:(String)->Unit):Result {
  if(session!=epoch || lastTime<0 || timeMs-lastTime>1500){reset();session=epoch}
  lastTime=timeMs
  if(faces.size!=1){reset();return Result(if(faces.isEmpty())"无人脸" else "多人：等待唯一目标，身份与活体结果已失效",-1)}
  val face=faces.single();val box=face.box
  if(lastBox?.let{overlap(it,box)<.5f}!=false){target++;stability.clear()}
  lastBox=box.copyOf()
  val left=box[0].toInt().coerceIn(0,image.width-1);val top=box[1].toInt().coerceIn(0,image.height-1)
  val right=box[2].toInt().coerceIn(0,image.width-1);val bottom=box[3].toInt().coerceIn(0,image.height-1)
  if(right-left<20 || bottom-top<20){reset();return Result("人脸过小，证据不足",-1)}
  val transform=FaceAlignment.fit(face.points)
  if(transform.rmse>5.0){reset();return Result("姿态/关键点质量不足",-1)}
  event("PAD_START");val score=pad.score(image,intArrayOf(left,top,right-left,bottom-top));event("PAD_END")
  event("EMBED_START");val feature=embedder.extract(image,face.points);event("EMBED_END")
  try{
   val snapshot=repository.snapshot(contract)
   try{
    val padState=stability.update(PadStability.Key(epoch,target,snapshot.version,0),timeMs,score)
    val match=IdentityMatching.match(feature,snapshot.entries.map{IdentityMatching.Candidate(it.id,it.templates)},identityPolicy)
    check(match.id==null && padState==PadStability.State.INSUFFICIENT)
    return Result("三模型已执行；身份/PAD阈值未标定，暂不作判定",snapshot.version)
   }finally{snapshot.entries.forEach{entry->entry.templates.forEach{it.fill(0f)}}}
  }finally{feature.fill(0f)}
 }
 fun isCurrent(result:Result)=result.templateVersion<0 || repository.isCurrent(result.templateVersion)
 private fun overlap(a:FloatArray,b:FloatArray):Float {val w=(minOf(a[2],b[2])-maxOf(a[0],b[0])).coerceAtLeast(0f);val h=(minOf(a[3],b[3])-maxOf(a[1],b[1])).coerceAtLeast(0f);val inter=w*h;return inter/((a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-inter).coerceAtLeast(1f)}
 fun reset(){lastBox=null;lastTime=-1;stability.clear()}
 override fun close(){try{embedder.close()}finally{pad.close()}}
}
