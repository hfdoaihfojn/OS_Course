package com.faceoslab.camera
import org.junit.Test
import org.junit.Assert.*
import com.faceoslab.core.inference.CpuModel
class ScrfdPostprocessorTest {
 @Test fun rawBoundaryNmsAndNegativeBackground(){
  val names=List(9){it.toString()};val raw=mutableMapOf<String,CpuModel.Output>()
  for(l in 0..2){val n=640/(8 shl l);val count=n*n*2;raw[names[l]]=CpuModel.Output(longArrayOf(count.toLong(),1),FloatArray(count));raw[names[l+3]]=CpuModel.Output(longArrayOf(count.toLong(),4),FloatArray(count*4){-1f});raw[names[l+6]]=CpuModel.Output(longArrayOf(count.toLong(),10),FloatArray(count*10))}
  val score=raw.getValue("0").values;score[0]=.9f;score[1]=.8f;val b=raw.getValue("3").values
  floatArrayOf(12.5f,1.25f,1.25f,1.25f,0f,1.25f,1.25f,1.25f).copyInto(b)
  val result=ScrfdPostprocessor.decode(raw,names,640,640);assertEquals(2,result.size);assertEquals(-100f,result[0].box[0],0f);assertEquals(0f,result[1].box[0],0f)
 }
}
