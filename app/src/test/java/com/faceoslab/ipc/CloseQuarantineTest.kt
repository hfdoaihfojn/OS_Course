package com.faceoslab.ipc
import org.junit.Assert.*
import org.junit.Test
class CloseQuarantineTest {
 @Test fun failedReferencesSurviveAndOnlySuccessfulClosesRemoveThem() {
  val q=CloseQuarantine<Any>();val a=Any();val b=Any()
  repeat(2){ assertFalse(q.closeOrRetain(a){throw IllegalStateException()}) }
  assertFalse(q.closeOrRetain(b){throw IllegalStateException()});assertEquals(2,q.size())
  assertFalse(q.retry{if(it===b)throw IllegalStateException()});assertEquals(1,q.size())
  assertTrue(q.retry{});assertEquals(0,q.size())
 }
}
