package com.faceoslab.identity

/** Opt-in, bounded score-only capture. No image or feature-vector API. */
class ScoreCapture(private val limit:Int=300) {
 enum class Purpose(val title:String,val participant:String,val label:String,val consent:String){
  SELF("本人真人","self","live-self-unassigned-split","user-self-score-consent-20261114"),
  UNKNOWN("已同意的另一参与者","participant-02","live-unknown-unassigned-split","participant-score-consent-20261114"),
  SCREEN("本人照片屏幕呈现","self","screen-static-self-unassigned-split","user-screen-photo-consent-20261114")
 }
 data class Sample(val frame:Long,val elapsedMs:Long,val epoch:Long,val target:Long,val templateVersion:Long,val outcome:String,val pad:Double?=null,val cosine:Double?=null,val gap:Double?=null,val candidates:Int=0,val configVersion:String="unconfigured",val topCandidate:String?=null)
 private var generation=0L
 private var enabled=false
 private val rows=mutableListOf<Sample>()
 @Synchronized fun start():Long {check(!enabled && rows.isEmpty());generation++;enabled=true;return generation}
 @Synchronized fun token():Long?=if(enabled)generation else null
 @Synchronized fun begin(token:Long,sample:Sample):Boolean=add(token,sample.copy(outcome="PENDING",pad=null,cosine=null,gap=null,candidates=0,topCandidate=null))
 @Synchronized fun add(token:Long,sample:Sample):Boolean {
  if(!enabled || generation!=token)return false
  val pending=rows.indexOfFirst{it.frame==sample.frame && it.outcome=="PENDING"}
  if(pending<0 && (rows.size>=limit || rows.any{it.frame==sample.frame}))return false
  require(sample.elapsedMs>=0 && sample.frame>=0)
  require(sample.pad==null || sample.pad.isFinite() && sample.pad in 0.0..1.0)
  require(sample.cosine==null || sample.cosine.isFinite() && sample.cosine in -1.0..1.0)
  require(sample.gap==null || sample.gap.isFinite() && sample.gap in 0.0..2.0)
  if(pending>=0)rows[pending]=sample else rows.add(sample);return true
 }
 @Synchronized fun stop():List<Sample> {enabled=false;generation++;val copy=rows.map{if(it.outcome=="PENDING")it.copy(outcome="CANCELLED_AT_STOP") else it}.sortedWith(compareBy<Sample>{it.elapsedMs}.thenBy{it.frame});rows.clear();return copy}
 @Synchronized fun isFull()=rows.size>=limit
}
