package com.faceoslab.ipc

import java.util.ArrayDeque
import java.util.concurrent.Semaphore

/** Application-thread semaphores, NOT cross-process shared semaphores.
 * One logical permit per dispatched request; physical permit remains held until matching ACK.
 * Camera producers must close ImageProxy after copying bounded input; this layer never owns it.
 */
class RequestLedger internal constructor(val capacity:Int, val queueCapacity:Int, private val maxBytes:Int, private val dropNew:Boolean, private val observer:(Event)->Unit) {
 constructor(capacity:Int,queueCapacity:Int,observer:(Event)->Unit={}) : this(capacity,queueCapacity,65536,false,observer)
 data class Event(val state:String,val request:Long,val slot:Int,val generation:Long,
                  val logicalFree:Int,val physicalFree:Int,val queued:Int,val running:Int,val physical:Int,
                  val ns:Long=System.nanoTime(),val thread:Long=Thread.currentThread().id)
 data class Frame(val cameraSession:String,val epoch:Long,val id:Long,val sensorNs:Long,val callbackNs:Long?=null,val convertStart:Long?=null,val convertEnd:Long?=null)
 data class Work(val id:Long,val slot:Int,val generation:Long,val data:ByteArray,val width:Int,val height:Int,val frame:Frame?=null)
 private data class Entry(val work:Work,var terminal:Boolean=false)
 private val logical:Semaphore
 private val physical:Semaphore
 private val queue=ArrayDeque<Work>()
 private val active=mutableMapOf<Long,Entry>()
 private val occupied=BooleanArray(capacity)
 private var next=0L
 private var closed=false
 init {require(capacity in 1..2 && queueCapacity in 1..8);logical=Semaphore(capacity,true);physical=Semaphore(capacity,true)}
 private fun event(state:String,id:Long=0,slot:Int=0,gen:Long=0) {
  check(logical.availablePermits()+active.values.count{!it.terminal}==capacity)
  check(physical.availablePermits()+active.size==capacity)
  check(queue.size<=queueCapacity && active.size<=capacity)
  val e=Event(state,id,slot,gen,logical.availablePermits(),physical.availablePermits(),queue.size,active.values.count{!it.terminal},active.size)
  try{observer(e)}catch(_:Exception){} // telemetry failure cannot break resource accounting
 }
 @Synchronized fun offer(data:ByteArray,width:Int=data.size,height:Int=1,frame:Frame?=null):Long? {
  if(closed){event("REJECT_CLOSED");return null}
  require(data.isNotEmpty() && data.size<=maxBytes)
  val id=++next
  if(queue.size==queueCapacity && dropNew){event("DROPPED_NEW",id);return id}
  if(queue.size==queueCapacity){val old=queue.removeFirst();event("DROPPED_QUEUED",old.id)}
  queue.addLast(Work(id,0,0,data.copyOf(),width,height,frame));event("QUEUED",id);return id
 }
 @Synchronized fun take():Work? {
  if(closed || queue.isEmpty() || physical.availablePermits()==0)return null
  check(logical.tryAcquire());check(physical.tryAcquire())
  val slot=occupied.indexOfFirst{!it};check(slot>=0);occupied[slot]=true
  val w=queue.removeFirst().copy(slot=slot+1,generation=1);val id=w.id;active[id]=Entry(w)
  event("DISPATCH",id,w.slot,w.generation);return w
 }
 @Synchronized fun terminal(id:Long,slot:Int,gen:Long,state:String):Boolean {
  val e=active[id]
  if(e==null || e.work.slot!=slot || e.work.generation!=gen || e.terminal){event("IGNORED_TERMINAL",id,slot,gen);return false}
  e.terminal=true;logical.release();event(state,id,slot,gen);return true
 }
 @Synchronized fun released(id:Long,slot:Int,gen:Long):Boolean {
  val e=active[id]
  if(e==null || e.work.slot!=slot || e.work.generation!=gen){event("IGNORED_ACK",id,slot,gen);return false}
  if(!e.terminal)terminal(id,slot,gen,"FAILED_NO_RESULT")
  active.remove(id);occupied[slot-1]=false;physical.release();event("PHYSICAL_RELEASED",id,slot,gen);return true
 }
 @Synchronized fun cancel(id:Long) {
  val queued=queue.firstOrNull{it.id==id}
  if(queued!=null){queue.remove(queued);event("CANCELLED_QUEUED",id);return}
  active[id]?.let{terminal(id,it.work.slot,it.work.generation,"CANCELLED")}
 }
 @Synchronized fun close() {
  if(closed)return
  closed=true
  while(queue.isNotEmpty())event("CANCELLED_QUEUED",queue.removeFirst().id)
  active.values.toList().forEach{terminal(it.work.id,it.work.slot,it.work.generation,"CANCELLED_CLOSE")}
  event("CLOSING")
 }
 @Synchronized fun physicalClosed(slot:Int,gen:Long) {
  active.values.firstOrNull{it.work.slot==slot && it.work.generation==gen}?.let{released(it.work.id,slot,gen)}
 }
 @Synchronized fun frame(id:Long,slot:Int,gen:Long):Frame? =
  active[id]?.work?.takeIf{it.slot==slot && it.generation==gen}?.frame
 @Synchronized fun activeWork()=active.values.map{it.work.copy(data=byteArrayOf())}
 @Synchronized fun snapshot():Event=Event("SNAPSHOT",0,0,0,logical.availablePermits(),physical.availablePermits(),queue.size,active.values.count{!it.terminal},active.size)
}
