package com.faceoslab.camera
import java.nio.ByteBuffer
import com.faceoslab.core.inference.ModelPreprocessing
object FrameTransformer {
 data class Plane(val data: ByteBuffer, val row: Int, val pixel: Int)
 fun rgb(w:Int,h:Int,planes:List<Plane>,rotation:Int,left:Int=0,top:Int=0):ModelPreprocessing.Rgb {
  require(rotation in listOf(0,90,180,270));require(planes.size==3)
  require(w>0 && h>0 && left>=0 && top>=0 && w.toLong()*h*3<=Int.MAX_VALUE)
  for((index,p) in planes.withIndex()) {
   require(p.row>0 && p.pixel>0)
   val right=(left.toLong()+w-1)/(if(index==0)1 else 2)
   val bottom=(top.toLong()+h-1)/(if(index==0)1 else 2)
   require(right*p.pixel<p.row) { "Crop exceeds row stride" }
   require(p.data.position().toLong()+bottom*p.row+right*p.pixel<p.data.limit()) { "Plane buffer too short" }
  }
  val ow=if(rotation%180==0)w else h; val oh=if(rotation%180==0)h else w
  val out=ByteArray(ow*oh*3)
  fun read(p:Int,x:Int,y:Int):Int {val a=planes[p];return a.data.get(a.data.position()+y*a.row+x*a.pixel).toInt() and 255}
  for(y in 0 until h)for(x in 0 until w){
   val yy=read(0,x+left,y+top)-16;val u=read(1,(x+left)/2,(y+top)/2)-128;val v=read(2,(x+left)/2,(y+top)/2)-128;val c=yy.coerceAtLeast(0)*298
   val dx=when(rotation){90->h-1-y;180->w-1-x;270->y;else->x};val dy=when(rotation){90->x;180->h-1-y;270->w-1-x;else->y};val i=(dy*ow+dx)*3
   out[i]=((c+409*v+128) shr 8).coerceIn(0,255).toByte();out[i+1]=((c-100*u-208*v+128) shr 8).coerceIn(0,255).toByte();out[i+2]=((c+516*u+128) shr 8).coerceIn(0,255).toByte()
  }
  return ModelPreprocessing.Rgb(ow,oh,out)
 }
}
