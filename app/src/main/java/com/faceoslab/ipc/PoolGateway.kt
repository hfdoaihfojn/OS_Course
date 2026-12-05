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
 * Each gateway owns one session. The recovery experiment binds a fresh gateway after retirement.
 */
class PoolGateway private constructor(context:Context,val k:Int,val queueCapacity:Int,
 private val rgb:Boolean,private val camera:Boolean,private val observer:(Map<String,Any>)->Unit,private val dropNew:Boolean=false,
 private val recovery:Boolean=false) {
 constructor(context:Context,k:Int,queueCapacity:Int=2,observer:(Map<String,Any>)->Unit={}) :
  this(context,k,queueCapacity,false,false,observer)
 companion object {
  internal fun recoveryProbe(context:Context,observer:(Map<String,Any>)->Unit)=
   PoolGateway(context,1,1,true,false,observer,recovery=true)
  fun rgbVerification(context:Context,observer:(Map<String,Any>)->Unit,k:Int=1)=PoolGateway(context,k,2,true,false,observer)
  internal fun syntheticCameraReference(context:Context,observer:(Map<String,Any>)->Unit,q:Int=2,dropNew:Boolean=false)=
   PoolGateway(context,1,q,true,true,observer,dropNew).apply { referenceOnly=true }
  internal fun camera(context:Context,observer:(Map<String,Any>)->Unit,q:Int=2,dropNew:Boolean=false)=PoolGateway(context,1,q,true,true,observer,dropNew)
 }
 private var referenceOnly=false
 internal var directCamera=false
 private var directEngine:RgbProbeEngine?=null
 internal var preflightIntra:Int?=null
 internal var measured=false
 private val slotBytes=if(rgb) RgbSlot.CAPACITY else 65536
 private class Local(val memory:SharedMemory,var map:ByteBuffer?,var registered:Boolean=false,var closing:Boolean=false,var releaseConfirmed:Boolean=false)
 private val context=context.applicationContext
 private val lock=Any()
 val session=UUID.randomUUID().toString()
 private val ledger=RequestLedger(k,queueCapacity,slotBytes,dropNew){e->record(mapOf("state" to e.state,"request" to e.request,"slot" to e.slot,"generation" to e.generation,
  "logical_free" to e.logicalFree,"physical_free" to e.physicalFree,"queued" to e.queued,"running" to e.running,"physical" to e.physical,"ledger_thread" to e.thread))}
 private val executor=ThreadPoolExecutor(1,1,0L,TimeUnit.MILLISECONDS,ArrayBlockingQueue(1),{r->Thread(r,"faceos-pool-producer")},ThreadPoolExecutor.AbortPolicy())
 private val timer=ScheduledThreadPoolExecutor(1).apply{removeOnCancelPolicy=true}
 private val scheduled=mutableMapOf<Long,ScheduledFuture<*>>()
 private val pendingWake=AtomicBoolean(false)
 private val slots=mutableMapOf<Int,Local>()
 private var remote:ISlotControl?=null
 private var watched:IBinder?=null
 private var deathNotice:IBinder.DeathRecipient?=null
 private var probeMode=ProbeMode.VERIFY
 private var probeDeadline:ProbeDeadline?=null
 private var connection:ServiceConnection?=null
 private var binding=false
 private var bound=false
 private var valid=false
 private var ready=false
 private var initialized=false
 private var closing=false
 private var unbound=false
 var delayMs:Int=0
 var timeoutMs:Long=2000
 internal var dropReleaseForTest=false
 internal var cleanupCheckpoint:((String)->Unit)?=null
 private fun record(fields:Map<String,Any>) {
  val row=fields+mapOf("session" to session,"ns" to SystemClock.elapsedRealtimeNanos(),"pid" to Process.myPid(),"tid" to Process.myTid())
  try{observer(row)}catch(_:Exception){}
 }
 private fun wake(){
  if(!pendingWake.compareAndSet(false,true))return
  try{executor.execute{pendingWake.set(false);if(directCamera)pumpDirect() else pump()}}catch(_:RejectedExecutionException){pendingWake.set(false)}
 }
 // Diagnostic direct arm. Only this serial executor owns the model sessions.
 private fun pumpDirect() {
  val work=synchronized(lock) {
   if(closing) {
    directEngine?.close()
    directEngine=null
    shutdownWorkers()
    record(mapOf("state" to "UNBOUND"))
    return
   }
   ledger.take()?.also { w ->
    scheduled[w.id]=timer.schedule({ synchronized(lock) {
     ledger.terminal(w.id,w.slot,w.generation,"TIMEOUT")
    } },timeoutMs,TimeUnit.MILLISECONDS)
   }
  } ?: return
  val tag=mapOf("request" to work.id,"slot" to work.slot,"generation" to work.generation)
  try {
   record(tag+("state" to "LOCAL_RUN_START"))
   val engine=directEngine ?: RgbProbeEngine(context).also { directEngine=it;sampleModelResources(session,"models_loaded") }
   val image=com.faceoslab.core.inference.ModelPreprocessing.Rgb(work.width,work.height,work.data)
   val spans=RunSpans("$session/${work.id}/${work.generation}")
   val summary=if(referenceOnly)engine.syntheticCameraSignature(image,spans) else engine.runDetected(image,spans).status
   record(tag+mapOf("state" to "LOCAL_STAGES","digest" to spans.data.toString()))
   sampleModelResources(session,"run_finished")
   record(tag+mapOf("state" to "LOCAL_RESULT","summary" to summary))
   synchronized(lock) {
    if(ledger.terminal(work.id,work.slot,work.generation,"RESULT")) {
     val frame=checkNotNull(work.frame)
     record(tag+mapOf("state" to "CAMERA_RESULT","summary" to summary,"frame" to frame.id,
      "epoch" to frame.epoch,"camera_session" to frame.cameraSession,"sensor_ns" to frame.sensorNs))
    }
   }
  } catch(e:Exception) { ledger.terminal(work.id,work.slot,work.generation,"FAILED_RUN") }
  finally {
   synchronized(lock) {
    scheduled.remove(work.id)?.cancel(false)
    ledger.released(work.id,work.slot,work.generation)
   }
   wake()
  }
 }
 private fun pump(){synchronized(lock){
  if(!valid || !ready || closing)return
  if(!initialized){
   initialized=true
   for(slot in 1..k){
    var transferAttempted=false
    try{
     val m=SharedMemory.create("m5c-$slot",slotBytes)
     val local=Local(m,null);slots[slot]=local // retain FD even if map/protect fails
     local.map=m.mapReadWrite();check(m.setProtect(OsConstants.PROT_READ))
     record(mapOf("state" to "REGISTER_SENT","slot" to slot,"generation" to 1))
     val endpoint=checkNotNull(remote)
     transferAttempted=true
     endpoint.registerSlot(session,slot,1,m,slotBytes)
    }catch(_:Exception){
     if(recovery && !transferAttempted)slots[slot]?.let{it.releaseConfirmed=true;cleanup(slot)}
     failConnection("REGISTER_FAILED");return
    }
   }
  }
  if(slots.size!=k || slots.values.any{!it.registered})return
  while(true){
   val work=ledger.take()?:break
   try{
    val writeStart=SystemClock.elapsedRealtimeNanos()
    slots.getValue(work.slot).map!!.duplicate().apply{position(0);put(work.data)}
    val sent=SystemClock.elapsedRealtimeNanos()
    record(mapOf("state" to "SENT","request" to work.id,"slot" to work.slot,"generation" to work.generation,"sent_ns" to sent,"write_start_ns" to writeStart,"length" to work.data.size))
    // Install before the call: local test endpoints may callback synchronously.
    val slow=recovery && probeMode==ProbeMode.SLOW
    val budget=if(slow)100L else timeoutMs
    val deadline=if(recovery) ProbeDeadline(work.id,sent,budget) else null
    probeDeadline=deadline
    scheduled[work.id]=timer.schedule({synchronized(lock){
     scheduled.remove(work.id)
     if(deadline!=null)deadline.timeout{ledger.terminal(work.id,work.slot,work.generation,"TIMEOUT")}
     else ledger.terminal(work.id,work.slot,work.generation,"TIMEOUT")
    }},budget,TimeUnit.MILLISECONDS)
    val format=when { recovery && probeMode==ProbeMode.EXIT -> RgbSlot.EXIT_AT_RUN; rgb -> "RGB888"; else -> "BYTES" }
    remote!!.readSlot(session,work.id,work.slot,work.generation,format,work.width,work.height,work.data.size,if(slow)500 else delayMs,sent)
   }catch(_:Exception){ledger.terminal(work.id,work.slot,work.generation,"SEND_FAILED");failConnection("TRANSPORT_UNCONFIRMED");return}
  }
 }}
 private fun failConnection(reason:String){
  valid=false;ready=false;ledger.close()
  record(mapOf("state" to reason,"retained" to slots.size))
  shutdownWorkers()
  if(recovery){closing=true;advanceClose()}
 }
 // A disconnect or timeout alone does not prove that the remote mapping is gone.
 private fun endpointDied(binder:IBinder){synchronized(lock){
  if(watched!==binder || unbound)return
  watched=null;deathNotice=null;remote=null;valid=false;ready=false;closing=true
  record(mapOf("state" to "BINDER_DEAD"))
  ledger.close()
  shutdownWorkers()
  for((id,local) in slots.toMap()){
   local.releaseConfirmed=true
   ledger.physicalClosed(id,1)
   cleanup(id)
  }
  finishClose()
 }}
 private fun shutdownWorkers(){scheduled.values.forEach{it.cancel(false)};scheduled.clear();timer.shutdown();executor.shutdown()}
 private fun cleanup(slot:Int):Boolean {
  val s=slots[slot]?:return false
  check(s.releaseConfirmed) { "local cleanup requires a physical release proof" }
  return try{
   s.map?.let{cleanupCheckpoint?.invoke("UNMAP");SharedMemory.unmap(it);s.map=null}
   cleanupCheckpoint?.invoke("CLOSE_FD");s.memory.close();slots.remove(slot)
   record(mapOf("state" to "LOCAL_CLOSED","slot" to slot,"generation" to 1));true
  }catch(e:Exception){record(mapOf("state" to "LOCAL_CLOSE_FAILED","slot" to slot,"reason" to (e.javaClass.simpleName+":"+e.message)));false}
 }
 /** Explicit retry only, and only for resources whose remote safety is already confirmed. */
 fun retryConfirmedCleanup(){synchronized(lock){
  check(closing && slots.values.any{it.releaseConfirmed})
  slots.filterValues{it.releaseConfirmed}.keys.toList().forEach{cleanup(it)}
  advanceClose()
 }}
 internal fun retryRecoveryCleanup(){synchronized(lock){
  check(recovery && closing)
  slots.filterValues{it.releaseConfirmed}.keys.toList().forEach{cleanup(it)}
  slots.values.filter{it.registered && !it.releaseConfirmed}.forEach{it.closing=false}
  advanceClose()
 }}
 private fun finishClose(){
  if(!closing || slots.isNotEmpty() || unbound || binding)return
  valid=false;ready=false;remote=null
  try{
   if(bound){context.unbindService(checkNotNull(connection));bound=false}
   deathNotice?.let{recipient->try{watched?.unlinkToDeath(recipient,0)}catch(_:NoSuchElementException){}}
   watched=null;deathNotice=null
   connection=null;unbound=true;shutdownWorkers();record(mapOf("state" to "UNBOUND"))
  }catch(e:Exception){record(mapOf("state" to "UNBIND_FAILED","reason" to (e.javaClass.simpleName+":"+e.message)))}
  finally{shutdownWorkers()}
 }
 private fun advanceClose(){
  if(!closing)return
  if((valid || recovery) && remote!=null){
   // Snapshot protects against synchronous local callbacks removing slots.
   slots.toMap().forEach{(id,s)->if(s.registered && !s.closing && !s.releaseConfirmed){
    s.closing=true
    try{remote!!.unregisterSlot(session,id,1)}catch(_:Exception){record(mapOf("state" to "CLOSE_UNCONFIRMED","slot" to id))}
   }}
  }else if(slots.isNotEmpty())record(mapOf("state" to "RETAINED_UNCONFIRMED","retained" to slots.size))
  finishClose()
 }
 private val callback=object:ISlotCallback.Stub(){
  override fun event(s:String?,id:Long,slot:Int,g:Long,name:String?,digest:String?,sent:Long,time:Long,pid:Int,tid:Int,maps:Int,fd:Int){synchronized(lock){
   if(s!=session || name==null || unbound)return
   if(!valid && !(recovery && closing && name in setOf("CLOSED","REGISTERED","REGISTER_REJECTED_RELEASED")))return
   if(name=="READY"){
    if(remote==null || ready || closing)return
    ready=true;record(mapOf("state" to "REMOTE_READY","remote_pid" to pid,"remote_tid" to tid));wake();return
   }
   val local=slots[slot]?:return
   if(g!=1L)return
   var stageDigest=digest?:""
   var timing=emptyMap<String,Any>()
   if(name=="STAGES"){
    val phases=org.json.JSONObject(stageDigest)
    val read=phases.optJSONArray("shared_read")
    if(read!=null){
     timing=mapOf("read_start_ns" to read.getLong(0),"read_end_ns" to read.getLong(1))
     phases.remove("shared_read")
     stageDigest=phases.toString()
    }
   }
   val received=if(recovery)SystemClock.elapsedRealtimeNanos() else 0L
   record(timing+mapOf("state" to "REMOTE_$name","request" to id,"slot" to slot,"generation" to g,"remote_ns" to time,"remote_pid" to pid,"remote_tid" to tid,"sent_ns" to sent,"digest" to stageDigest,"mappings" to maps))
   when(name){
    "REGISTERED"->{if(local.registered || local.releaseConfirmed)return;local.registered=true;if(closing)advanceClose()else wake()}
    "REGISTER_REJECTED_RELEASED"->{if(id!=0L || local.registered || local.releaseConfirmed || maps!=0)return;local.releaseConfirmed=true;cleanup(slot);close()}
    "RESULT","FAILED_RUN","FAILED_EXECUTOR","REJECTED"->{
     val deadline=probeDeadline?.takeIf{it.request==id}
     if(deadline!=null && deadline.expired(id,received))deadline.timeout{ledger.terminal(id,slot,g,"TIMEOUT")}
     if(ledger.terminal(id,slot,g,name)){
      scheduled.remove(id)?.cancel(false)
      if(recovery && name=="RESULT")record(mapOf("state" to "PROBE_OUTPUT","request" to id,"digest" to stageDigest,"remote_ns" to time,"received_ns" to received))
      if(camera && name=="RESULT")ledger.frame(id,slot,g)?.let { frame ->
       record(mapOf("state" to "CAMERA_RESULT","request" to id,"camera_session" to frame.cameraSession,
        "epoch" to frame.epoch,"frame" to frame.id,"sensor_ns" to frame.sensorNs,"generation" to g,"slot" to slot,"summary" to (digest?:"")))
      }
     }else if(deadline?.timedOut==true && name=="RESULT")record(mapOf("state" to "LATE_PROBE_RESULT","request" to id))
    }
    "RELEASED"->{if(!dropReleaseForTest && ledger.released(id,slot,g)){scheduled.remove(id)?.cancel(false);wake()}}
    "CLOSED"->{
     if(id!=0L || !local.closing || local.releaseConfirmed || maps!=0)return
     local.releaseConfirmed=true
     ledger.activeWork().filter{it.slot==slot && it.generation==g}.forEach{scheduled.remove(it.id)?.cancel(false)}
     ledger.physicalClosed(slot,g);cleanup(slot);finishClose()
    }
    "ACCEPTED","RUN_START","STAGES"->Unit
    "MODELS_LOADED"->if(!recovery)close() else Unit
    else->{ledger.terminal(id,slot,g,"REMOTE_ERROR");close()}
   }
  }}
 }
 fun bind(){synchronized(lock){
  if(directCamera){valid=true;ready=true;return}
  check(connection==null && !closing && !unbound);valid=true
  val c=object:ServiceConnection{
   override fun onServiceConnected(n:ComponentName,b:IBinder){synchronized(lock){
    if(!valid || closing || unbound || watched!=null)return
    try{
     if(recovery){
      watched=b
      val recipient=IBinder.DeathRecipient{endpointDied(b)}
      deathNotice=recipient
      b.linkToDeath(recipient,0)
     }
     remote=ISlotControl.Stub.asInterface(b)
     val version=if(recovery) RgbSlot.RECOVERY_VERSION else if(measured && referenceOnly) 9 else if(measured && camera) 8 else if(referenceOnly) RgbSlot.CAMERA_REFERENCE_VERSION else if(camera) RgbSlot.CAMERA_VERSION else if(!rgb) PoolService.VERSION else if(k==2) RgbSlot.TWO_SLOT_VERSION else RgbSlot.VERSION
     remote!!.hello(version,session,callback)
    }catch(e:Exception){if(recovery && e is DeadObjectException)endpointDied(b) else failConnection("HELLO_FAILED")}
   }}
   private fun lost(reason:String){synchronized(lock){
    if(unbound || (recovery && !valid))return
    val b=watched
    if(recovery && b!=null && !b.isBinderAlive)endpointDied(b) else failConnection(reason)
   }}
   override fun onServiceDisconnected(n:ComponentName)=lost("DISCONNECTED")
   override fun onBindingDied(n:ComponentName)=lost("BINDING_DIED")
   override fun onNullBinding(n:ComponentName)=lost("NULL_BINDING")
  }
  connection=c
  binding=true
  try{
   bound=context.bindService(Intent(context,PoolService::class.java).apply { preflightIntra?.let { putExtra("e4_intra",it) } },c,Context.BIND_AUTO_CREATE)
   if(!bound){connection=null;failConnection("BIND_FAILED")}
  }catch(_:Exception){bound=false;connection=null;failConnection("BIND_FAILED")}
  finally{binding=false;advanceClose()}
 }}
 internal fun offerCamera(data:ByteArray,width:Int,height:Int,frame:RequestLedger.Frame):Long? {
  check(camera && RgbSlot.valid(width,height,data.size))
  val id=ledger.offer(data,width,height,frame)
  if(id!=null)record(mapOf("state" to "CAMERA_OFFER","request" to id,"camera_session" to frame.cameraSession,
   "epoch" to frame.epoch,"frame" to frame.id,"sensor_ns" to frame.sensorNs,"width" to width,"height" to height)+
    (if(measured && frame.callbackNs!=null) mapOf("callback_ns" to frame.callbackNs,"convert_start" to checkNotNull(frame.convertStart),"convert_end" to checkNotNull(frame.convertEnd)) else emptyMap()))
  wake()
  return id
 }
 fun offerRgb(data:ByteArray,width:Int,height:Int):Long? {
  check(rgb)
  require(RgbSlot.valid(width,height,data.size))
  val id=ledger.offer(data,width,height);wake();return id
 }
 internal fun submitRecoveryProbe(mode:ProbeMode):Long?=synchronized(lock){
  check(recovery)
  if(!isReady() || ledger.snapshot().physical!=0 || ledger.snapshot().queued!=0)return@synchronized null
  val id=ledger.offer(RecoveryFixture.rgb,RecoveryFixture.WIDTH,RecoveryFixture.HEIGHT)
  probeMode=mode
  wake()
  id
 }
 fun offer(data:ByteArray):Long?{check(!rgb);val id=ledger.offer(data);wake();return id}
 fun cancel(id:Long){ledger.cancel(id)}
 fun close(){synchronized(lock){
  if(!closing){closing=true;ledger.close()}
  if(directCamera)wake() else advanceClose()
 }}
 internal fun pendingTimeouts():Int=synchronized(lock){scheduled.size}
 internal fun queuedTimeouts():Int=timer.queue.size
 internal fun workersShutdown():Boolean=executor.isShutdown && timer.isShutdown
 internal fun localDescriptors():Int=synchronized(lock){slots.size}
 fun snapshot()=ledger.snapshot()
 fun localMappings():Int=synchronized(lock){slots.values.count{it.map!=null}}
 fun isReady():Boolean=synchronized(lock){valid && !closing && (directCamera || slots.size==k && slots.values.all{it.registered})}
}
