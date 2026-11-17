package com.faceoslab.ipc
/** Only the current, never-accepted registration may consume a rejection proof once. */
internal class RegistrationProof {
 private var generation=0L
 private var pending=false
 fun begin(gen:Long){check(gen>generation);generation=gen;pending=true}
 fun accepted(gen:Long){if(gen==generation)pending=false}
 fun consumeRejected(gen:Long,id:Long,mappings:Int):Boolean {
  if(!pending || gen!=generation || id!=0L || mappings!=0)return false
  pending=false;return true
 }
}
