package com.faceoslab.identity

/** Monotonic deadline tied to one attempt. Never manufactures an end timestamp. */
class CaptureDeadline(private val windowMs:Long=15_000L) {
 init { require(windowMs>0) }
 private var attempt:String?=null
 private var startMs=0L
 fun arm(id:String,nowMs:Long){check(attempt==null);require(id.isNotBlank() && nowMs>=0);attempt=id;startMs=nowMs}
 fun remaining(id:String,nowMs:Long):Long? {
  if(attempt!=id)return null
  require(nowMs>=startMs)
  return (windowMs-(nowMs-startMs)).coerceAtLeast(0)
 }
 fun cancel(){attempt=null}
}
