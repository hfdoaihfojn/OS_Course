package com.faceoslab.identity
import org.junit.Test
import org.junit.Assert.*
import com.faceoslab.core.inference.ModelPreprocessing.Rgb
import kotlin.math.abs
class IdentityCoreTest {
 private fun bytes(name:String)=javaClass.classLoader!!.getResourceAsStream("m4/$name")!!.use{it.readBytes()}
 private fun vector(i:Int)=FloatArray(512){if(it==i)1f else 0f}
 @Test fun officialReferenceMatricesAndWarp(){
  val image=Rgb(160,128,bytes("source.rgb"))
  bytes("reference.txt").toString(Charsets.UTF_8).trim().lines().forEachIndexed{index,line->
   val row=line.split(" ").map{it.toDouble()};val input=FloatArray(10){row[it].toFloat()};val original=input.copyOf();val t=FaceAlignment.fit(input)
   assertArrayEquals(original,input,0f);assertArrayEquals(row.drop(10).toDoubleArray(),t.matrix(),.0001)
   val expected=bytes("warp-$index.rgb");val actual=FaceAlignment.warp(image,t).bytes
   val maximum=actual.indices.maxOf{abs((actual[it].toInt() and 255)-(expected[it].toInt() and 255))}
   println("official warp $index max pixel error=$maximum");assertTrue("warp $index max=$maximum",maximum<=8)
  }
 }
 @Test fun targetUnchanged(){val points=FaceAlignment.reference().map{it.toFloat()}.toFloatArray();val t=FaceAlignment.fit(points);assertEquals(1.0,t.a,1e-6);assertEquals(0.0,t.b,1e-6);assertTrue(t.rmse<1e-5)}
 @Test fun invalidAndMirroredRejected(){
  val mirror=FaceAlignment.reference().mapIndexed{i,v->(if(i%2==0)112-v else v).toFloat()}.toFloatArray()
  for(points in listOf(FloatArray(10),FloatArray(10){Float.NaN},mirror)){assertThrows(IllegalArgumentException::class.java){FaceAlignment.fit(points)}}
 }
 @Test fun identityWarp(){val image=Rgb(112,112,ByteArray(112*112*3){it.toByte()});assertArrayEquals(image.bytes,FaceAlignment.warp(image,FaceAlignment.Transform(1.0,0.0,0.0,0.0,0.0)).bytes)}
 @Test fun matchingRequiresPolicy(){assertEquals("UNCALIBRATED",IdentityMatching.match(vector(0),listOf(IdentityMatching.Candidate("a",listOf(vector(0)))),null).reason)}
 @Test fun knownUnknownAndAmbiguity(){val p=IdentityMatching.Policy(.8,.1,"synthetic-only");val a=IdentityMatching.Candidate("a",listOf(vector(0)))
  assertEquals("a",IdentityMatching.match(vector(0),listOf(a),p).id)
  assertEquals("UNKNOWN",IdentityMatching.match(vector(1),listOf(a),p).reason)
  assertEquals("AMBIGUOUS",IdentityMatching.match(vector(0),listOf(a,IdentityMatching.Candidate("b",listOf(vector(0)))),p).reason)
  assertEquals("EMPTY",IdentityMatching.match(vector(0),emptyList(),p).reason)
 }
 @Test fun normalizationAndInvalidInputs(){assertEquals(1.0,IdentityMatching.cosine(vector(0),FloatArray(512){if(it==0)20f else 0f}),1e-6);assertThrows(IllegalArgumentException::class.java){IdentityMatching.normalize(FloatArray(512))};assertThrows(IllegalArgumentException::class.java){IdentityMatching.normalize(floatArrayOf(1f))}}
}
