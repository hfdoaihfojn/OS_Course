package com.faceoslab
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.identity.*
import com.faceoslab.core.inference.ModelPreprocessing.Rgb
import org.json.JSONObject
import org.junit.Test
import org.junit.Assert.*
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.io.File
import kotlin.math.abs
class M4ModelTest {
 @Test fun businessAdaptersAgainstM2Golden(){
  val inst=InstrumentationRegistry.getInstrumentation();val assets=inst.context.assets
  fun read(name:String)=assets.open("m2/$name").use{it.readBytes()}
  fun floats(data:ByteArray)=ByteBuffer.wrap(data).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer().let{b->FloatArray(b.remaining()).also{b.get(it)}}
  val suite=JSONObject(read("suite.json").toString(Charsets.UTF_8));val cases=suite.getJSONArray("cases");val records=org.json.JSONArray()
  Embedder(inst.targetContext).use{edge->PadClassifier(inst.targetContext).use{pad->
   for(i in 0 until cases.length()){
    val c=cases.getJSONObject(i);val id=c.getString("model");if(!c.has("image_file") || id !in listOf("edgeface_xxs","minifas_v2"))continue
    val image=Rgb(c.getInt("width"),c.getInt("height"),read(c.getString("image_file")))
    val actual=if(id=="edgeface_xxs")edge.rawAligned(image) else pad.logits(image,c.getJSONArray("bbox").let{a->IntArray(4){a.getInt(it)}})
    val expected=floats(read(c.getJSONArray("outputs").getJSONObject(0).getString("file")));assertEquals(expected.size,actual.size)
    var maximum=0.0;for(j in actual.indices){val delta=abs(actual[j].toDouble()-expected[j]);maximum=maxOf(maximum,delta);assertTrue(delta<=suite.getDouble("atol")+suite.getDouble("rtol")*abs(expected[j]))}
    records.put(JSONObject().put("model",id).put("case_index",i).put("max_abs",maximum).put("pass",true))
   }
  }}
  assertEquals(3,records.length());File(inst.targetContext.filesDir,"m4-model-report.json").writeText(JSONObject().put("synthetic_only",true).put("cases",records).toString(2))
 }
}
