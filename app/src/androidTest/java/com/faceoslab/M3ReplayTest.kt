package com.faceoslab
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.camera.ScrfdPostprocessor
import com.faceoslab.core.inference.CpuModel
import org.junit.Test
import org.junit.Assert.*
import org.json.JSONObject
import java.nio.ByteBuffer
import java.nio.ByteOrder
class M3ReplayTest {
 @Test fun savedScrfdArraysDecodeOnAndroid(){
  val assets=InstrumentationRegistry.getInstrumentation().context.assets
  fun bytes(name:String)=assets.open("m2/$name").use{it.readBytes()}
  val suite=JSONObject(bytes("suite.json").toString(Charsets.UTF_8));val cases=suite.getJSONArray("cases");var count=0
  for(i in 0 until cases.length()){val case=cases.getJSONObject(i);if(case.getString("model")!="scrfd_500m_kps")continue
   val outputs=case.getJSONArray("outputs");val names=List(outputs.length()){outputs.getJSONObject(it).getString("name")}
   val raw=names.indices.associate{j->val o=outputs.getJSONObject(j);val b=ByteBuffer.wrap(bytes(o.getString("file"))).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer();val v=FloatArray(b.remaining());b.get(v);val shape=o.getJSONArray("shape");names[j] to CpuModel.Output(LongArray(shape.length()){shape.getLong(it)},v)}
   assertTrue(ScrfdPostprocessor.decode(raw,names,640,640).isEmpty());count++
  };assertEquals(3,count)
 }
}
