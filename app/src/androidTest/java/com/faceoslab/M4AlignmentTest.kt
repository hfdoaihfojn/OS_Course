package com.faceoslab
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.identity.*
import com.faceoslab.core.inference.ModelPreprocessing.Rgb
import org.junit.Test
import org.junit.Assert.*
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/** Synthetic fixture only. Does not open camera or identity repository. */
class M4AlignmentTest {
 @Test fun alignmentThroughRealEmbedder(){
  val inst=InstrumentationRegistry.getInstrumentation()
  fun read(name:String)=inst.context.assets.open("m4alignment/$name").use{it.readBytes()}
  val image=Rgb(160,128,read("source.rgb"));val original=image.bytes.copyOf()
  val rows=read("reference.txt").toString(Charsets.UTF_8).trim().lines()
  val report=JSONArray()
  Embedder(inst.targetContext).use{model->rows.forEachIndexed{i,line->
   val numbers=line.split(" ").map{it.toDouble()};val points=FloatArray(10){numbers[it].toFloat()};val saved=points.copyOf()
   val transform=FaceAlignment.fit(points)
   transform.matrix().forEachIndexed{j,value->assertEquals(numbers[10+j],value,0.0001)}
   val warp=FaceAlignment.warp(image,transform);val reference=read("warp-$i.rgb")
   val pixelError=warp.bytes.indices.maxOf{k->kotlin.math.abs((warp.bytes[k].toInt() and 255)-(reference[k].toInt() and 255))}
   assertTrue("pixel error $pixelError",pixelError<=8)
   if(i==0 || i==3)assertEquals(0,pixelError)
   val embedding=model.extract(image,points)
   assertEquals(512,embedding.size);assertTrue(embedding.all{it.isFinite()})
   assertArrayEquals(saved,points,0f);assertArrayEquals(original,image.bytes)
   File(inst.targetContext.filesDir,"m4-alignment-$i.rgb").writeBytes(warp.bytes)
   report.put(JSONObject().put("index",i).put("pixel_max_error",pixelError).put("embedding",JSONArray(embedding.toList())))
  }}
  File(inst.targetContext.filesDir,"m4-alignment.json").writeText(JSONObject().put("synthetic_only",true).put("cases",report).toString(2))
 }
}
