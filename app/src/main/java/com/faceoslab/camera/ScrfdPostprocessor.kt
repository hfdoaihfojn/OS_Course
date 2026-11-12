package com.faceoslab.camera
import com.faceoslab.core.inference.CpuModel
import com.faceoslab.camera.ScrfdDetector.Face
import kotlin.math.*
object ScrfdPostprocessor {
 fun decode(raw:Map<String,CpuModel.Output>,names:List<String>,width:Int,height:Int):List<Face>{
  require(width>0 && height>0 && names.size==9)
  val scale=min(640f/width,640f/height);val faces=mutableListOf<Face>()
  for(level in 0..2){val stride=8 shl level;val n=640/stride;val scores=raw.getValue(names[level]).values;val boxes=raw.getValue(names[level+3]).values;val points=raw.getValue(names[level+6]).values
   check(scores.size==n*n*2 && boxes.size==scores.size*4 && points.size==scores.size*10)
   for((offset,channels) in listOf(0 to 1,3 to 4,6 to 10))check(raw.getValue(names[level+offset]).shape.contentEquals(longArrayOf((n*n*2).toLong(),channels.toLong()))) { "Output shape mismatch" }
   require(scores.all{it.isFinite() && it in 0f..1f} && boxes.all{it.isFinite()} && points.all{it.isFinite()})
   for(i in scores.indices)if(scores[i]>=.5f){val x=(i/2%n)*stride.toFloat();val y=(i/2/n)*stride.toFloat();val b=floatArrayOf(x-boxes[i*4]*stride,y-boxes[i*4+1]*stride,x+boxes[i*4+2]*stride,y+boxes[i*4+3]*stride).map{it/scale}.toFloatArray();if(b[2]<=b[0]||b[3]<=b[1])continue
    faces+=Face(scores[i],b,FloatArray(10){j->((if(j%2==0)x else y)+points[i*10+j]*stride)/scale})}
  }
  val kept=mutableListOf<Face>();for(f in faces.sortedByDescending{it.score}){if(kept.none{a->val b=f.box;val c=a.box;val inter=max(0f,min(b[2],c[2])-max(b[0],c[0])+1)*max(0f,min(b[3],c[3])-max(b[1],c[1])+1);inter/((b[2]-b[0]+1)*(b[3]-b[1]+1)+(c[2]-c[0]+1)*(c[3]-c[1]+1)-inter)>.4f})kept+=f};return kept
 }
}
