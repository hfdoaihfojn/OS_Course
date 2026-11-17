package com.faceoslab

import android.content.*
import android.os.*
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.ipc.*
import org.junit.Assert.*
import org.junit.Test
import org.json.*
import java.io.File
import java.util.concurrent.*
import java.util.concurrent.atomic.AtomicInteger

/** Controlled same-process callbacks, actual Android SharedMemory cleanup; not real Binder fault injection. */
class M5cCloseTest {
 private val ctx get()=InstrumentationRegistry.getInstrumentation().targetContext
 private fun waitFor(check:()->Boolean){val end=System.nanoTime()+TimeUnit.SECONDS.toNanos(8);while(System.nanoTime()<end){if(check())return;Thread.sleep(5)};assertTrue("condition timeout",check())}
 private fun save(name:String,rows:List<Map<String,Any>>){val a=JSONArray();rows.forEach{a.put(JSONObject(it))};File(ctx.filesDir,"m5c-close-$name.json").writeText(a.toString())}
 private inner class Fixture(val mode:String="ok") {
  val rows=CopyOnWriteArrayList<Map<String,Any>>()
  val registrations=CopyOnWriteArrayList<Int>();val unregisters=CopyOnWriteArrayList<Int>()
  val unbinds=AtomicInteger();lateinit var cb:ISlotCallback;var sid=""
  var releaseWithoutResult=false
  fun event(slot:Int,state:String,id:Long=0,g:Long=1,maps:Int=0){cb.event(sid,id,slot,g,state,"",0,SystemClock.elapsedRealtimeNanos(),android.os.Process.myPid(),android.os.Process.myTid(),maps,-1)}
  val remote=object:ISlotControl.Stub(){
   override fun hello(v:Int,s:String?,c:ISlotCallback?){sid=s!!;cb=c!!;event(0,"READY",g=0)}
   override fun registerSlot(s:String?,slot:Int,g:Long,m:SharedMemory?,cap:Int){registrations.add(slot)}
   override fun readSlot(s:String?,id:Long,slot:Int,g:Long,f:String?,w:Int,h:Int,len:Int,d:Int,sent:Long){if(releaseWithoutResult)event(slot,"RELEASED",id,g,1)}
   override fun unregisterSlot(s:String?,slot:Int,g:Long){unregisters.add(slot)}
  }
  val context=object:ContextWrapper(ctx){
   override fun getApplicationContext():Context=this
   override fun bindService(i:Intent,c:ServiceConnection,flags:Int):Boolean{
    if(mode=="false")return false
    if(mode=="throw")throw IllegalStateException("injected bind failure")
    c.onServiceConnected(ComponentName(this,PoolService::class.java),remote);return true
   }
   override fun unbindService(c:ServiceConnection){if(mode!="ok")throw AssertionError("illegal unbind after failed bind");unbinds.incrementAndGet()}
  }
  fun gateway(k:Int)=PoolGateway(context,k,2,rows::add)
 }
 @Test fun closeBeforeRegistrationRejectionK1AndPartiallyAcceptedK2(){
  val all=mutableListOf<Map<String,Any>>()
  for(k in 1..2){val f=Fixture();val g=f.gateway(k);g.bind();waitFor{f.registrations.size==k}
   if(k==2)f.event(1,"REGISTERED",maps=1)
   g.close();g.close();assertEquals(0,f.unbinds.get())
   f.event(k,"REGISTER_REJECTED_RELEASED")
   if(k==2){assertEquals(0,f.unbinds.get());assertEquals(listOf(1),f.unregisters.toList());f.event(1,"CLOSED")}
   waitFor{f.unbinds.get()==1};assertEquals(0,g.localMappings());assertEquals(0,g.localDescriptors());assertTrue(g.workersShutdown())
   g.close();assertEquals(1,f.unbinds.get());all.addAll(f.rows)
  };save("pending-registration",all)
 }
 @Test fun confirmedLocalCleanupFailureCanBeRetriedExplicitly(){
  val all=mutableListOf<Map<String,Any>>()
  for(proof in listOf("REGISTER_REJECTED_RELEASED","CLOSED"))for(stage in listOf("UNMAP","CLOSE_FD")){
   val f=Fixture();val g=f.gateway(1);g.bind();waitFor{f.registrations.size==1}
   if(proof=="CLOSED")f.event(1,"REGISTERED",maps=1)
   g.close()
   try{g.retryConfirmedCleanup();fail("no proof yet")}catch(_:IllegalStateException){}
   g.cleanupCheckpoint={if(it==stage)throw IllegalStateException("injected $stage")}
   f.event(1,proof);assertEquals(0,f.unbinds.get());assertEquals(1,g.localDescriptors());assertEquals(if(stage=="UNMAP")1 else 0,g.localMappings())
   assertFalse(f.rows.any{it["state"]=="LOCAL_CLOSED"});assertNull(g.offer(byteArrayOf(1)))
   g.close();assertEquals(0,f.unbinds.get());g.cleanupCheckpoint=null;g.retryConfirmedCleanup()
   assertEquals(1,f.unbinds.get());assertEquals(0,g.localDescriptors());assertEquals(0,g.localMappings());assertTrue(g.workersShutdown());all.addAll(f.rows)
  };save("local-failure",all)
 }
 @Test fun falseAndThrowingBindCloseWithoutUnbind(){
  val all=mutableListOf<Map<String,Any>>()
  for(mode in listOf("false","throw")){
   val f=Fixture(mode);val g=f.gateway(1);g.bind();repeat(3){g.close()}
   assertEquals(0,f.unbinds.get());assertTrue(g.workersShutdown());assertEquals(1,f.rows.count{it["state"]=="UNBOUND"});assertEquals(0,g.pendingTimeouts());all.addAll(f.rows)
  };save("bind-failure",all)
 }
 @Test fun releaseWithoutResultRemovesTimeoutTaskImmediately(){
  val f=Fixture();val g=f.gateway(1);f.releaseWithoutResult=true;g.timeoutMs=60000
  g.bind();waitFor{f.registrations.size==1};f.event(1,"REGISTERED",maps=1)
  repeat(20){i->g.offer(byteArrayOf(i.toByte()));waitFor{f.rows.count{it["state"]=="PHYSICAL_RELEASED"}==i+1};assertEquals(0,g.pendingTimeouts());assertEquals(0,g.queuedTimeouts())}
  assertEquals(20,f.rows.count{it["state"]=="FAILED_NO_RESULT"});assertEquals(1,g.snapshot().logicalFree);assertEquals(1,g.snapshot().physicalFree)
  g.close();f.event(1,"CLOSED");assertEquals(1,f.unbinds.get());save("no-result",f.rows)
 }
}
