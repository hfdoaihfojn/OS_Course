package com.faceoslab
import android.content.*
import android.os.*
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.ipc.*
import org.junit.Assert.*
import org.junit.Test
import java.util.UUID
import java.util.concurrent.*
import java.io.File
import org.json.*

class M5bCleanupTest {
 private val ctx get()=InstrumentationRegistry.getInstrumentation().targetContext
 private class Events {
  val rows=CopyOnWriteArrayList<SlotEvent>();val q=LinkedBlockingQueue<SlotEvent>()
  fun add(e:SlotEvent){rows.add(e);q.add(e)}
  fun await(name:String):SlotEvent{val end=System.nanoTime()+TimeUnit.SECONDS.toNanos(8);while(System.nanoTime()<end){val e=q.poll(100,TimeUnit.MILLISECONDS)?:continue;if(e.state==name)return e};throw AssertionError("missing $name: "+rows.map{it.state})}
 }
 private fun save(name:String,e:Events){val a=JSONArray();e.rows.forEach{x->a.put(JSONObject().put("session",x.session).put("request",x.requestId).put("generation",x.generation).put("state",x.state).put("detail",x.digest).put("event_ns",x.eventNs).put("pid",x.pid).put("tid",x.tid).put("mappings",x.mappings))};File(ctx.filesDir,"m5b-cleanup-$name.json").writeText(a.toString())}
 private fun blocked(action:()->Unit){try{action();fail("must remain unavailable")}catch(_:IllegalStateException){}}
 @Test fun realRejectedDescriptorCleanupThenRegister(){
  val e=Events();val c=SharedSlotClient(ctx,e::add);c.bind();e.await("READY")
  try{
   c.declaredCapacityForTest=129;c.register(128);val rejected=e.await("REGISTER_REJECTED_RELEASED")
   assertEquals(0,rejected.mappings);assertNotEquals(android.os.Process.myPid(),rejected.pid);assertEquals("READY",c.state());assertEquals(0,c.localMappings());assertEquals(0,c.localDescriptors())
   c.declaredCapacityForTest=null;c.register(128);val accepted=e.await("REGISTERED");assertTrue(accepted.generation>rejected.generation)
   c.submit(byteArrayOf(1,2,3));e.await("RESULT");e.await("RELEASED");c.closeSlot();e.await("CLOSED");assertEquals(0,c.localDescriptors())
  }finally{c.disconnect();e.await("UNBOUND");save("rejected",e)}
 }
 @Test fun realClosedButLocalCleanupFailuresStayUnavailable(){
  val e=Events();val c=SharedSlotClient(ctx,e::add);c.bind();e.await("READY")
  try{
   for(stage in listOf("UNMAP","CLOSE_FD")){
    c.register(128);e.await("REGISTERED");c.cleanupCheckpoint={if(it==stage)throw IllegalStateException("injected $stage")}
    c.closeSlot();val failed=e.await("LOCAL_CLEANUP_FAILED");e.await("CLOSED")
    assertTrue(failed.digest.contains(stage));assertEquals("LOCAL_CLEANUP_FAILED",c.state());assertEquals(if(stage=="UNMAP")1 else 0,c.localMappings());assertEquals(1,c.localDescriptors())
    blocked{c.submit(byteArrayOf(1))};blocked{c.register(128)}
    c.cleanupCheckpoint=null;c.retryConfirmedCleanup();e.await("LOCAL_RELEASED");assertEquals(0,c.localDescriptors());assertEquals("READY",c.state())
   }
  }finally{c.cleanupCheckpoint=null;if(c.state()=="LOCAL_CLEANUP_FAILED")c.retryConfirmedCleanup();c.disconnect();e.await("UNBOUND");save("local-failure",e)}
 }
 @Test fun unconfirmedAndOldProofCannotFreeNewSlot(){
  val e=Events();lateinit var cb:ISlotCallback;var sid="";var gen=0L
  fun event(name:String,g:Long=gen,maps:Int=0){cb.event(sid,0,1,g,name,"",0,SystemClock.elapsedRealtimeNanos(),android.os.Process.myPid(),android.os.Process.myTid(),maps,-1)}
  val remote=object:ISlotControl.Stub(){
   override fun hello(v:Int,s:String?,callback:ISlotCallback?){sid=s!!;cb=callback!!;event("READY",0)}
   override fun registerSlot(s:String?,slot:Int,g:Long,m:SharedMemory?,cap:Int){gen=g;event(if(g==1L)"REGISTER_REJECTED_UNCONFIRMED" else "REGISTERED")}
   override fun readSlot(s:String?,id:Long,slot:Int,g:Long,f:String?,w:Int,h:Int,len:Int,d:Int,sent:Long){}
   override fun unregisterSlot(s:String?,slot:Int,g:Long){event("CLOSED",g)}
  }
  val fake=object:ContextWrapper(ctx){override fun getApplicationContext():Context=this;override fun bindService(i:Intent,c:ServiceConnection,flags:Int):Boolean{c.onServiceConnected(ComponentName(this,SharedSlotService::class.java),remote);return true};override fun unbindService(c:ServiceConnection){}}
  val c=SharedSlotClient(fake,e::add)
  try{
   c.bind();e.await("READY");c.register(128);e.await("REGISTER_REJECTED_UNCONFIRMED");assertEquals("QUARANTINED",c.state());assertEquals(1,c.localMappings());blocked{c.register(128)}
   event("REGISTER_REJECTED_RELEASED",2);event("REGISTER_REJECTED_RELEASED",1,1);assertEquals(1,c.localMappings());blocked{c.retryConfirmedCleanup()}
   event("REGISTER_REJECTED_RELEASED",1);e.await("REGISTER_REJECTED_RELEASED");assertEquals(0,c.localMappings())
   c.register(128);e.await("REGISTERED");event("REGISTER_REJECTED_RELEASED",1);event("REGISTER_REJECTED_RELEASED",2);assertEquals("FREE",c.state());assertEquals(1,c.localMappings())
   c.closeSlot();e.await("CLOSED")
  }finally{c.disconnect();save("proof-filter",e)}
 }
 @Test fun serviceFailedRejectCloseDoesNotClaimRelease(){
  val e=Events();val service=SharedSlotService();val remote=ISlotControl.Stub.asInterface(service.onBind(Intent()));val sid=UUID.randomUUID().toString()
  val cb=object:ISlotCallback.Stub(){override fun event(s:String?,id:Long,slot:Int,g:Long,name:String?,d:String?,sent:Long,time:Long,pid:Int,tid:Int,maps:Int,fd:Int){e.add(SlotEvent(s!!,id,g,name!!,d?:"",sent,time,pid,tid,maps,fd))}}
  val m=SharedMemory.create("faceos-reject-injection",128)
  try{
   remote.hello(SlotContract.VERSION,sid,cb);e.await("READY");service.rejectCloseOverride={throw IllegalStateException("injected descriptor close")}
   remote.registerSlot(sid,1,1,m,129);e.await("REGISTER_REJECTED_UNCONFIRMED");assertFalse(e.rows.any{it.state=="REGISTER_REJECTED_RELEASED"});assertEquals(128,m.size)
   service.rejectCloseOverride=null;remote.unregisterSlot(sid,1,1);e.await("CLOSED")
  }finally{service.rejectCloseOverride=null;service.onDestroy();m.close();save("service-failure",e)}
 }
 @Test fun nonFreshCloseFailureRetainsReferenceWithoutFalseProof(){
  val e=Events();val service=SharedSlotService();val remote=ISlotControl.Stub.asInterface(service.onBind(Intent()));val sid=UUID.randomUUID().toString()
  val cb=object:ISlotCallback.Stub(){override fun event(s:String?,id:Long,slot:Int,g:Long,name:String?,d:String?,sent:Long,time:Long,pid:Int,tid:Int,maps:Int,fd:Int){e.add(SlotEvent(s!!,id,g,name!!,d?:"",sent,time,pid,tid,maps,fd))}}
  val active=SharedMemory.create("m5b-active",128);val rejected=SharedMemory.create("m5b-duplicate",128)
  try{
   remote.hello(SlotContract.VERSION,sid,cb);remote.registerSlot(sid,1,1,active,128);e.await("REGISTERED")
   service.rejectCloseOverride={throw IllegalStateException("nonfresh close failure")}
   remote.registerSlot(sid,1,1,rejected,128);e.await("REGISTER_REJECTED_UNCONFIRMED")
   assertEquals(1,service.retainedDescriptorCount());assertEquals(128,rejected.size)
   remote.unregisterSlot(sid,1,1);e.await("CLOSE_FAILED")
   assertFalse(e.rows.any{it.state=="CLOSED" || it.state=="REGISTER_REJECTED_RELEASED"})
   service.rejectCloseOverride=null;remote.unregisterSlot(sid,1,1);e.await("CLOSED");assertEquals(0,service.retainedDescriptorCount())
   val next=SharedMemory.create("m5b-next",128);remote.registerSlot(sid,1,2,next,128);e.await("REGISTERED");remote.unregisterSlot(sid,1,2);e.await("CLOSED")
  }finally{service.rejectCloseOverride=null;service.onDestroy();active.close();rejected.close();save("nonfresh",e)}
 }

}
