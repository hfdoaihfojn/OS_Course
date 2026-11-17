package com.faceoslab.ipc

import android.content.*
import android.os.*
import android.os.Process
import android.system.OsConstants
import java.nio.ByteBuffer
import java.util.UUID
import java.util.concurrent.*
import java.util.concurrent.atomic.AtomicBoolean

/** Bounded synthetic producer -> queue -> SharedMemory -> remote deterministic consumer.
 * No camera or biometric input is connected. No death recovery or automatic rebind.
 */
class PoolGateway(context:Context,val k:Int,val queueCapacity:Int=2,
 private val observer:(Map<String,Any>)->Unit={}) {
 private class Local(val memory:SharedMemory,var map:ByteBuffer?,var registered:Boolean=false,var closing:Boolean=false)
 private val context=context.applicationContext
 private val lock=Any()
 val session=UUID.randomUUID().toString()
 private val ledger=RequestLedger(k,queueCapacity){e->record(mapOf("state" to e.state,"request" to e.request,"slot" to e.slot,"generation" to e.generation,
  "logical_free" to e.logicalFree,"physical_free" to e.physicalFree,"queued" to e.queued,"running" to e.running,"physical" to e.physical,"ledger_thread" to e.thread))}
 private val executor=ThreadPoolExecutor(1,1,0L,TimeUnit.MILLISECONDS,ArrayBlockingQueue(1),{r->Thread(r,"faceos-pool-producer")},ThreadPoolExecutor.AbortPolicy())
 private val timer=ScheduledThreadPoolExecutor(1).apply{removeOnCancelPolicy=true}
 private val scheduled=mutableMapOf<Long,ScheduledFuture<*>>()
 private val pendingWake=AtomicBoolean(false)
 private val slots=mutableMapOf<Int,Local>()
 private var remote:ISlotControl?=null
 private var connection:ServiceConnection?=null
 private var valid=false
 private var ready=false
 private var initialized=false
 private var closing=false
 private var unbound=false
 var delayMs:Int=0
 var timeoutMs:Long=2000
 internal var dropReleaseForTest=false
 private fun record(fields:Map<String,Any>) {
  val row=fields+mapOf("session" to session,"ns" to SystemClock.elapsedRealtimeNanos(),"pid" to Process.myPid(),"tid" to Process.myTid())
  try{observer(row)}catch(_:Exception){}
 }
 private fun wake(){
  if(!pendingWake.compareAndSet(false,true))return
  try{executor.execute{pendingWake.set(false);pump()}}catch(_:RejectedExecutionException){pendingWake.set(false)}
 }
 private fun pump(){synchronized(lock){
  if(!valid || !ready || closing)return
  if(!initialized){
   initialized=true
   for(slot in 1..k){
    try{
     val m=SharedMemory.create("m5c-$slot",65536)
     val local=Local(m,null);slots[slot]=local // retain FD even if map/protect fails
     local.map=m.mapReadWrite();check(m.setProtect(OsConstants.PROT_READ))
     record(mapOf("state" to "REGISTER_SENT","slot" to slot,"generation" to 1))
     remote!!.registerSlot(session,slot,1,m,65536)
    }catch(_:Exception){failConnection("REGISTER_FAILED");return}
   }
  }
  if(slots.size!=k || slots.values.any{!it.registered})return
  while(true){
   val work=ledger.take()?:break
   try{
    slots.getValue(work.slot).map!!.duplicate().apply{position(0);put(work.data)}
    val sent=SystemClock.elapsedRealtimeNanos()
    record(mapOf("state" to "SENT","request" to work.id,"slot" to work.slot,"generation" to work.generation,"sent_ns" to sent,"length" to work.data.size))
    remote!!.readSlot(session,work.id,work.slot,work.generation,"BYTES",work.data.size,1,work.data.size,delayMs,sent)
    scheduled[work.id]=timer.schedule({synchronized(lock){scheduled.remove(work.id);ledger.terminal(work.id,work.slot,work.generation,"TIMEOUT")}},timeoutMs,TimeUnit.MILLISECONDS)
   }catch(_:Exception){ledger.terminal(work.id,work.slot,work.generation,"SEND_FAILED");failConnection("TRANSPORT_UNCONFIRMED");return}
  }
 }}
 private fun failConnection(reason:String){valid=false;ready=false;ledger.close();record(mapOf("state" to reason,"retained" to slots.size));shutdownWorkers()}
 private fun shutdownWorkers(){scheduled.values.forEach{it.cancel(false)};scheduled.clear();timer.shutdown();executor.shutdown()}
 private fun cleanup(slot:Int):Boolean {
  val s=slots[slot]?:return false
  return try{s.map?.let{SharedMemory.unmap(it);s.map=null};s.memory.close();slots.remove(slot);record(mapOf("state" to "LOCAL_CLOSED","slot" to slot,"generation" to 1));true}
  catch(_:Exception){record(mapOf("state" to "LOCAL_CLOSE_FAILED","slot" to slot));false}
 }
 private fun finishClose(){if(closing && slots.isEmpty() && !unbound){
  unbound=true;valid=false;ready=false;remote=null;val c=connection;connection=null
  if(c!=null)context.unbindService(c);shutdownWorkers();record(mapOf("state" to "UNBOUND"))
 }}
 private val callback=object:ISlotCallback.Stub(){
  override fun event(s:String?,id:Long,slot:Int,g:Long,name:String?,digest:String?,sent:Long,time:Long,pid:Int,tid:Int,maps:Int,fd:Int){synchronized(lock){
   if(!valid || s!=session || name==null)return
   if(name=="READY"){
    if(remote==null || ready || closing)return
    ready=true;record(mapOf("state" to "REMOTE_READY","remote_pid" to pid,"remote_tid" to tid));wake();return
   }
   val local=slots[slot]?:return
   if(g!=1L)return
   record(mapOf("state" to "REMOTE_$name","request" to id,"slot" to slot,"generation" to g,"remote_ns" to time,"remote_pid" to pid,"remote_tid" to tid,"sent_ns" to sent,"digest" to (digest?:""),"mappings" to maps))
   when(name){
    "REGISTERED"->{if(local.registered)return;local.registered=true;if(closing){local.closing=true;remote!!.unregisterSlot(session,slot,g)}else wake()}
    "REGISTER_REJECTED_RELEASED"->{if(id!=0L || local.registered || maps!=0)return;cleanup(slot);close()}
    "RESULT","FAILED_RUN","FAILED_EXECUTOR","REJECTED"->{
     if(ledger.terminal(id,slot,g,name))scheduled.remove(id)?.cancel(false)
    }
    "RELEASED"->{if(!dropReleaseForTest && ledger.released(id,slot,g))wake()}
    "CLOSED"->{if(id!=0L || !local.closing || maps!=0)return;ledger.physicalClosed(slot,g);cleanup(slot);finishClose()}
    "ACCEPTED","RUN_START"->Unit
    else->{ledger.terminal(id,slot,g,"REMOTE_ERROR");close()}
   }
  }}
 }
 fun bind(){synchronized(lock){
  check(connection==null && !closing && !unbound);valid=true
  val c=object:ServiceConnection{
   override fun onServiceConnected(n:ComponentName,b:IBinder){synchronized(lock){if(!valid || closing)return;remote=ISlotControl.Stub.asInterface(b);try{remote!!.hello(PoolService.VERSION,session,callback)}catch(_:Exception){failConnection("HELLO_FAILED")}}}
   override fun onServiceDisconnected(n:ComponentName){synchronized(lock){failConnection("DISCONNECTED")}}
   override fun onBindingDied(n:ComponentName){synchronized(lock){failConnection("BINDING_DIED")}}
   override fun onNullBinding(n:ComponentName){synchronized(lock){failConnection("NULL_BINDING")}}
  }
  connection=c
  try{if(!context.bindService(Intent(context,PoolService::class.java),c,Context.BIND_AUTO_CREATE))failConnection("BIND_FAILED")}catch(_:Exception){failConnection("BIND_FAILED")}
 }}
 fun offer(data:ByteArray):Long?{val id=ledger.offer(data);wake();return id}
 fun cancel(id:Long){ledger.cancel(id)}
 fun close(){synchronized(lock){
  if(closing)return
  closing=true;ledger.close()
  if(valid && remote!=null){slots.forEach{(id,s)->if(s.registered){s.closing=true;try{remote!!.unregisterSlot(session,id,1)}catch(_:Exception){record(mapOf("state" to "CLOSE_UNCONFIRMED","slot" to id))}}}}
  else if(slots.isNotEmpty())record(mapOf("state" to "RETAINED_UNCONFIRMED","retained" to slots.size))
  finishClose()
 }}
 fun snapshot()=ledger.snapshot()
 fun localMappings():Int=synchronized(lock){slots.values.count{it.map!=null}}
 fun isReady():Boolean=synchronized(lock){valid && !closing && slots.size==k && slots.values.all{it.registered}}
}
