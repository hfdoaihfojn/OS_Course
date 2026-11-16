package com.faceoslab.identity
/** Boundary is exclusive. Error timestamps are observation times, never backdated to inference. */
internal object EvidenceClock {
 fun configValid(wallMs:Long,expiresMs:Long)=wallMs<expiresMs
 fun fresh(nowMs:Long,observedMs:Long,ageMs:Long)=ageMs>0 && nowMs>=observedMs && nowMs-observedMs<ageMs
 fun observedState(event:String,wallMs:Long,expiresMs:Long,nowMs:Long,observedMs:Long,ageMs:Long):String = when {
  event!="MODEL_RESULT" -> event
  !configValid(wallMs,expiresMs) -> "CONFIG_INVALID"
  !fresh(nowMs,observedMs,ageMs) -> "PAD_EXPIRED"
  else -> "EVIDENCE_CURRENT"
 }
}
