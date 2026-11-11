package com.faceoslab.camera
import org.junit.Test
import org.junit.Assert.*
import java.nio.ByteBuffer
class FrameTransformerTest {
 private fun planes()=listOf(FrameTransformer.Plane(ByteBuffer.wrap(byteArrayOf(16,81,0,0,145.toByte(),235.toByte(),0,0)),4,1),FrameTransformer.Plane(ByteBuffer.wrap(byteArrayOf(128.toByte(),0)),2,2),FrameTransformer.Plane(ByteBuffer.wrap(byteArrayOf(128.toByte(),0)),2,2))
 @Test fun paddedRowsAndChromaStride(){val r=FrameTransformer.rgb(2,2,planes(),0);assertEquals(12,r.bytes.size);assertEquals(0,r.bytes[0].toInt() and 255);assertEquals(255,r.bytes[9].toInt() and 255);for(i in 0..3){assertEquals(r.bytes[i*3],r.bytes[i*3+1]);assertEquals(r.bytes[i*3],r.bytes[i*3+2])}}
 @Test fun rotationsKeepNonMirroredPixels(){val base=FrameTransformer.rgb(2,2,planes(),0);for((rotation,indices) in listOf(90 to listOf(2,0,3,1),180 to listOf(3,2,1,0),270 to listOf(1,3,0,2))){val actual=FrameTransformer.rgb(2,2,planes(),rotation);for(i in 0..3)assertEquals(base.bytes[indices[i]*3],actual.bytes[i*3])}}
 @Test(expected=IllegalArgumentException::class) fun invalidRotation(){FrameTransformer.rgb(2,2,planes(),45)}
 @Test fun redChromaOrder(){val p=listOf(FrameTransformer.Plane(ByteBuffer.wrap(byteArrayOf(81,81,81,81)),2,1),FrameTransformer.Plane(ByteBuffer.wrap(byteArrayOf(90)),1,1),FrameTransformer.Plane(ByteBuffer.wrap(byteArrayOf(240.toByte())),1,1));val r=FrameTransformer.rgb(2,2,p,0);assertTrue((r.bytes[0].toInt() and 255)>=250);assertTrue((r.bytes[1].toInt() and 255)<=2);assertTrue((r.bytes[2].toInt() and 255)<=2)}
 @Test fun positionsRespected(){val shifted=planes().map{p->val b=ByteBuffer.allocate(p.data.remaining()+1);b.put(99);b.put(p.data.duplicate());b.position(1);FrameTransformer.Plane(b,p.row,p.pixel)};assertArrayEquals(FrameTransformer.rgb(2,2,planes(),0).bytes,FrameTransformer.rgb(2,2,shifted,0).bytes)}
}
