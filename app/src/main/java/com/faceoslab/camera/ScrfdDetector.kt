package com.faceoslab.camera
import android.content.Context
import com.faceoslab.core.inference.*
import org.json.JSONObject
import java.io.File
import kotlin.math.*
class ScrfdDetector(context:Context):java.io.Closeable {
 data class Face(val score:Float,val box:FloatArray,val points:FloatArray)
 private val spec=JSONObject(context.assets.open("m3/spec.json").bufferedReader().use{it.readText()})
 private val names=spec.getJSONArray("output_names").let{a->List(a.length()){a.getString(it)}}
 private val file=File(context.cacheDir,"m3-scrfd.onnx").apply{context.assets.open("m3/scrfd.onnx").use{input->outputStream().use{input.copyTo(it)}}}
 private val model=CpuModel(file,spec.getString("onnx_sha256"),spec.getString("input_name"),longArrayOf(1,3,640,640),names)
 fun detect(image:ModelPreprocessing.Rgb):List<Face>{
  val raw=model.run(ModelPreprocessing.prepare("scrfd_500m_kps",image));val scale=min(640f/image.width,640f/image.height);val faces=mutableListOf<Face>()
  for(level in 0..2){val stride=8 shl level;val n=640/stride;val scores=raw.getValue(names[level]).values;val boxes=raw.getValue(names[level+3]).values;val points=raw.getValue(names[level+6]).values
   check(scores.size==n*n*2 && boxes.size==scores.size*4 && points.size==scores.size*10)
   for(i in scores.indices)if(scores[i]>=.5f){val x=(i/2%n)*stride.toFloat();val y=(i/2/n)*stride.toFloat();val b=floatArrayOf(x-boxes[i*4]*stride,y-boxes[i*4+1]*stride,x+boxes[i*4+2]*stride,y+boxes[i*4+3]*stride).map{it/scale}.toFloatArray();if(b[2]<=b[0]||b[3]<=b[1])continue
    faces+=Face(scores[i],b,FloatArray(10){j->((if(j%2==0)x else y)+points[i*10+j]*stride)/scale})}
  }
  val kept=mutableListOf<Face>();for(f in faces.sortedByDescending{it.score}){if(kept.none{a->val b=f.box;val c=a.box;val inter=max(0f,min(b[2],c[2])-max(b[0],c[0])+1)*max(0f,min(b[3],c[3])-max(b[1],c[1])+1);inter/((b[2]-b[0]+1)*(b[3]-b[1]+1)+(c[2]-c[0]+1)*(c[3]-c[1]+1)-inter)>.4f})kept+=f};return kept
 }
 override fun close()=model.close()
}
