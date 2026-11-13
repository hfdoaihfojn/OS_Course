package com.faceoslab.identity

import com.faceoslab.core.inference.ModelPreprocessing.Rgb
import kotlin.math.*

/** Locked EdgeFace reference: square 112 crop, x offset +8; source is upright unmirrored RGB. */
object FaceAlignment {
 fun reference()=doubleArrayOf(38.29459953,51.69630051,73.53179932,51.50139999,56.02519989,71.73660278,41.54930115,92.3655014,70.72990036,92.20410156)
 data class Transform(val a:Double,val b:Double,val tx:Double,val ty:Double,val rmse:Double){
  fun matrix()=doubleArrayOf(a,-b,tx,b,a,ty)
 }
 fun fit(points:FloatArray):Transform {
  require(points.size==10 && points.all{it.isFinite()})
  val target=reference();val sx=(0..4).sumOf{points[it*2].toDouble()}/5;val sy=(0..4).sumOf{points[it*2+1].toDouble()}/5
  val dx=(0..4).sumOf{target[it*2]}/5;val dy=(0..4).sumOf{target[it*2+1]}/5
  var xx=0.0;var yy=0.0;var xy=0.0;var dot=0.0;var cross=0.0
  for(i in 0..4){val x=points[2*i]-sx;val y=points[2*i+1]-sy;val u=target[2*i]-dx;val v=target[2*i+1]-dy;xx+=x*x;yy+=y*y;xy+=x*y;dot+=x*u+y*v;cross+=x*v-y*u}
  val variance=xx+yy;require(variance>1e-8 && xx*yy-xy*xy>variance*variance*1e-8){"Degenerate landmarks"}
  // SCRFD point order must remain left eye, right eye, nose, left mouth, right mouth.
  val ex=points[2]-points[0];val ey=points[3]-points[1]
  val mx=(points[6]+points[8])/2-points[0];val my=(points[7]+points[9])/2-points[1]
  require(ex*my-ey*mx>0){"Mirrored or invalid landmark order"}
  val a=dot/variance;val b=cross/variance;require(a*a+b*b>1e-12)
  val tx=dx-a*sx+b*sy;val ty=dy-b*sx-a*sy
  val error=sqrt((0..4).sumOf{val x=points[2*it];val y=points[2*it+1];(a*x-b*y+tx-target[2*it]).pow(2)+(b*x+a*y+ty-target[2*it+1]).pow(2)}/5)
  return Transform(a,b,tx,ty,error)
 }
 fun warp(image:Rgb,t:Transform):Rgb {
  require(t.matrix().all{it.isFinite()});val det=t.a*t.a+t.b*t.b;require(det>1e-12)
  val out=ByteArray(112*112*3)
  fun sample(x:Int,y:Int,c:Int)=if(x in 0 until image.width && y in 0 until image.height) image.bytes[(y*image.width+x)*3+c].toInt() and 255 else 0
  for(y in 0 until 112)for(x in 0 until 112){val u=x-t.tx;val v=y-t.ty;val sx=(t.a*u+t.b*v)/det;val sy=(-t.b*u+t.a*v)/det
   if(sx < -1 || sy < -1 || sx > image.width || sy > image.height)continue
   val l=floor(sx).toInt();val top=floor(sy).toInt();val wx=sx-l;val wy=sy-top
   for(c in 0..2){val value=(sample(l,top,c)*(1-wx)+sample(l+1,top,c)*wx)*(1-wy)+(sample(l,top+1,c)*(1-wx)+sample(l+1,top+1,c)*wx)*wy;out[(y*112+x)*3+c]=floor(value+.5).toInt().coerceIn(0,255).toByte()}
  };return Rgb(112,112,out)
 }
}
