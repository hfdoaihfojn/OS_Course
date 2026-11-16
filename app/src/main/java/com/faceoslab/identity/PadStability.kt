package com.faceoslab.identity

/** Stabilizes evidence, not PAD accuracy. Times use monotonic milliseconds. No calibrated defaults. */
class PadStability(private val policy:Policy?) {
 enum class State { INSUFFICIENT, LIVE_TENDENCY, ATTACK_SUSPECTED }
 data class Policy(val live:Double,val attack:Double,val samples:Int,val maxGapMs:Long,val windowMs:Long,val version:String){init{require(attack.isFinite() && live.isFinite() && attack>=0 && attack<live && live<=1 && samples>=2 && maxGapMs>0 && windowMs>=maxGapMs && version.isNotBlank())}}
 data class Key(val session:Long,val target:Long,val templates:Long,val config:Long)
 private var key:Key?=null
 private var last:Long?=null
 private val history=ArrayDeque<Pair<Long,State>>()
 fun clear(){key=null;last=null;history.clear()}
 fun update(current:Key,timeMs:Long,liveProbability:Double?):State {
  require(timeMs>=0)
  val p=policy?:return State.INSUFFICIENT
  if(key!=current || last?.let{timeMs<=it || timeMs-it>minOf(1500L,p.maxGapMs)}==true){history.clear()}
  key=current;last=timeMs
  if(liveProbability==null || !liveProbability.isFinite() || liveProbability !in 0.0..1.0){history.clear();return State.INSUFFICIENT}
  val next=when{liveProbability>=p.live->State.LIVE_TENDENCY;liveProbability<=p.attack->State.ATTACK_SUSPECTED;else->State.INSUFFICIENT}
  if(next==State.INSUFFICIENT){history.clear();return next}
  if(history.lastOrNull()?.second!=next)history.clear()
  history.addLast(timeMs to next)
  while(history.isNotEmpty() && (timeMs-history.first().first>p.windowMs || history.size>p.samples))history.removeFirst()
  return if(history.size>=p.samples)next else State.INSUFFICIENT
 }
 companion object {
  fun liveProbability(logits:FloatArray):Double {require(logits.size==3 && logits.all{it.isFinite()});val max=logits.max();val e=logits.map{kotlin.math.exp((it.toDouble()-max))};return e[1]/e.sum()}
 }
}
