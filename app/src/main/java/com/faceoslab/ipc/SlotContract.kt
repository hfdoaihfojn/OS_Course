package com.faceoslab.ipc

object SlotContract {
 const val VERSION=2
 const val CAPACITY=65536
 const val SLOT=1
 fun valid(format:String,w:Int,h:Int,length:Int,capacity:Int):Boolean {
  if(w<=0 || h<=0 || w>CAPACITY || h>CAPACITY || length<=0 || capacity !in 1..CAPACITY || length>capacity)return false
  val unit=when(format){"BYTES","GRAY8"->1;"F32"->4;else->return false}
  if(format=="BYTES" && h!=1)return false
  return w.toLong()*h.toLong()*unit==length.toLong()
 }
}
/** One logical request plus its physical ownership; terminal RESULT never releases it. */
internal class SlotOwnership {
 var request=0L;private set
 var occupied=false;private set
 var quarantined=false;private set
 fun acquire(id:Long){check(id>request && !occupied && !quarantined);request=id;occupied=true}
 fun quarantine(){quarantined=true}
 fun release(id:Long):Boolean {if(!occupied || id!=request)return false;occupied=false;return true}
 fun writable()=!occupied && !quarantined
}
