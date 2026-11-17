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
import org.json.JSONArray
import org.json.JSONObject

class M5aRecoveryTest {
 private val ins get()=InstrumentationRegistry.getInstrumentation()
 @Test fun queuedReadyAfterConnectionLossIsIgnored(){
  for(kind in listOf("disconnect","died","null")){
   var callback:ITestCallback?=null;var sid="";var calls=0
   val service=object:ITestControl.Stub(){
    override fun hello(v:Int,s:String?,cb:ITestCallback?){sid=s!!;callback=cb}
    override fun submit(s:String?,id:Long,v:Int,d:Int,f:Boolean,t:Long){calls++}
    override fun goodbye(s:String?){}
   }
   lateinit var conn:ServiceConnection
   val context=object:ContextWrapper(ins.targetContext){
    override fun getApplicationContext():Context=this
    override fun bindService(intent:Intent,c:ServiceConnection,flags:Int):Boolean{conn=c;c.onServiceConnected(ComponentName(this,AiService::class.java),service);return true}
    override fun unbindService(c:ServiceConnection){}
   }
   val events=CopyOnWriteArrayList<ProtocolEvent>();lateinit var g:RemoteGateway
   ins.runOnMainSync{
    g=RemoteGateway(context){events.add(it)};g.bind()
    // Queue READY on the main handler, then invalidate before that runnable executes.
    callback!!.onEvent(sid,0,"READY",1,0,SystemClock.elapsedRealtimeNanos(),1,2)
    val name=ComponentName(context,AiService::class.java)
    when(kind){"disconnect"->conn.onServiceDisconnected(name);"died"->conn.onBindingDied(name);else->conn.onNullBinding(name)}
   }
   ins.waitForIdleSync()
   ins.runOnMainSync{g.submit(7);g.close()}
   assertFalse(events.any{it.state=="READY"});assertEquals(0,calls)
   assertTrue(events.any{it.state=="UNAVAILABLE"});assertEquals(sid,events.last{it.state=="UNBOUND"}.session)
  }
 }
 @Test fun executorRejectionAndThrowingCallbacksReleaseBusy(){
  val service=AiService();val control=ITestControl.Stub.asInterface(service.onBind(Intent()))
  val session=UUID.randomUUID().toString();val states=mutableListOf<Pair<Long,String>>()
  val cb=object:ITestCallback.Stub(){override fun onEvent(s:String?,id:Long,state:String?,v:Int,sent:Long,time:Long,pid:Int,tid:Int){states.add(id to state!!);if(state in listOf("ACCEPTED","RUNNING","RESULT","FAILED_EXECUTOR"))throw IllegalStateException("injected local callback failure")}}
  try{
   control.hello(1,session,cb)
   service.executeOverride={throw RejectedExecutionException("injected")}
   control.submit(session,1,1,0,false,1)
   assertEquals(1,states.count{it==Pair(1L,"FAILED_EXECUTOR")})
   // Direct executor is a local synthetic seam, not evidence of platform worker scheduling.
   service.executeOverride={it.run()}
   control.submit(session,2,7,0,false,2);control.submit(session,3,9,0,false,3)
   assertEquals(1,states.count{it==Pair(2L,"RESULT")});assertEquals(1,states.count{it==Pair(3L,"RESULT")})
   assertFalse(states.any{it.second=="BUSY"})
  }finally{service.onDestroy()}
 }
 @Test fun rapidRebindSeparatesLogicalCancelFromPhysicalCompletion(){
  val context=ins.targetContext;val kept=CountDownLatch(1)
  val keeper=object:ServiceConnection{override fun onServiceConnected(n:ComponentName,b:IBinder){kept.countDown()};override fun onServiceDisconnected(n:ComponentName){}}
  val events=CopyOnWriteArrayList<ProtocolEvent>();val queue=LinkedBlockingQueue<ProtocolEvent>();lateinit var g:RemoteGateway
  fun await(state:String,id:Long?=null):ProtocolEvent{val end=System.nanoTime()+TimeUnit.SECONDS.toNanos(10);while(System.nanoTime()<end){val e=queue.poll(100,TimeUnit.MILLISECONDS)?:continue;if(e.state==state&&(id==null||e.requestId==id))return e};throw AssertionError("Missing $state/$id: "+events.map{it.state})}
  ins.runOnMainSync{assertTrue(context.bindService(Intent(context,AiService::class.java),keeper,Context.BIND_AUTO_CREATE));g=RemoteGateway(context){events.add(it);queue.add(it)}}
  try{
   assertTrue(kept.await(10,TimeUnit.SECONDS));ins.runOnMainSync{g.bind()};val old=await("READY")
   var oldId=0L;ins.runOnMainSync{oldId=g.submit(7,500)};await("RUNNING",oldId)
   ins.runOnMainSync{g.close();g.bind()};val cancelled=await("CANCELLED_UNBIND",oldId);val unbound=await("UNBOUND");val fresh=await("READY")
   assertEquals(old.session,unbound.session);assertNotEquals(old.session,fresh.session);assertEquals(old.pid,fresh.pid)
   var busyId=0L;ins.runOnMainSync{busyId=g.submit(8)};await("BUSY",busyId)
   // Old worker is bounded at 500 ms. Wait beyond its physical completion, no automatic retry.
   Thread.sleep(650)
   var newId=0L;ins.runOnMainSync{newId=g.submit(9)};val result=await("RESULT",newId)
   assertEquals(19,result.value);assertEquals(fresh.session,result.session)
   assertEquals(1,events.count{it.requestId==oldId&&it.state=="CANCELLED_UNBIND"})
   assertFalse(events.any{it.requestId==oldId&&it.state=="RESULT"})
   assertEquals(1,events.count{it.requestId==busyId&&it.state=="BUSY"})
   assertEquals(1,events.count{it.requestId==newId&&it.state=="RESULT"})
   assertTrue(result.eventNs>cancelled.eventNs)
  }finally{
   ins.runOnMainSync{g.close();context.unbindService(keeper)}
   val arr=JSONArray();events.forEach{e->arr.put(JSONObject().put("session",e.session).put("id",e.requestId).put("state",e.state).put("value",e.value).put("sent_ns",e.sentNs).put("event_ns",e.eventNs).put("received_ns",e.receivedNs).put("pid",e.pid).put("tid",e.tid))}
   File(context.filesDir,"m5a-recovery-test.json").writeText(JSONObject().put("kind","real Binder rebind; keeper prevents Service destruction; deterministic only").put("events",arr).toString())
  }
 }
}
