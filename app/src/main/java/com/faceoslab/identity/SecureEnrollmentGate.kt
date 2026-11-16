package com.faceoslab.identity
/** Separate finite human-confirmation lease from fresh PAD evidence. UI remains disabled. */
class SecureEnrollmentGate(private val now:()->Long){
 data class Key(val session:Long,val target:Long,val templates:Long,val config:String,val token:Long)
 private var key:Key?=null;private var deadline=0L;private var requested=false;private var freshUntil=0L
 @Synchronized fun clear(){key=null;deadline=0;requested=false;freshUntil=0}
 @Synchronized fun hold(k:Key){if(key==null){key=k;deadline=now()+30_000}else if(key!=k)clear()}
 @Synchronized fun current(k:Key):Boolean {if(now()>=deadline)clear();return key==k}
 @Synchronized fun request(k:Key){check(current(k));requested=true;freshUntil=0}
 @Synchronized fun observe(k:Key,live:Boolean,validUntil:Long){if(!current(k))return;if(requested)freshUntil=if(live)validUntil else 0}
 @Synchronized fun <T> commit(k:Key,action:()->T):T {check(current(k)&&requested&&now()<freshUntil){"需要新的活体证据或确认已过期"};try{return action()}finally{clear()}}
}
