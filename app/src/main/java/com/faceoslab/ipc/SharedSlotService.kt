package com.faceoslab.ipc
import android.app.Service
import android.content.Intent
import android.os.*
import android.os.Process
import java.nio.ByteBuffer
import java.security.MessageDigest
import java.util.concurrent.Executors
import java.util.concurrent.RejectedExecutionException
import java.io.File

/** M5b isolated deterministic transport endpoint, same :ai process; no models. */
class SharedSlotService:Service(){
 private val lock=Any()
 private val worker=Executors.newSingleThreadExecutor{r->Thread(r,"faceos-slot-read")}
 private var session:String?=null
 private var ready=false
 private var callback:ISlotCallback?=null
 private var memory:SharedMemory?=null
 private var map:ByteBuffer?=null
 private var generation=0L
 private var lastGeneration=0L
 private var lastRequest=0L
 private var busy=false
 private var closing=false
 private var destroyed=false
 // Local fault injection only; never exposed over AIDL.
 internal var rejectCloseOverride:((SharedMemory)->Unit)?=null
 companion object {
  // Process-lifetime quarantine: even Service destruction must not drop failed FD references.
  private val rejectedDescriptors = CloseQuarantine<SharedMemory>()
 }
 internal fun retainedDescriptorCount() = rejectedDescriptors.size()
 private fun closeRejected(m: SharedMemory?): Boolean {
  if(m==null)return true
  return rejectedDescriptors.closeOrRetain(m) { rejectCloseOverride?.invoke(it) ?: it.close() }
 }
 private fun retryRejected(): Boolean = rejectedDescriptors.retry { rejectCloseOverride?.invoke(it) ?: it.close() }
 private fun allowed()=Binder.getCallingUid()==Process.myUid()
 private fun emit(id:Long,state:String,digest:String="",sent:Long=0,gen:Long=generation){
  val ns=SystemClock.elapsedRealtimeNanos();val pid=Process.myPid();val tid=Process.myTid()
  android.util.Log.i("FaceOSSlot","session=$session request=$id slot=1 generation=$gen state=$state ns=$ns pid=$pid tid=$tid mappings=${if(map==null)0 else 1}")
  try{callback?.event(session,id,1,gen,state,digest,sent,ns,pid,tid,if(map==null)0 else 1,File("/proc/self/fd").list()?.size?:-1)}catch(e:Exception){android.util.Log.w("FaceOSSlot","callback failed",e)}
 }
 // Caller holds lock; never unmap while a worker owns the slot.
 private fun dispose(){
  check(!busy)
  try{check(retryRejected()) { "rejected descriptor still retained" };map?.let{SharedMemory.unmap(it)};map=null;memory?.close();memory=null;closing=false;emit(0,"CLOSED")}
  catch(e:Exception){closing=true;emit(0,"CLOSE_FAILED")}
 }
 private val control=object:ISlotControl.Stub(){
  override fun hello(version:Int,s:String?,cb:ISlotCallback?){
   if(!allowed() || s==null || s.length!=36 || cb==null)return
   synchronized(lock){
    if(session!=null || destroyed){try{cb.event(s,0,1,0,"UNAVAILABLE","",0,SystemClock.elapsedRealtimeNanos(),Process.myPid(),Process.myTid(),0,-1)}catch(_:Exception){};return}
    session=s;callback=cb
    if(version!=SlotContract.VERSION){emit(0,"VERSION_MISMATCH");return}
    ready=true;emit(0,"READY")
   }
  }
  override fun registerSlot(s:String?,slot:Int,gen:Long,m:SharedMemory?,capacity:Int){
   if(!allowed()){closeRejected(m);return}
   synchronized(lock){
    if(s!=session || destroyed || !ready){closeRejected(m);return}
    val fresh=slot==1 && gen>lastGeneration && memory==null && map==null && !busy && !closing && rejectedDescriptors.size()==0
    if(!fresh){
     val closed=closeRejected(m)
     // A duplicate generation may still own the active mapping. Never issue a release proof here.
     emit(0,if(closed) "REGISTER_REJECTED" else "REGISTER_REJECTED_UNCONFIRMED",gen=gen)
     return
    }
    // Reserve every fresh attempt, including rejects. A replay can never prove a new slot safe.
    lastGeneration=gen
    fun reject(){
     try{
      m?.let{val injected=rejectCloseOverride;if(injected==null)it.close()else injected(it)}
      emit(0,"REGISTER_REJECTED_RELEASED",gen=gen)
     }catch(e:Exception){
      // Keep the unconfirmed descriptor reachable; explicit unregister may later close it.
      memory=m;generation=gen;closing=true
      emit(0,"REGISTER_REJECTED_UNCONFIRMED",gen=gen)
     }
    }
    if(m==null || capacity !in 1..SlotContract.CAPACITY){reject();return}
    val read=try{
     if(m.size!=capacity)throw IllegalArgumentException("capacity mismatch")
     m.mapReadOnly()
    }catch(e:Exception){reject();return}
    memory=m;map=read;generation=gen;emit(0,"REGISTERED")

   }
  }
  override fun readSlot(s:String?,id:Long,slot:Int,gen:Long,format:String?,w:Int,h:Int,length:Int,delay:Int,sent:Long){
   if(!allowed())return
   synchronized(lock){
    if(s!=session || destroyed || !ready)return
    if(slot!=1 || gen!=generation || memory==null){emit(id,"STALE_SLOT",sent=sent,gen=gen);return}
    // A duplicate/stale request must never release the active owner's slot.
    if(id<=lastRequest || busy || closing){emit(id,"NOT_ACCEPTED",sent=sent);return}
    lastRequest=id
    if(id<=0 || delay !in 0..500 || format==null || !SlotContract.valid(format,w,h,length,memory!!.size)){
     emit(id,"REJECTED",sent=sent);emit(id,"RELEASED",sent=sent);return
    }
    busy=true;emit(id,"ACCEPTED",sent=sent)
    try{worker.execute{
     var digest="";var outcome="RESULT"
     try{
      synchronized(lock){emit(id,"READING",sent=sent)}
      if(delay>0)Thread.sleep(delay.toLong())
      val data=ByteArray(length);map!!.duplicate().apply{position(0);limit(length);get(data)}
      digest=MessageDigest.getInstance("SHA-256").digest(data).joinToString(""){"%02x".format(it)}
     }catch(_:InterruptedException){Thread.currentThread().interrupt();outcome="READ_FAILED"}
      catch(_:Exception){outcome="READ_FAILED"}
     finally{synchronized(lock){busy=false;emit(id,outcome,digest,sent);emit(id,"RELEASED",sent=sent);if(closing||destroyed)dispose()}}
    }}catch(_:RejectedExecutionException){busy=false;emit(id,"FAILED_EXECUTOR",sent=sent);emit(id,"RELEASED",sent=sent)}
   }
  }
  override fun unregisterSlot(s:String?,slot:Int,gen:Long){
   if(!allowed())return
   synchronized(lock){if(s!=session)return;retryRejected();if(slot!=1||gen!=generation){emit(0,"STALE_SLOT",gen=gen);return};closing=true;if(!busy)dispose()}
  }
 }
 override fun onBind(intent:Intent)=control
 override fun onUnbind(intent:Intent):Boolean{synchronized(lock){closing=true;if(!busy)dispose()};return false}
 override fun onDestroy(){synchronized(lock){destroyed=true;closing=true;if(!busy)dispose()};worker.shutdown();super.onDestroy()}
}
