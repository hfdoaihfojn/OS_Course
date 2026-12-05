package com.faceoslab.ipc

import android.app.Service
import android.content.Intent
import android.os.*
import android.os.Process
import java.nio.ByteBuffer
import java.security.MessageDigest
import java.util.concurrent.*

/** M5c deterministic consumer. Bounded two-worker engine; never runs work on Binder threads. */
class PoolService:Service() {
 companion object { const val VERSION=3; private val rejected=CloseQuarantine<SharedMemory>() }
 private class Slot(val memory:SharedMemory,val map:ByteBuffer,val generation:Long) {
  var request=0L;var busy=false;var closing=false;var unmapped=false
 }
 private val lock=Any()
 private val slots=mutableMapOf<Int,Slot>()
 private val lastGen=LongArray(2)
 private val worker=ThreadPoolExecutor(2,2,0L,TimeUnit.MILLISECONDS,ArrayBlockingQueue(2),{r->Thread(r,"faceos-pool-consumer")},ThreadPoolExecutor.AbortPolicy())
 private var session:String?=null
 private var callback:ISlotCallback?=null
 private var slotLimit=2
 private var referenceOnly=false
 private var measured=false
 private var camera=false
 private var rgb=false
 private var recovery=false
 private var engine:RgbProbeEngine?=null
 private var ready=false
 private var destroyed=false
 internal var executeOverride:((Runnable)->Unit)?=null
 private var preflightIntra:Int?=null
 private fun sampleResources(stage:String) {
  sampleModelResources(session,stage)
  val intra=preflightIntra ?: return
  val tasks=java.io.File("/proc/self/task").listFiles().orEmpty().mapNotNull { task ->
   runCatching { task.name+":"+java.io.File(task,"comm").readText().trim() }.getOrNull()
  }
  val row=org.json.JSONObject().put("stage",stage).put("session",session).put("ns",SystemClock.elapsedRealtimeNanos())
   .put("intra",intra).put("inter",1).put("pid",Process.myPid()).put("tid",Process.myTid())
   .put("pss_kib",Debug.getPss()).put("native_bytes",Debug.getNativeHeapAllocatedSize())
   .put("fds",java.io.File("/proc/self/fd").list()!!.size).put("tasks",org.json.JSONArray(tasks))
  java.io.File(filesDir,"e4-resources-$session.jsonl").appendText(row.toString()+"\n")
 }
 private fun allowed()=Binder.getCallingUid()==Process.myUid()
 private fun emit(id:Long,slot:Int,gen:Long,state:String,sent:Long=0,digest:String="") {
  val ns=SystemClock.elapsedRealtimeNanos();val pid=Process.myPid();val tid=Process.myTid()
  val maps=if(slots[slot]?.unmapped==false)1 else 0
  android.util.Log.i("FaceOSPool","session=$session request=$id slot=$slot generation=$gen state=$state ns=$ns pid=$pid tid=$tid maps=$maps")
  try{callback?.event(session,id,slot,gen,state,digest,sent,ns,pid,tid,maps,-1)}catch(_:Exception){}
 }
 private fun dispose(slot:Int,s:Slot) {
  check(!s.busy)
  try {
   check(rejected.retry{it.close()})
   if(!s.unmapped){SharedMemory.unmap(s.map);s.unmapped=true}
   s.memory.close();if(slots.size==1){engine?.close();engine=null};slots.remove(slot);if(rgb) sampleResources("closed");emit(0,slot,s.generation,"CLOSED")
  }catch(_:Exception){s.closing=true;emit(0,slot,s.generation,"CLOSE_FAILED")}
 }
 private val control=object:ISlotControl.Stub(){
  override fun hello(version:Int,s:String?,cb:ISlotCallback?) {
   if(!allowed() || s==null || s.length!=36 || cb==null)return
   synchronized(lock){if(session!=null || destroyed)return;session=s;callback=cb
    val debug=applicationInfo.flags and android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE!=0
    recovery=version==RgbSlot.RECOVERY_VERSION && debug && packageName=="com.faceoslab"
    measured=version in 8..9 && packageName=="com.faceoslab.diagnostic";referenceOnly=(version==RgbSlot.CAMERA_REFERENCE_VERSION || measured && version==9) && packageName=="com.faceoslab.diagnostic";camera=measured || referenceOnly || (version==RgbSlot.CAMERA_VERSION && packageName=="com.faceoslab.diagnostic");slotLimit=if(recovery || version==RgbSlot.VERSION || camera) 1 else 2;rgb=(recovery || camera || version==RgbSlot.VERSION || version==RgbSlot.TWO_SLOT_VERSION) && debug;if(rgb){worker.corePoolSize=1;worker.maximumPoolSize=1};ready=version==VERSION || rgb;emit(0,0,0,if(ready)"READY" else "VERSION_MISMATCH")}
  }
  override fun registerSlot(s:String?,slot:Int,g:Long,m:SharedMemory?,cap:Int) {
   synchronized(lock){
    if(!allowed() || s!=session || !ready || destroyed){m?.let{rejected.closeOrRetain(it){x->x.close()}};return}
    val fresh=slot in 1..slotLimit && g>lastGen[slot-1] && slots[slot]==null && rejected.size()==0
    if(!fresh){m?.let{rejected.closeOrRetain(it){x->x.close()}};emit(0,slot,g,"REGISTER_REJECTED_UNCONFIRMED");return}
    lastGen[slot-1]=g
    val map=try{require(m!=null && (if(rgb) cap==RgbSlot.CAPACITY else cap in 1..65536) && m.size==cap);m.mapReadOnly()}catch(_:Exception){
     val safe=m==null || rejected.closeOrRetain(m){it.close()}
     emit(0,slot,g,if(safe)"REGISTER_REJECTED_RELEASED" else "REGISTER_REJECTED_UNCONFIRMED");return
    }
    slots[slot]=Slot(m!!,map,g);if(rgb) sampleResources("registered");emit(0,slot,g,"REGISTERED")
   }
  }
  override fun readSlot(s:String?,id:Long,slot:Int,g:Long,format:String?,w:Int,h:Int,len:Int,delay:Int,sent:Long) {
   synchronized(lock){
    if(!allowed() || s!=session || !ready || destroyed)return
    val entry=slots[slot]
    if(entry==null || entry.generation!=g){emit(id,slot,g,"STALE_SLOT",sent);return}
    if(entry.busy || entry.closing || id<=entry.request){emit(id,slot,g,"NOT_ACCEPTED",sent);return}
    entry.request=id
    val exitAtRun=recovery && format==RgbSlot.EXIT_AT_RUN
    val validInput=if(rgb) (format=="RGB888" || exitAtRun) && RgbSlot.valid(w,h,len) else format!=null && SlotContract.valid(format,w,h,len,entry.memory.size)
    if(id<=0 || delay !in 0..500 || !validInput){
     emit(id,slot,g,"REJECTED",sent);emit(id,slot,g,"RELEASED",sent);return
    }
    entry.busy=true;emit(id,slot,g,"ACCEPTED",sent)
    val task=Runnable{
     var result="RESULT";var digest=""
     try{
      synchronized(lock){emit(id,slot,g,"RUN_START",sent)}
      if(exitAtRun){
       check(android.os.Build.VERSION.SDK_INT>=28 && android.app.Application.getProcessName()==packageName+":ai")
       result="FAILED_RUN"
       Process.killProcess(Process.myPid())
       return@Runnable
      }
      if(delay>0)Thread.sleep(delay.toLong())
      val readStart=SystemClock.elapsedRealtimeNanos()
      val data=ByteArray(len);entry.map.duplicate().apply{position(0);limit(len);get(data)}
      val readEnd=SystemClock.elapsedRealtimeNanos()
      digest=if(rgb){
       val consumer=engine ?: RgbProbeEngine(this@PoolService,preflightIntra ?: 1).also{
        engine=it;sampleResources("models_loaded")
        if(recovery)synchronized(lock){emit(id,slot,g,"MODELS_LOADED",sent)}
       }
       val image=com.faceoslab.core.inference.ModelPreprocessing.Rgb(w,h,data)
       val spans=if(measured) RunSpans("$s/$id/$g") else null
       val summary=when {
        referenceOnly -> consumer.syntheticCameraSignature(image,spans)
        camera -> consumer.runDetected(image,spans).status
        else -> consumer.run(image).signature()
       }
       if(spans!=null)synchronized(lock){spans.record("shared_read",readStart,readEnd);emit(id,slot,g,"STAGES",sent,spans.data.toString())}
       sampleResources("run_finished")
       summary
      }else MessageDigest.getInstance("SHA-256").digest(data).joinToString(""){"%02x".format(it)}
     }catch(_:Exception){result="FAILED_RUN"}
     finally{synchronized(lock){entry.busy=false;emit(id,slot,g,result,sent,digest);emit(id,slot,g,"RELEASED",sent);if(entry.closing || destroyed)dispose(slot,entry)}}
    }
    try{val injected=executeOverride;if(injected==null)worker.execute(task)else injected(task)}
    catch(_:Exception){entry.busy=false;emit(id,slot,g,"FAILED_EXECUTOR",sent);emit(id,slot,g,"RELEASED",sent)}
   }
  }
  override fun unregisterSlot(s:String?,slot:Int,g:Long){synchronized(lock){
   if(!allowed() || s!=session)return
   val entry=slots[slot]
   if(entry==null || entry.generation!=g){emit(0,slot,g,"STALE_SLOT");return}
   entry.closing=true;if(!entry.busy)dispose(slot,entry)
  }}
 }
 override fun onBind(intent:Intent):IBinder? {
  if(intent.hasExtra("e4_intra")){
   val requested=intent.getIntExtra("e4_intra",-1)
   if(packageName!="com.faceoslab.diagnostic" || requested !in 1..2 ||
      applicationInfo.flags and android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE==0)return null
   preflightIntra=requested
  }
  return control
 }
 override fun onUnbind(intent:Intent):Boolean{synchronized(lock){slots.toMap().forEach{(id,s)->s.closing=true;if(!s.busy)dispose(id,s)}};return false}
 override fun onDestroy(){synchronized(lock){destroyed=true;slots.toMap().forEach{(id,s)->s.closing=true;if(!s.busy)dispose(id,s)}};worker.shutdown();super.onDestroy()}
}

internal fun sampleModelResources(session:String?,stage:String) {
  // Synthetic verification only. Sampling cost is included in this run, not a speed benchmark.
  android.util.Log.i("FaceOSRgb","session=$session stage=$stage pid=${Process.myPid()} pss_kib=${Debug.getPss()} native_bytes=${Debug.getNativeHeapAllocatedSize()} fds=${java.io.File("/proc/self/fd").list()?.size} threads=${java.io.File("/proc/self/task").list()?.size}")
 }
