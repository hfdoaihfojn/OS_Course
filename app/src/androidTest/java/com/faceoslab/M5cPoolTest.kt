package com.faceoslab
import android.content.Intent
import android.os.*
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.ipc.*
import org.junit.Assert.*
import org.junit.Test
import org.json.*
import java.io.File
import java.security.MessageDigest
import java.util.UUID
import java.util.concurrent.*

class M5cPoolTest {
 private val ctx get()=InstrumentationRegistry.getInstrumentation().targetContext
 private fun waitFor(check:()->Boolean){val until=System.nanoTime()+TimeUnit.SECONDS.toNanos(10);while(System.nanoTime()<until){if(check())return;Thread.sleep(10)};assertTrue("condition timeout",check())}
 private fun save(name:String,rows:List<Map<String,Any>>){val array=JSONArray();rows.forEach{array.put(JSONObject(it))};File(ctx.filesDir,"m5c-$name.json").writeText(array.toString())}
 @Test fun boundedK1ThenK2RealProcessesAndIsolatedPayloads(){
  for(k in 1..2){
   val rows=CopyOnWriteArrayList<Map<String,Any>>();val g=PoolGateway(ctx,k,2,rows::add);val expected=mutableMapOf<Long,String>()
   try{
    g.delayMs=100;g.bind();waitFor{g.isReady()}
    for(i in 0..39){val data=ByteArray(1024+i){((it*17+i)%256).toByte()};val hash=MessageDigest.getInstance("SHA-256").digest(data).joinToString(""){"%02x".format(it)};val id=g.offer(data)!!;expected[id]=hash;data.fill(0);if(i<k)Thread.sleep(30)}
    waitFor{g.snapshot().queued==0 && g.snapshot().physical==0}
    val results=rows.filter{it["state"]=="REMOTE_RESULT"};assertTrue(results.isNotEmpty())
    results.forEach{r->assertEquals(expected[(r["request"] as Number).toLong()],r["digest"]);assertNotEquals(android.os.Process.myPid(),r["remote_pid"])}
    assertTrue(rows.any{it["state"]=="DROPPED_QUEUED"})
    val dispatch=rows.filter{it["state"]=="DISPATCH"};assertEquals(k,dispatch.maxOf{(it["physical"] as Number).toInt()})
    val runs=rows.filter{it["state"]=="REMOTE_RUN_START"};val accepted=rows.filter{it["state"]=="REMOTE_ACCEPTED"}
    runs.forEach{r->assertNotEquals(accepted.first{it["request"]==r["request"]}["remote_tid"],r["remote_tid"])}
    assertEquals(k,g.snapshot().logicalFree);assertEquals(k,g.snapshot().physicalFree)
   }finally{g.close();waitFor{rows.any{it["state"]=="UNBOUND"}};assertEquals(0,g.localMappings());save("k$k",rows)}
  }
 }
 @Test fun timeoutAndMissingAckHoldPhysicalSlotsUntilClosed(){
  val rows=CopyOnWriteArrayList<Map<String,Any>>();val g=PoolGateway(ctx,1,1,rows::add)
  try{
   g.delayMs=300;g.timeoutMs=30;g.dropReleaseForTest=true;g.bind();waitFor{g.isReady()}
   g.offer(byteArrayOf(1,2,3));waitFor{rows.any{it["state"]=="TIMEOUT"}}
   assertEquals(1,g.snapshot().logicalFree);assertEquals(0,g.snapshot().physicalFree);assertEquals(1,g.localMappings())
   g.offer(byteArrayOf(4));waitFor{rows.any{it["state"]=="REMOTE_RELEASED"}};Thread.sleep(50)
   assertEquals(1,rows.count{it["state"]=="SENT"});assertEquals(0,g.snapshot().physicalFree)
  }finally{g.close();waitFor{rows.any{it["state"]=="UNBOUND"}};assertEquals(1,g.snapshot().physicalFree);assertEquals(0,g.localMappings());save("missing-ack",rows)}
 }
 @Test fun concurrentCloseWhileBothConsumersRead(){
  val rows=CopyOnWriteArrayList<Map<String,Any>>();val g=PoolGateway(ctx,2,2,rows::add)
  try{
   g.delayMs=300;g.bind();waitFor{g.isReady()};repeat(2){g.offer(ByteArray(128){it.toByte()})}
   waitFor{rows.count{it["state"]=="REMOTE_RUN_START"}==2}
   val threads=(1..4).map{Thread{g.close()}.apply{start()}};threads.forEach{it.join()}
   waitFor{rows.any{it["state"]=="UNBOUND"}};assertEquals(2,g.snapshot().logicalFree);assertEquals(2,g.snapshot().physicalFree);assertEquals(0,g.localMappings())
   assertEquals(2,rows.count{it["state"]=="CANCELLED_CLOSE"});assertEquals(2,rows.count{it["state"]=="PHYSICAL_RELEASED"})
  }finally{g.close();save("close-race",rows)}
 }
 @Test fun localServiceExecutorRejectionReleasesAndNextRequestRuns(){
  val rows=CopyOnWriteArrayList<Map<String,Any>>();val service=PoolService();val control=ISlotControl.Stub.asInterface(service.onBind(Intent()));val session=UUID.randomUUID().toString();val memory=SharedMemory.create("m5c-reject",128)
  val cb=object:ISlotCallback.Stub(){override fun event(s:String?,id:Long,slot:Int,g:Long,state:String?,d:String?,sent:Long,time:Long,pid:Int,tid:Int,maps:Int,fd:Int){rows.add(mapOf("state" to state!!,"request" to id,"slot" to slot,"generation" to g,"ns" to time,"pid" to pid,"tid" to tid,"mappings" to maps))}}
  try{
   control.hello(PoolService.VERSION,session,cb);control.registerSlot(session,1,1,memory,128)
   service.executeOverride={throw RejectedExecutionException("injected")};control.readSlot(session,1,1,1,"BYTES",3,1,3,0,1)
   assertEquals(1,rows.count{it["state"]=="FAILED_EXECUTOR"});assertEquals(1,rows.count{it["state"]=="RELEASED"})
   service.executeOverride=null;control.readSlot(session,2,1,1,"BYTES",3,1,3,0,2);waitFor{rows.any{it["state"]=="RESULT"}}
   control.unregisterSlot(session,1,1);waitFor{rows.any{it["state"]=="CLOSED"}}
  }finally{service.onDestroy();memory.close();save("executor-local",rows)}
 }
}
