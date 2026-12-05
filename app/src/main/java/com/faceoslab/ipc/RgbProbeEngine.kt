package com.faceoslab.ipc

import android.content.Context
import com.faceoslab.camera.ModelAssetStore
import com.faceoslab.camera.ScrfdPostprocessor
import com.faceoslab.core.inference.CpuModel
import com.faceoslab.core.inference.ModelPreprocessing
import com.faceoslab.core.inference.ModelPreprocessing.Rgb
import com.faceoslab.identity.FaceAlignment
import java.io.Closeable
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.security.MessageDigest
import org.json.JSONObject

/** Synthetic RGB parity probe. Landmark and box fixtures are independent of detector results. */
internal class RgbProbeEngine(context:Context,intraOpThreads:Int=1):Closeable {
 private val models=linkedMapOf<String,CpuModel>()
 private val detector="scrfd_500m_kps"
 private val edge="edgeface_xxs"
 private val pad="minifas_v2"
 init {
  try {
   for(id in listOf(detector,edge,pad)){
    val folder=if(id==detector) "m3" else "m4"
    val specName=if(id==detector) "spec" else id
    val asset=if(id==detector) "scrfd" else id
    val spec=JSONObject(context.assets.open("$folder/$specName.json").bufferedReader().use{it.readText()})
    val sha=spec.getString("onnx_sha256")
    val file=ModelAssetStore.obtain(File(context.cacheDir,"$folder-models"),sha){context.assets.open("$folder/$asset.onnx")}
    val shape=spec.getJSONArray("input_shape")
    val names=spec.getJSONArray("output_names")
    models[id]=CpuModel(file,sha,spec.getString("input_name"),LongArray(shape.length()){shape.getLong(it)},List(names.length()){names.getString(it)},intraOpThreads)
   }
  }catch(e:Throwable){close();throw e}
 }
 data class Output(val tensors:Map<String,CpuModel.Output>,val detections:Int){
  fun signature():String {
   val result=JSONObject().put("detections",detections)
   for((name,t) in tensors){
    val digest=MessageDigest.getInstance("SHA-256")
    val bytes=ByteBuffer.allocate(4096).order(ByteOrder.LITTLE_ENDIAN)
    t.values.forEach{value->
     if(bytes.remaining()<4){digest.update(bytes.array(),0,bytes.position());bytes.clear()}
     bytes.putFloat(value)
    }
    digest.update(bytes.array(),0,bytes.position())
    val hex=digest.digest().joinToString(""){"%02x".format(it)}
    result.put(name,t.shape.joinToString("x")+":"+hex)
   }
   return result.toString()
  }
 }
 /** Live diagnostics return only a categorical stage marker to the camera client. */
 fun syntheticCameraSignature(image:Rgb, spans:RunSpans?=null):String {
  require(image.width==320 && image.height==240)
  val sha=MessageDigest.getInstance("SHA-256").digest(image.bytes).joinToString(""){"%02x".format(it)}
  require(sha=="eb63f4737f6f80eab6b598f723ed2885e954af2449edf93ebb0bc6c60a6381a8") {
   "Numerical comparison is restricted to the procedural fixture"
  }
  val signature=JSONObject()
  val result=runDetected(image,spans){id,outputs ->
   val named=outputs.mapKeys{(name,_) -> "$id/$name"}
   val parts=JSONObject(Output(named,0).signature())
   for(name in named.keys)signature.put(name,parts.getString(name))
  }
  signature.put("status",result.status)
  return signature.toString()
 }

 fun runDetected(image:Rgb, spans:RunSpans?=null):DetectedOutput = runDetected(image,spans,null)

 private fun runDetected(image:Rgb,spans:RunSpans?,inspect:((String,Map<String,CpuModel.Output>)->Unit)?):DetectedOutput {
  fun runModel(id:String,input:FloatArray)=models.getValue(id).run(input,spans?.let { log -> { a,b -> log.record("ort_"+id,a,b) } })
  val prepare={ ModelPreprocessing.prepare(detector,image) }
  val raw=runModel(detector,spans?.timed("pre_scrfd",prepare) ?: prepare())
  inspect?.invoke(detector,raw)
  val decode={ ScrfdPostprocessor.decode(raw,raw.keys.toList(),image.width,image.height) }
  val faces=spans?.timed("decode_scrfd",decode) ?: decode()
  return detectedInputs(image,faces,spans){id,input ->
   runModel(id,input).also { inspect?.invoke(id,it) }
  }
 }
 fun run(image:Rgb):Output {
  val outputs=linkedMapOf<String,CpuModel.Output>()
  fun infer(id:String,src:Rgb,box:IntArray?=null):Map<String,CpuModel.Output>{
   val raw=models.getValue(id).run(ModelPreprocessing.prepare(id,src,box))
   for((name,t) in raw)outputs["$id/$name"]=t
   return raw
  }
  val raw=infer(detector,image)
  val faces=ScrfdPostprocessor.decode(raw,raw.keys.toList(),image.width,image.height)
  val points=FaceAlignment.reference().map{it.toFloat()}.toFloatArray()
  infer(edge,FaceAlignment.warp(image,FaceAlignment.fit(points)))
  val box=intArrayOf(image.width*3/8,image.height/3,maxOf(1,image.width*3/20),maxOf(1,image.height/4))
  infer(pad,image,box)
  return Output(outputs,faces.size)
 }
 override fun close(){models.values.forEach{it.close()};models.clear()}
}
