package com.faceoslab.ipc
import android.content.*
import android.os.*
import android.os.Process
import android.system.OsConstants
import java.nio.ByteBuffer
import java.util.UUID

data class SlotEvent(val session:String,val requestId:Long,val generation:Long,val state:String,val digest:String,val sentNs:Long,val eventNs:Long,val pid:Int,val tid:Int,val mappings:Int,val fdCount:Int,val receivedNs:Long=SystemClock.elapsedRealtimeNanos())

/** One slot only. All mutations under lock. Errors quarantine; no reconnect or retries. */
class SharedSlotClient(context:Context,private val observer:(SlotEvent)->Unit){
 private val context=context.applicationContext
 private val lock=Any()
 private val handler=Handler(Looper.getMainLooper())
 val session:String=UUID.randomUUID().toString()
 private var remote:ISlotControl?=null
 private var connection:ServiceConnection?=null
 private var valid=false
 private var memory:SharedMemory?=null
 private var mapping:ByteBuffer?=null
 private var generation=0L
 private var nextRequest=0L
 private var ownership=SlotOwnership()
 private var state="NEW"
 private var disconnectRequested=false
 internal var dropReleaseForTest=false
 internal var declaredCapacityForTest:Int?=null
 internal var cleanupCheckpoint:((String)->Unit)?=null
 private val registrationProof=RegistrationProof()
 private var remoteReleaseConfirmed=false
 private fun cleanupConfirmed():Boolean {
  check(remoteReleaseConfirmed)
  try{
   mapping?.let{cleanupCheckpoint?.invoke("UNMAP");SharedMemory.unmap(it);mapping=null}
   memory?.let{cleanupCheckpoint?.invoke("CLOSE_FD");it.close();memory=null}
   ownership=SlotOwnership();state="READY";local("LOCAL_RELEASED");return true
  }catch(e:Exception){
   ownership.quarantine();state="LOCAL_CLEANUP_FAILED"
   val now=SystemClock.elapsedRealtimeNanos()
   notify(SlotEvent(session,0,generation,"LOCAL_CLEANUP_FAILED",e.javaClass.simpleName+":"+e.message,0,now,Process.myPid(),Process.myTid(),if(mapping==null)0 else 1,-1))
   return false
  }
 }
 fun retryConfirmedCleanup(){synchronized(lock){check(state=="LOCAL_CLEANUP_FAILED" && remoteReleaseConfirmed);if(cleanupConfirmed() && disconnectRequested)unbindSafe()}}
 fun localDescriptors():Int=synchronized(lock){if(memory==null)0 else 1}
 private fun notify(e:SlotEvent){try{observer(e)}catch(ex:Exception){android.util.Log.w("FaceOSSlot","observer failed",ex)}}
 private fun local(name:String,id:Long=0,sent:Long=0){val now=SystemClock.elapsedRealtimeNanos();notify(SlotEvent(session,id,generation,name,"",sent,now,Process.myPid(),Process.myTid(),if(mapping==null)0 else 1,-1,now))}
 private fun quarantine(name:String){ownership.quarantine();if(state!="CLOSING")state="QUARANTINED";local(name,ownership.request)}
 private fun disconnected(name:String){synchronized(lock){valid=false;remote=null;quarantine(name)}}
 fun bind(){synchronized(lock){
  check(connection==null && memory==null && state=="NEW")
  valid=true;state="BINDING"
  val cb=object:ISlotCallback.Stub(){override fun event(s:String?,id:Long,slot:Int,gen:Long,name:String?,digest:String?,sent:Long,time:Long,pid:Int,tid:Int,maps:Int,fd:Int){
   synchronized(lock){
    if(!valid || s!=session || slot!=1 || name==null)return
    if(name=="READY"){
     if(state!="BINDING" || remote==null)return
     state="READY"
    }else{
     if(gen!=generation)return
     when(name){
      "REGISTERED"->{registrationProof.accepted(gen);if(state=="REGISTERING")state="FREE"}
      "REGISTER_REJECTED_RELEASED"->{
       if(!registrationProof.consumeRejected(gen,id,maps))return
       remoteReleaseConfirmed=true;cleanupConfirmed()
      }
      "RELEASED"->{if(dropReleaseForTest)return;if(!ownership.release(id))return;if(state=="IN_FLIGHT")state="FREE"}
      "CLOSED"->{
       // Service promises no task can read, all service mappings/FDs closed.
       if(state!="CLOSING" || maps!=0)return
       remoteReleaseConfirmed=true;cleanupConfirmed()
      }
      "RESULT","READING","ACCEPTED"->{if(id!=ownership.request || !ownership.occupied)return}
      else->{ownership.quarantine();if(state!="CLOSING")state="QUARANTINED"}
     }
    }
    notify(SlotEvent(session,id,gen,name,digest?:"",sent,time,pid,tid,maps,fd))
    if(name in setOf("CLOSED","REGISTER_REJECTED_RELEASED") && disconnectRequested && memory==null && mapping==null)unbindSafe()
   }
  }}
  val conn=object:ServiceConnection{
   override fun onServiceConnected(n:ComponentName,b:IBinder){synchronized(lock){if(!valid || state!="BINDING")return;remote=ISlotControl.Stub.asInterface(b);try{remote!!.hello(SlotContract.VERSION,session,cb)}catch(_:Exception){disconnected("SEND_FAILED")}}}
   override fun onServiceDisconnected(n:ComponentName){disconnected("DISCONNECTED")}
   override fun onBindingDied(n:ComponentName){disconnected("BINDING_DIED")}
   override fun onNullBinding(n:ComponentName){disconnected("NULL_BINDING")}
  }
  connection=conn
  try{if(!context.bindService(Intent(context,SharedSlotService::class.java),conn,Context.BIND_AUTO_CREATE)){connection=null;disconnected("BIND_FAILED")}}catch(_:Exception){connection=null;disconnected("BIND_FAILED")}
 }}
 fun register(capacity:Int=SlotContract.CAPACITY){synchronized(lock){
  check(valid && state=="READY" && memory==null);require(capacity in 1..SlotContract.CAPACITY)
  val m=SharedMemory.create("faceos-m5b-$session",capacity)
  try{val buf=m.mapReadWrite();mapping=buf;check(m.setProtect(OsConstants.PROT_READ));memory=m}
  catch(e:Exception){mapping?.let{SharedMemory.unmap(it)};mapping=null;m.close();throw e}
  generation++;registrationProof.begin(generation);remoteReleaseConfirmed=false;ownership=SlotOwnership();state="REGISTERING"
  try{remote!!.registerSlot(session,1,generation,m,declaredCapacityForTest?:capacity)}catch(_:Exception){quarantine("REGISTER_SEND_FAILED")}
  val gen=generation;handler.postDelayed({synchronized(lock){if(generation==gen && state=="REGISTERING")quarantine("REGISTER_TIMEOUT")}},2000)
 }}
 fun submit(data:ByteArray,format:String="BYTES",width:Int=data.size,height:Int=1,delayMs:Int=0,timeoutMs:Long=2000):Long=synchronized(lock){
  check(valid && state=="FREE" && ownership.writable());require(delayMs in 0..500 && timeoutMs>0)
  require(SlotContract.valid(format,width,height,data.size,memory!!.size))
  val id=++nextRequest;ownership.acquire(id);state="IN_FLIGHT"
  try{mapping!!.duplicate().apply{position(0);put(data)}}catch(e:Exception){quarantine("WRITE_FAILED");throw e}
  val sent=SystemClock.elapsedRealtimeNanos();local("SENT",id,sent)
  try{remote!!.readSlot(session,id,1,generation,format,width,height,data.size,delayMs,sent)}catch(_:Exception){quarantine("SEND_FAILED")}
  val gen=generation;handler.postDelayed({synchronized(lock){if(gen==generation && ownership.occupied && ownership.request==id && state=="IN_FLIGHT")quarantine("TIMEOUT")}},timeoutMs)
  id
 }
 fun cancel(){synchronized(lock){if(ownership.occupied)quarantine("CANCELLED_LOGICAL")}}
 fun closeSlot(){synchronized(lock){
  check(memory!=null && remote!=null && valid)
  ownership.quarantine();state="CLOSING"
  try{remote!!.unregisterSlot(session,1,generation)}catch(_:Exception){quarantine("CLOSE_SEND_FAILED")}
  val gen=generation;handler.postDelayed({synchronized(lock){if(gen==generation && state=="CLOSING")local("CLOSE_ACK_MISSING",ownership.request)}},2000)
 }}
 fun disconnect(){synchronized(lock){disconnectRequested=true;if(memory!=null){if(valid&&remote!=null)closeSlot()else local("RETAINED_UNCONFIRMED")}else unbindSafe()}}
 private fun unbindSafe(){check(memory==null);valid=false;remote=null;val old=connection;connection=null;if(old!=null)context.unbindService(old);state="CLOSED";local("UNBOUND")}
 fun state():String=synchronized(lock){state}
 fun localMappings():Int=synchronized(lock){if(mapping==null)0 else 1}
}
