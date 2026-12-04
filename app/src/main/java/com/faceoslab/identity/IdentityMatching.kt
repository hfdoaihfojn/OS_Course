package com.faceoslab.identity

import kotlin.math.sqrt

/** No default recognition threshold: a versioned, independently calibrated policy is required. */
object IdentityMatching {
 data class Policy(val threshold:Double,val margin:Double?,val version:String){init{require(threshold.isFinite() && threshold in -1.0..1.0 && (margin==null || (margin.isFinite() && margin in 0.0..2.0)) && version.isNotBlank())}}
 data class Candidate(val id:String,val templates:List<FloatArray>)
 data class Match(val id:String?,val score:Double?,val gap:Double?,val reason:String)
 fun normalize(input:FloatArray):FloatArray {
  require(input.size==512 && input.all{it.isFinite()});val norm=sqrt(input.sumOf{it.toDouble()*it});require(norm>1e-12)
  return FloatArray(512){(input[it]/norm).toFloat()}
 }
 fun cosine(a:FloatArray,b:FloatArray):Double {val x=normalize(a);val y=normalize(b);return x.indices.sumOf{x[it].toDouble()*y[it]}.coerceIn(-1.0,1.0)}
 fun match(query:FloatArray,candidates:List<Candidate>,policy:Policy?):Match {
  val q=normalize(query);require(candidates.map{it.id}.distinct().size==candidates.size)
  require(candidates.all{it.id.isNotBlank() && it.templates.isNotEmpty()})
  if(policy==null)return Match(null,null,null,"UNCALIBRATED")
  if(candidates.isEmpty())return Match(null,null,null,"EMPTY")
  if(candidates.size>1 && policy.margin==null)return Match(null,null,null,"AMBIGUOUS")
  val ranked=candidates.map{it.id to it.templates.maxOf{v->cosine(q,v)}}.sortedByDescending{it.second}
  val first=ranked[0];val gap=if(ranked.size>1)first.second-ranked[1].second else null
  val separated=gap==null || (gap>0 && gap>=checkNotNull(policy.margin))
  val accepted=first.second>=policy.threshold && separated
  return Match(if(accepted)first.first else null,first.second,gap,if(accepted)"MATCH" else if(first.second>=policy.threshold && !separated)"AMBIGUOUS" else "UNKNOWN")
 }
}
