package com.faceoslab.ipc
import android.app.Service
import android.content.Intent
import android.os.*
import android.os.Process
import java.util.concurrent.Executors
import java.util.concurrent.RejectedExecutionException

/** M5a only: one bounded deterministic request, no models or images. */
class AiService:Service(){
 private val lock=Any()
 private var session:String?=null
 private var callback:ITestCallback?=null
 private var busy=false
 private var destroyed=false
 private var lastId=0L
 // Local test seam only; never exposed by AIDL or Intent.
 internal var executeOverride: ((Runnable)->Unit)? = null
 private val worker=Executors.newSingleThreadExecutor{r->Thread(r,"faceos-ipc-test")}
 private fun emit(cb:ITestCallback?,s:String,id:Long,state:String,value:Int=0,sent:Long=0){
  val now=SystemClock.elapsedRealtimeNanos()
  android.util.Log.i("FaceOSIPC","session=$s requestId=$id state=$state ns=$now pid=${Process.myPid()} tid=${Process.myTid()}")
  try{cb?.onEvent(s,id,state,value,sent,now,Process.myPid(),Process.myTid())}catch(e:Exception){android.util.Log.w("FaceOSIPC","callback failed session=$s requestId=$id state=$state",e)}
 }
 private val control=object:ITestControl.Stub(){
  override fun hello(version:Int,s:String?,cb:ITestCallback?){
   if(Binder.getCallingUid()!=Process.myUid() || s==null || s.length!=36 || cb==null)return
   synchronized(lock){
    if(destroyed){emit(cb,s,0,"UNAVAILABLE");return}
    if(version!=TestProtocol.VERSION){emit(cb,s,0,"VERSION_MISMATCH",TestProtocol.VERSION);return}
    if(session!=null){emit(cb,s,0,"SESSION_BUSY");return}
    session=s;callback=cb;lastId=0
    emit(cb,s,0,"READY",TestProtocol.VERSION)
   }
  }
  override fun submit(s:String?,id:Long,value:Int,delayMs:Int,injectFailure:Boolean,sentNs:Long){
   if(Binder.getCallingUid()!=Process.myUid())return
   synchronized(lock){
    val cb=callback
    if(s==null || s!=session || cb==null)return
    if(destroyed){emit(cb,s,id,"UNAVAILABLE",sent=sentNs);return}
    if(!TestProtocol.valid(id,value,delayMs) || id<=lastId){emit(cb,s,id,"INVALID_REQUEST",sent=sentNs);return}
    lastId=id
    if(busy){emit(cb,s,id,"BUSY",sent=sentNs);return}
    busy=true
    emit(cb,s,id,"ACCEPTED",sent=sentNs)
    try{val task=Runnable{
     var state="RESULT";var output=0
     try{
      emit(cb,s,id,"RUNNING",sent=sentNs)
      if(delayMs>0)Thread.sleep(delayMs.toLong())
      if(injectFailure)throw IllegalStateException("deterministic test fault")
      output=TestProtocol.result(value)
     }catch(_:InterruptedException){Thread.currentThread().interrupt();state="FAILED_INTERRUPTED"}
      catch(_:Exception){state="FAILED_TEST"}
     finally{synchronized(lock){
      busy=false
      android.util.Log.i("FaceOSIPC","session=$s requestId=$id state=WORK_FINISHED outcome=$state ns=${SystemClock.elapsedRealtimeNanos()} pid=${Process.myPid()} tid=${Process.myTid()} deliver=${session==s && !destroyed}")
      if(session==s && !destroyed)emit(cb,s,id,state,output,sentNs)
     }}
    };(executeOverride ?: { task:Runnable -> worker.execute(task) })(task)}catch(_:RejectedExecutionException){busy=false;emit(cb,s,id,"FAILED_EXECUTOR",sent=sentNs)}
   }
  }
  override fun goodbye(s:String?){if(Binder.getCallingUid()!=Process.myUid())return;synchronized(lock){if(s==session){session=null;callback=null}}}
 }
 override fun onBind(intent:Intent)=control
 override fun onUnbind(intent:Intent):Boolean{synchronized(lock){session=null;callback=null};return false}
 override fun onDestroy(){synchronized(lock){destroyed=true;session=null;callback=null};worker.shutdownNow();super.onDestroy()}
}
