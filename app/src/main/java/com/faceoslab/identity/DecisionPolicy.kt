package com.faceoslab.identity

/** No production thresholds. A paired, versioned calibration is required to enable decisions. */
class DecisionPolicy(
 private val identity:IdentityMatching.Policy?=null,
 pad:PadStability.Policy?=null
) {
 init {require((identity==null)==(pad==null));require(identity==null || identity.version==pad!!.version)}
 private val temporal=PadStability(pad)
 enum class Status { UNCALIBRATED, INSUFFICIENT, ATTACK_SUSPECTED, UNKNOWN, UNCERTAIN, MATCH }
 data class Result(val status:Status,val identityId:String?=null,val score:Double?=null)
 fun clear()=temporal.clear()
 fun evaluate(key:PadStability.Key,timeMs:Long,liveProbability:Double?,feature:FloatArray,candidates:List<IdentityMatching.Candidate>):Result {
  if(identity==null)return Result(Status.UNCALIBRATED)
  return when(temporal.update(key,timeMs,liveProbability)){
   PadStability.State.INSUFFICIENT->Result(Status.INSUFFICIENT)
   PadStability.State.ATTACK_SUSPECTED->Result(Status.ATTACK_SUSPECTED)
   PadStability.State.LIVE_TENDENCY->{val match=IdentityMatching.match(feature,candidates,identity)
    if(match.id==null)Result(if(match.reason=="AMBIGUOUS")Status.UNCERTAIN else Status.UNKNOWN,score=match.score) else Result(Status.MATCH,match.id,match.score)
   }
  }
 }
}
