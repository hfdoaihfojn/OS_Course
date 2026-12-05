package com.faceoslab.camera
import android.content.Context
import com.faceoslab.core.inference.*
import org.json.JSONObject
import java.io.File
import kotlin.math.*
class ScrfdDetector(context:Context, graph:ai.onnxruntime.OrtSession.SessionOptions.OptLevel?=null):java.io.Closeable {
 data class Face(val score:Float,val box:FloatArray,val points:FloatArray)
 private val spec=JSONObject(context.assets.open("m3/spec.json").bufferedReader().use{it.readText()})
 private val names=spec.getJSONArray("output_names").let{a->List(a.length()){a.getString(it)}}
 private val file=ModelAssetStore.obtain(File(context.cacheDir,"m3-models"),spec.getString("onnx_sha256")){context.assets.open("m3/scrfd.onnx")}
 private val model=CpuModel(file,spec.getString("onnx_sha256"),spec.getString("input_name"),longArrayOf(1,3,640,640),names,graphOptimization=graph)
 fun detect(image:ModelPreprocessing.Rgb):List<Face>{
  return detect(image){}
 }
 fun detect(image:ModelPreprocessing.Rgb,event:(String)->Unit):List<Face>{
  event("PREPROCESS_START");val input=ModelPreprocessing.prepare("scrfd_500m_kps",image,profile=event);event("PREPROCESS_END")
  event("ORT_START");val raw=model.run(input);event("ORT_END")
  val result=ScrfdPostprocessor.decode(raw,names,image.width,image.height);event("POSTPROCESS_END");return result
 }

 override fun close()=model.close()
}
