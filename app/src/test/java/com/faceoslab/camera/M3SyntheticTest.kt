package com.faceoslab.camera
import org.junit.Test
import org.junit.Assert.*
import java.nio.ByteBuffer
import com.faceoslab.core.inference.CpuModel
class M3SyntheticTest {
 private fun planes():List<FrameTransformer.Plane>{
  val y=ByteArray(2+8*6){0};for(j in 0..5)for(i in 0..5)y[2+j*8+i]=(16+10*j+i).toByte()
  fun uv()=ByteBuffer.wrap(ByteArray(1+8*3){128.toByte()}).apply{position(1)}
  return listOf(FrameTransformer.Plane(ByteBuffer.wrap(y).apply{position(2)},8,1),FrameTransformer.Plane(uv(),8,2),FrameTransformer.Plane(uv(),8,2))
 }
 @Test fun nonSquareOffsetCropAndQuarterTurns(){
  val base=FrameTransformer.rgb(4,2,planes(),0,1,3)
  for(y in 0..1)for(x in 0..3){val expected=((10*(y+3)+x+1)*298+128 shr 8).coerceIn(0,255);assertEquals(expected,base.bytes[(y*4+x)*3].toInt() and 255)}
  for(rotation in listOf(90,270)){val actual=FrameTransformer.rgb(4,2,planes(),rotation,1,3);assertEquals(2,actual.width);assertEquals(4,actual.height)
   val order=if(rotation==90)intArrayOf(4,0,5,1,6,2,7,3) else intArrayOf(3,7,2,6,1,5,0,4)
   for(i in order.indices)for(c in 0..2)assertEquals(base.bytes[order[i]*3+c],actual.bytes[i*3+c])
  }
 }
 @Test fun truncatedPlaneFailsBeforeConversion(){val p=planes().toMutableList();p[0].data.limit(8);assertThrows(IllegalArgumentException::class.java){FrameTransformer.rgb(4,2,p,0,1,3)}}
 @Test fun invalidDimensionsStridesAndCrop(){
  for(args in listOf(intArrayOf(0,2,0,0),intArrayOf(4,2,-1,0),intArrayOf(Int.MAX_VALUE,2,0,0),intArrayOf(Int.MAX_VALUE,Int.MAX_VALUE,0,0)))assertThrows(IllegalArgumentException::class.java){FrameTransformer.rgb(args[0],args[1],planes(),0,args[2],args[3])}
  val p=planes().toMutableList();p[1]=p[1].copy(row=0);assertThrows(IllegalArgumentException::class.java){FrameTransformer.rgb(4,2,p,0)}
 }
 private val names=List(9){it.toString()}
 private fun raw():MutableMap<String,CpuModel.Output>{val r=mutableMapOf<String,CpuModel.Output>();for(l in 0..2){val n=640/(8 shl l);val count=n*n*2;for((offset,channels) in listOf(0 to 1,3 to 4,6 to 10))r[names[l+offset]]=CpuModel.Output(longArrayOf(count.toLong(),channels.toLong()),FloatArray(count*channels))};return r}
 private fun candidate(r:Map<String,CpuModel.Output>,l:Int,x:Int,y:Int,score:Float=.8f):Int{val i=(y*(640/(8 shl l))+x)*2;r.getValue(names[l]).values[i]=score;for(j in 0..3)r.getValue(names[l+3]).values[i*4+j]=1f;for(j in 0..9)r.getValue(names[l+6]).values[i*10+j]=j*.1f;return i}
 @Test fun threeScalesThresholdLandmarksAndLetterbox(){val r=raw();for(l in 0..2)candidate(r,l,10+l*3,12+l*3,if(l==0).5f else .8f+l*.05f)
  val faces=ScrfdPostprocessor.decode(r,names,320,160);assertEquals(3,faces.size)
  for(l in 0..2){val f=faces.single{it.score==(if(l==0).5f else .8f+l*.05f)};val stride=(8 shl l).toFloat();val x=(10+l*3)*stride;val y=(12+l*3)*stride
   assertArrayEquals(floatArrayOf(x-stride,y-stride,x+stride,y+stride).map{it/2}.toFloatArray(),f.box,.0001f)
   for(j in 0..9)assertEquals(((if(j%2==0)x else y)+j*.1f*stride)/2,f.points[j],.0001f)
  }
 }
 @Test fun belowThresholdAndDegenerateBoxesExcluded(){val r=raw();candidate(r,0,10,10,.499f);val i=candidate(r,1,10,10);r.getValue("4").values[i*4]=-1f;assertTrue(ScrfdPostprocessor.decode(r,names,640,640).isEmpty())}
 @Test fun overlappingRawBoxesSuppressLowerScore(){val r=raw();val i=candidate(r,0,10,10,.9f);r.getValue("0").values[i+1]=.8f;for(j in 0..3)r.getValue("3").values[(i+1)*4+j]=1f;assertEquals(1,ScrfdPostprocessor.decode(r,names,640,640).size)}
 @Test fun invalidValuesAndShapeRejected(){val r=raw();r.getValue("3").values[0]=Float.NaN;assertThrows(IllegalArgumentException::class.java){ScrfdPostprocessor.decode(r,names,640,640)};val b=raw();b["0"]=CpuModel.Output(longArrayOf(1,1),floatArrayOf(0f));assertThrows(IllegalStateException::class.java){ScrfdPostprocessor.decode(b,names,640,640)}}
}
