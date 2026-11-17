package com.faceoslab.ipc

/** Failed close retains a strong reference; retry removes only confirmed successes. */
internal class CloseQuarantine<T: Any> {
 private val retained = mutableListOf<T>()
 @Synchronized fun closeOrRetain(value:T, close:(T)->Unit):Boolean {
  return try { close(value); true } catch(_:Exception) {
   if(retained.none { it === value }) retained.add(value)
   false
  }
 }
 @Synchronized fun retry(close:(T)->Unit):Boolean {
  val it=retained.iterator()
  while(it.hasNext()) { val value=it.next(); try { close(value); it.remove() } catch(_:Exception) {} }
  return retained.isEmpty()
 }
 @Synchronized fun size()=retained.size
}
