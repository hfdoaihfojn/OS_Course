package com.faceoslab

import android.os.Debug
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.ipc.*
import com.faceoslab.core.inference.ModelPreprocessing.Rgb
import org.junit.Assert.*
import org.junit.Test
import org.json.*
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.TimeUnit
import kotlin.math.abs

class RgbModelIpcTest {
 private fun waitFor(label:String, predicate:()->Boolean){
  val deadline=System.nanoTime()+TimeUnit.SECONDS.toNanos(45)
  while(!predicate() && System.nanoTime()<deadline)Thread.sleep(10)
  assertTrue(label,predicate())
 }
 private fun forEachImage(action:(Rgb,JSONObject?)->Unit){
  val inst=InstrumentationRegistry.getInstrumentation()
  val ctx=inst.targetContext
  fun read(name:String)=inst.context.assets.open("m2/$name").use{it.readBytes()}
  val suite=JSONObject(read("suite.json").toString(Charsets.UTF_8))
  val cases=suite.getJSONArray("cases")
    val models=listOf("scrfd_500m_kps","edgeface_xxs","minifas_v2")
    for(id in models){
     val c=(0 until cases.length()).map{cases.getJSONObject(it)}.first{it.getString("model")==id && it.has("image_file") && (id!="minifas_v2" || it.getJSONArray("bbox").getInt(0)==120)}
     action(Rgb(c.getInt("width"),c.getInt("height"),read(c.getString("image_file"))),c)
    }
    action(Rgb(720,1280,ByteArray(RgbSlot.CAPACITY){(it*13).toByte()}),null)
 }
 @Test fun localReferences(){
  val inst=InstrumentationRegistry.getInstrumentation();val ctx=inst.targetContext
  fun read(name:String)=inst.context.assets.open("m2/$name").use{it.readBytes()}
  val suite=JSONObject(read("suite.json").toString(Charsets.UTF_8));val reports=JSONArray()
  RgbProbeEngine(ctx).use{model->forEachImage{image,reference->
   val actual=model.run(image);assertEquals(11,actual.tensors.size)
   val item=JSONObject().put("local",JSONObject(actual.signature()))
     if(reference!=null){
      val outputs=reference.getJSONArray("outputs");var maximum=0.0
      for(i in 0 until outputs.length()){
       val out=outputs.getJSONObject(i);val name=reference.getString("model")+"/"+out.getString("name")
       val tensor=actual.tensors.getValue(name);val shape=out.getJSONArray("shape")
       assertArrayEquals(LongArray(shape.length()){shape.getLong(it)},tensor.shape)
       val ref=ByteBuffer.wrap(read(out.getString("file"))).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer()
       assertEquals(tensor.values.size,ref.remaining())
       for(v in tensor.values){val target=ref.get().toDouble();val delta=abs(v-target);maximum=maxOf(delta,maximum);assertTrue(name,delta<=suite.getDouble("atol")+suite.getDouble("rtol")*abs(target))}
      }
      item.put("golden",reference.getString("id")).put("max_abs",maximum)
     }
   reports.put(item)
  }}
  File(ctx.filesDir,"m5c-rgb-local.json").writeText(reports.toString())
 }
 @Test fun compareNamedOutputsAcrossProcessesAndM2Reference() = compareAcrossProcesses(1)
 @Test fun twoSlotsOneConsumer() = compareAcrossProcesses(2)
 private fun compareAcrossProcesses(k:Int){
  val ctx=InstrumentationRegistry.getInstrumentation().targetContext
  val saved=JSONArray(File(ctx.filesDir,"m5c-rgb-local.json").readText())
  assertEquals(4,saved.length())
  val events=CopyOnWriteArrayList<Map<String,Any>>()
  val gateway=PoolGateway.rgbVerification(ctx,events::add,k)
  val reports=JSONArray()
  val resources=JSONArray()
  fun sample(stage:String){resources.put(JSONObject().put("stage",stage).put("pss_kib",Debug.getPss()).put("native_bytes",Debug.getNativeHeapAllocatedSize()).put("fds",File("/proc/self/fd").list()?.size).put("threads",File("/proc/self/task").list()?.size))}
  gateway.timeoutMs=45000
  fun seen(state:String,id:Long)=events.any{it["state"]==state && it["request"]==id}
  sample("before_bind")
  val foreground=androidx.test.core.app.ActivityScenario.launch(com.faceoslab.ipc.IpcTestActivity::class.java)
  foreground.onActivity{it.window.addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)}
  gateway.bind()
  try{
   waitFor("RGB READY"){gateway.isReady()}
   val servicePid=events.first{it["state"]=="REMOTE_READY"}["remote_pid"]
   assertNotEquals(android.os.Process.myPid(),servicePid)
   run {
    fun compare(image:Rgb,reference:JSONObject?){
     val id=gateway.offerRgb(image.bytes,image.width,image.height)!!
     waitFor("request $id completed"){seen("PHYSICAL_RELEASED",id)}
     val row=events.single{it["state"]=="REMOTE_RESULT" && it["request"]==id}
     assertEquals(servicePid,row["remote_pid"]);assertTrue(seen("RESULT",id))
     val remote=JSONObject(row["digest"] as String)
     val item=saved.getJSONObject(reports.length());val expected=item.getJSONObject("local")
     assertEquals(expected.keys().asSequence().toSet(),remote.keys().asSequence().toSet())
     assertEquals(12,expected.length())
     expected.keys().forEach{name->assertEquals(name,expected.get(name),remote.get(name))}
     item.put("id",id).put("w",image.width).put("h",image.height).put("remote",remote)
     if(reference!=null)assertEquals(reference.getString("id"),item.getString("golden"))
     reports.put(item);sample("request_$id")
    }
    forEachImage(::compare)
    val frame=ByteArray(320*240*3){(it*7).toByte()}
    if(k==2){
     val pending=mutableListOf<Pair<Long,JSONObject>>()
     forEachImage{image,_->if(pending.size<2){
      val expected=saved.getJSONObject(pending.size).getJSONObject("local")
      pending.add(gateway.offerRgb(image.bytes,image.width,image.height)!! to expected)
     }}
     for((id,expected) in pending){
      waitFor("pair physical release"){seen("PHYSICAL_RELEASED",id)}
      val signature=JSONObject(events.single{it["state"]=="REMOTE_RESULT" && it["request"]==id}["digest"] as String)
      assertEquals(expected.keys().asSequence().toSet(),signature.keys().asSequence().toSet())
      expected.keys().forEach{name->assertEquals(expected.get(name),signature.get(name))}
     }
     val pairSlots=events.filter{it["state"]=="SENT" && it["request"] in pending.map{pair->pair.first}}.map{it["slot"]}.toSet()
     assertEquals(2,pairSlots.size)
    }
    val first=gateway.offerRgb(frame,320,240)!!;val last=first+8
    repeat(8){gateway.offerRgb(frame,320,240)}
    waitFor("burst drain"){seen("PHYSICAL_RELEASED",last)}
    assertTrue(events.any{it["state"]=="DROPPED_QUEUED"})
    assertFalse(events.any{it["state"] in setOf("FAILED_RUN","TIMEOUT","FAILED_NO_RESULT")})
    sample("burst_drained")
   }
  } finally {
   gateway.close()
   try{waitFor("UNBOUND"){events.any{it["state"]=="UNBOUND"}};sample("closed")}
   finally{foreground.close();File(ctx.filesDir,"m5c-rgb-k${k}.json").writeText(JSONObject().put("cases",reports).put("resources",resources).put("events",JSONArray(events.map{JSONObject(it)})).toString())}
  }
  assertEquals(k,gateway.snapshot().physicalFree);assertEquals(k,gateway.snapshot().logicalFree);assertEquals(0,gateway.localMappings())
 }
 @Test fun twoSlotsTimeoutCancelAndMissingRelease(){
  val ctx=InstrumentationRegistry.getInstrumentation().targetContext
  val events=CopyOnWriteArrayList<Map<String,Any>>()
  val gateway=PoolGateway.rgbVerification(ctx,events::add,2)
  val page=androidx.test.core.app.ActivityScenario.launch(com.faceoslab.ipc.IpcTestActivity::class.java)
  try{
   gateway.delayMs=500
   gateway.timeoutMs=200
   gateway.dropReleaseForTest=true
   gateway.bind()
   waitFor("two registrations"){gateway.isReady()}
   val data=ByteArray(112*112*3)
   val first=gateway.offerRgb(data,112,112)!!
   gateway.offerRgb(data,112,112)
   waitFor("both dispatched"){events.count{it["state"]=="SENT"}==2}
   gateway.cancel(first)
   waitFor("other timeout"){events.any{it["state"]=="TIMEOUT"}}
   assertTrue(events.any{it["request"]==first && it["state"]=="CANCELLED"})
   gateway.offerRgb(data,112,112)
   waitFor("first reader completed"){events.any{it["state"]=="REMOTE_RELEASED"}}
   assertEquals(2,gateway.snapshot().logicalFree)
   assertEquals(0,gateway.snapshot().physicalFree)
   assertEquals(2,events.count{it["state"]=="SENT"})
  }finally{
   gateway.close()
   try{waitFor("close proof"){events.any{it["state"]=="UNBOUND"}}}
   finally{File(ctx.filesDir,"m5c-rgb-k2-fault.json").writeText(JSONArray(events.map{JSONObject(it)}).toString());page.close()}
  }
  assertEquals(0,gateway.localMappings())
  assertEquals(2,gateway.snapshot().physicalFree)
  assertEquals(1,events.filter{it["state"]=="REMOTE_RUN_START"}.map{it["remote_tid"]}.toSet().size)
 }

}
