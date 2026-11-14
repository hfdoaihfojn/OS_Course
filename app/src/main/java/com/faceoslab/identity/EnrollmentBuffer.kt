package com.faceoslab.identity

/** Explicitly armed, bounded memory only. A token rejects work started before cancel/re-arm. */
class EnrollmentBuffer {
 data class Key(val session:Long,val target:Long,val version:Long)
 private var token=0L;private var enabled=false;private var key:Key?=null;private var last=-1L
 private val samples=mutableListOf<FloatArray>()
 @Synchronized fun arm():Long {clear();enabled=true;return token}
 @Synchronized fun clear(){samples.forEach{it.fill(0f)};samples.clear();enabled=false;key=null;last=-1;token++}
 @Synchronized fun token()=token
 @Synchronized fun offer(startToken:Long,current:Key,time:Long,feature:FloatArray){
  if(!enabled || startToken!=token)return
  if(key!=null && key!=current){clear();return}
  if(samples.size>=3)return
  if(last>=0 && time-last<500)return
  key=current;samples.add(IdentityMatching.normalize(feature));last=time
 }
 @Synchronized fun invalidate(){if(key!=null)clear()}
 @Synchronized fun count()=samples.size
 @Synchronized fun ready(expectedToken:Long):Pair<Key,List<FloatArray>>?=if(enabled && token==expectedToken && samples.size==3)checkNotNull(key) to samples.map{it.copyOf()} else null
 /** Linearization point: invalidation and commit share this monitor. Never copy then commit unlocked. */
 @Synchronized fun <T> commit(expectedToken:Long,version:Long,action:(List<FloatArray>)->T):T {
  check(enabled && token==expectedToken && samples.size==3 && key?.version==version){"采样已失效"}
  try{return action(samples)}finally{clear()}
 }
 @Synchronized fun current(expectedToken:Long)=token==expectedToken
}
