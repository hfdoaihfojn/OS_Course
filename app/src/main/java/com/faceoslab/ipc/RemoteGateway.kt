package com.faceoslab.ipc
import android.content.*
import android.os.*
import android.os.Process
import java.util.UUID

/** Main-thread state owner. oneway return is only SENT, never ACCEPTED. No reconnect. */
class RemoteGateway(context:Context,private val listener:(ProtocolEvent)->Unit):AutoCloseable {
 private val app=context.applicationContext
 private val main=Handler(Looper.getMainLooper())
 private var remote:ITestControl?=null
 private var connection:ServiceConnection?=null
 private var session=""
 private var lease:ConnectionLease?=null
 private var nextId=0L
 private var pending:Long?=null
 private fun mainOnly(){check(Looper.myLooper()==Looper.getMainLooper())}
 private fun local(id:Long,state:String,value:Int=0,sentNs:Long?=null){val now=SystemClock.elapsedRealtimeNanos();listener(ProtocolEvent(session,id,state,value,sentNs?:now,now,Process.myPid(),Process.myTid(),now))}
 private fun failConnection(state:String){lease?.invalidate();remote=null;pending?.let{pending=null;local(it,state)};local(0,state)}
 fun bind(version:Int=TestProtocol.VERSION){
  mainOnly();check(connection==null){"Already bound; close first"};session=UUID.randomUUID().toString();val token=session;val attempt=ConnectionLease();lease=attempt
  val cb=object:ITestCallback.Stub(){override fun onEvent(s:String?,id:Long,state:String?,value:Int,sent:Long,time:Long,pid:Int,tid:Int){
   val received=SystemClock.elapsedRealtimeNanos()
   main.post{
    if(token!=session || lease!==attempt || !attempt.valid || !attempt.connected || remote==null || connection==null || s!=token || state==null)return@post
    if(id==0L){if(state=="READY"){if(!attempt.ready(value))return@post}else{attempt.invalidate();remote=null};listener(ProtocolEvent(token,id,state,value,sent,time,pid,tid,received));return@post}
    if(pending!=id)return@post
    if(state !in setOf("ACCEPTED","RUNNING"))pending=null
    listener(ProtocolEvent(token,id,state,value,sent,time,pid,tid,received))
   }
  }}
  val conn=object:ServiceConnection{
   override fun onServiceConnected(name:ComponentName,binder:IBinder){if(token!=session || lease!==attempt || !attempt.connected())return;remote=ITestControl.Stub.asInterface(binder);try{remote!!.hello(version,token,cb)}catch(_:RemoteException){failConnection("CONNECTION_FAILED")}}
   override fun onServiceDisconnected(name:ComponentName){if(token==session)failConnection("DISCONNECTED")}
   override fun onBindingDied(name:ComponentName){if(token==session)failConnection("BINDING_DIED")}
   override fun onNullBinding(name:ComponentName){if(token==session)failConnection("NULL_BINDING")}
  }
  connection=conn;local(0,"BINDING")
  try{if(!app.bindService(Intent(app,AiService::class.java),conn,Context.BIND_AUTO_CREATE)){connection=null;failConnection("BIND_FAILED")}}catch(_:Exception){connection=null;failConnection("BIND_FAILED")}
 }
 fun submit(value:Int,delayMs:Int=0,injectFailure:Boolean=false):Long {
  mainOnly();val id=++nextId
  if(lease?.canSubmit()!=true || remote==null){local(id,"UNAVAILABLE");return id}
  if(pending!=null){local(id,"LOCAL_BUSY");return id}
  if(!TestProtocol.valid(id,value,delayMs)){local(id,"INVALID_REQUEST");return id}
  pending=id;val sent=SystemClock.elapsedRealtimeNanos();local(id,"SENT",sentNs=sent)
  try{remote!!.submit(session,id,value,delayMs,injectFailure,sent)}catch(_:RemoteException){failConnection("SEND_FAILED")}
  return id
 }
 override fun close(){
  mainOnly();val old=connection;try{remote?.goodbye(session)}catch(_:RemoteException){}
  pending?.let{pending=null;local(it,"CANCELLED_UNBIND")}
  lease?.invalidate();remote=null;connection=null
  if(old!=null)try{app.unbindService(old)}catch(_:IllegalArgumentException){}
  local(0,"UNBOUND");session="";lease=null
 }
}
