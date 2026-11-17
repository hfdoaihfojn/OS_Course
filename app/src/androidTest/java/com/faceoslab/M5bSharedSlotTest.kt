package com.faceoslab
import android.content.*
import android.os.*
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.ipc.*
import org.junit.Assert.*
import org.junit.Test
import java.util.concurrent.*
import java.security.MessageDigest
import java.io.File
import org.json.*
import java.util.UUID

class M5bSharedSlotTest {
 private val ctx get()=InstrumentationRegistry.getInstrumentation().targetContext
 private class Events {
  val all=CopyOnWriteArrayList<SlotEvent>();val q=LinkedBlockingQueue<SlotEvent>()
  fun add(e:SlotEvent){all.add(e);q.add(e)}
  fun await(name:String,id:Long?=null):SlotEvent{val end=System.nanoTime()+TimeUnit.SECONDS.toNanos(10);while(System.nanoTime()<end){val e=q.poll(100,TimeUnit.MILLISECONDS)?:continue;if(e.state==name && (id==null||id==e.requestId))return e};throw AssertionError("missing $name/$id: "+all.map{it.state})}
 }
 private fun save(name:String,e:Events){val a=JSONArray();e.all.forEach{x->a.put(JSONObject().put("session",x.session).put("request",x.requestId).put("generation",x.generation).put("state",x.state).put("digest",x.digest).put("sent_ns",x.sentNs).put("event_ns",x.eventNs).put("received_ns",x.receivedNs).put("pid",x.pid).put("tid",x.tid).put("mappings",x.mappings).put("fd_count",x.fdCount))};File(ctx.filesDir,"m5b-$name.json").writeText(a.toString())}
 private fun hash(b:ByteArray)=MessageDigest.getInstance("SHA-256").digest(b).joinToString(""){"%02x".format(it)}
 private fun blocked(action:()->Unit){try{action();fail("must block write") }catch(_:IllegalStateException){}}
 @Test fun byteImageTensorRepeatedCloseAndRegister(){
  val e=Events();val c=SharedSlotClient(ctx,e::add);c.bind();val ready=e.await("READY");assertNotEquals(android.os.Process.myPid(),ready.pid)
  try{
   repeat(20){cycle->
    c.register();e.await("REGISTERED")
    for((format,w,h) in listOf(Triple("BYTES",1,1),Triple("GRAY8",31,17),Triple("F32",16,8),Triple("BYTES",65536,1))){
     val bytes=ByteArray(w*h*if(format=="F32")4 else 1){((it*17+cycle)and 255).toByte()}
     val id=c.submit(bytes,format,w,h);val accepted=e.await("ACCEPTED",id);val reading=e.await("READING",id);val result=e.await("RESULT",id);val released=e.await("RELEASED",id)
     assertEquals(hash(bytes),result.digest);assertEquals(ready.pid,result.pid);assertNotEquals(result.pid,reading.tid);assertNotEquals(accepted.tid,reading.tid)
     assertEquals(e.all.last{it.requestId==id&&it.state=="SENT"}.sentNs,accepted.sentNs)
     assertTrue(result.eventNs<=released.eventNs);assertEquals("FREE",c.state())
    }
    c.closeSlot();val closed=e.await("CLOSED");assertEquals(0,closed.mappings);assertEquals(0,c.localMappings())
   }
   val samples=e.all.filter{it.state=="CLOSED"}.map{it.fdCount};assertTrue(samples.all{it>=0});assertTrue(samples.last()<=samples.first()+2)
  }finally{c.disconnect();e.await("UNBOUND");save("roundtrip",e)}
 }
 @Test fun timeoutAndMissingReleaseNeverPermitReuse(){
  val e=Events();val c=SharedSlotClient(ctx,e::add);c.bind();e.await("READY")
  try{
   c.register();e.await("REGISTERED");val id=c.submit(ByteArray(1024){7},delayMs=500,timeoutMs=40)
   e.await("READING",id);val timeout=e.await("TIMEOUT",id);blocked{c.submit(byteArrayOf(2))};assertEquals(1,c.localMappings())
   c.closeSlot();val released=e.await("RELEASED",id);val closed=e.await("CLOSED");assertTrue(timeout.eventNs<released.eventNs);assertTrue(released.eventNs<=closed.eventNs);assertEquals(0,c.localMappings())
   c.register();e.await("REGISTERED");c.dropReleaseForTest=true
   val second=c.submit(byteArrayOf(3),timeoutMs=40);e.await("RESULT",second);e.await("TIMEOUT",second);blocked{c.submit(byteArrayOf(4))};assertEquals(1,c.localMappings())
   // Explicit CLOSED proves no reader/mapping remains even when RELEASED was dropped.
   c.closeSlot();e.await("CLOSED");assertEquals(0,c.localMappings())
  }finally{c.disconnect();e.await("UNBOUND");save("timeout",e)}
 }
 @Test fun logicalCancelRetainsPhysicalBufferUntilCloseAck(){
  val e=Events();val c=SharedSlotClient(ctx,e::add);c.bind();e.await("READY")
  try{
   c.register();e.await("REGISTERED");val id=c.submit(ByteArray(4096){11},delayMs=500);e.await("READING",id)
   c.cancel();val cancelled=e.await("CANCELLED_LOGICAL",id);blocked{c.submit(byteArrayOf(1))};assertEquals(1,c.localMappings())
   c.disconnect();val released=e.await("RELEASED",id);val closed=e.await("CLOSED");e.await("UNBOUND")
   assertTrue(cancelled.eventNs<released.eventNs);assertTrue(released.eventNs<=closed.eventNs);assertEquals(0,c.localMappings())
  }finally{save("cancel",e)}
 }
 @Test fun serviceRejectsStaleAndMalformedDescriptors(){
  val e=Events();val session=UUID.randomUUID().toString();val latch=CountDownLatch(1);var remote:ISlotControl?=null
  val cb=object:ISlotCallback.Stub(){override fun event(s:String?,id:Long,slot:Int,gen:Long,state:String?,digest:String?,sent:Long,time:Long,pid:Int,tid:Int,maps:Int,fd:Int){e.add(SlotEvent(s!!,id,gen,state!!,digest?:"",sent,time,pid,tid,maps,fd))}}
  val conn=object:ServiceConnection{override fun onServiceConnected(n:ComponentName,b:IBinder){remote=ISlotControl.Stub.asInterface(b);latch.countDown()};override fun onServiceDisconnected(n:ComponentName){}}
  assertTrue(ctx.bindService(Intent(ctx,SharedSlotService::class.java),conn,Context.BIND_AUTO_CREATE));assertTrue(latch.await(10,TimeUnit.SECONDS));val s=remote!!
  val m=SharedMemory.create("faceos-m5b-boundary",128);val map=m.mapReadWrite()
  try{
   s.hello(SlotContract.VERSION,session,cb);e.await("READY")
   s.registerSlot(session,1,1,m,129);e.await("REGISTER_REJECTED_RELEASED")
   s.registerSlot(session,1,2,m,128);e.await("REGISTERED")
   fun send(id:Long,gen:Long,fmt:String,w:Int,h:Int,len:Int,delay:Int=0){s.readSlot(session,id,1,gen,fmt,w,h,len,delay,SystemClock.elapsedRealtimeNanos())}
   send(1,99,"BYTES",1,1,1);e.await("STALE_SLOT",1)
   send(2,2,"F32",Int.MAX_VALUE,Int.MAX_VALUE,4);e.await("REJECTED",2);e.await("RELEASED",2)
   send(3,2,"RGB?",1,1,1);e.await("REJECTED",3);e.await("RELEASED",3)
   send(4,2,"BYTES",129,1,129);e.await("REJECTED",4);e.await("RELEASED",4)
   send(5,2,"BYTES",128,1,128,500);e.await("READING",5)
   send(6,2,"BYTES",1,1,1);e.await("NOT_ACCEPTED",6)
   s.unregisterSlot(session,1,2);e.await("RELEASED",5);e.await("CLOSED")
   assertFalse(e.all.any{it.requestId==6L&&it.state=="RELEASED"})
  }finally{SharedMemory.unmap(map);m.close();ctx.unbindService(conn);save("boundary",e)}
 }
}
