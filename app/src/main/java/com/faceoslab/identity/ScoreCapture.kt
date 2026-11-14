package com.faceoslab.identity

/** Opt-in, bounded score-only capture. No image or feature-vector API. */
class ScoreCapture(private val limit:Int=300) {
 data class Sample(val frame:Long,val elapsedMs:Long,val epoch:Long,val target:Long,val templateVersion:Long,val outcome:String,val pad:Double?=null,val cosine:Double?=null,val gap:Double?=null,val candidates:Int=0)
 private var generation=0L
 private var enabled=false
 private val rows=mutableListOf<Sample>()
 @Synchronized fun start():Long {check(!enabled && rows.isEmpty());generation++;enabled=true;return generation}
 @Synchronized fun token():Long?=if(enabled)generation else null
 @Synchronized fun add(token:Long,sample:Sample):Boolean {
  if(!enabled || generation!=token || rows.size>=limit)return false
  require(sample.elapsedMs>=0 && sample.frame>=0)
  require(sample.pad==null || sample.pad.isFinite() && sample.pad in 0.0..1.0)
  require(sample.cosine==null || sample.cosine.isFinite() && sample.cosine in -1.0..1.0)
  require(sample.gap==null || sample.gap.isFinite() && sample.gap in 0.0..2.0)
  rows.add(sample);return true
 }
 @Synchronized fun stop():List<Sample> {enabled=false;generation++;val copy=rows.toList();rows.clear();return copy}
 @Synchronized fun isFull()=rows.size>=limit
}
