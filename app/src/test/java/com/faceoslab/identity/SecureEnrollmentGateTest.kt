package com.faceoslab.identity
import org.junit.Test
import org.junit.Assert.*
class SecureEnrollmentGateTest {
 @Test fun bufferAndGateCommitOnceAfterHumanDelay(){
  var now=0L;val b=EnrollmentBuffer{now};val g=SecureEnrollmentGate{now};val token=b.arm();val k=SecureEnrollmentGate.Key(1,2,3,"config",token)
  for(t in listOf(0L,500L,1000L)){now=t;b.offer(token,EnrollmentBuffer.Key(1,2,3),t,FloatArray(512){if(it==0)1f else 0f})};assertEquals(3,b.count());g.hold(k)
  now=20_000;g.request(k);assertThrows(IllegalStateException::class.java){g.commit(k){b.commit(token,3){1}}}
  g.observe(k,true,21_000);var retained:List<FloatArray>?=null
  assertEquals(3,g.commit(k){b.commit(token,3){retained=it.toList();it.size}});assertTrue(retained!!.all{v->v.all{it==0f}})
  assertThrows(IllegalStateException::class.java){g.commit(k){b.commit(token,3){0}}}
 }
 @Test fun freshProofCannotBypassChangedBuffer(){for(change in 0..2){var now=1000L;val b=EnrollmentBuffer{now};val t=b.arm();for(at in listOf(0L,500L,1000L))b.offer(t,EnrollmentBuffer.Key(1,2,3),at,FloatArray(512){if(it==0)1f else 0f});val g=SecureEnrollmentGate{now};val k=SecureEnrollmentGate.Key(1,2,3,"config",t);g.hold(k);g.request(k);g.observe(k,true,2000);when(change){0->b.clear();1->b.arm();2->b.offer(t,EnrollmentBuffer.Key(1,9,3),1500,FloatArray(512){if(it==0)1f else 0f})};assertThrows(IllegalStateException::class.java){g.commit(k){b.commit(t,3){0}}};assertFalse(g.current(k))}}
 private val key=SecureEnrollmentGate.Key(1,1,1,"config",1)
 @Test fun humanDelayRequiresNewEvidence(){var now=0L;val g=SecureEnrollmentGate{now};g.hold(key);g.observe(key,true,1500);now=20_000;g.request(key);assertThrows(IllegalStateException::class.java){g.commit(key){"old"}};g.observe(key,true,21_000);assertEquals("saved",g.commit(key){"saved"});assertFalse(g.current(key))}
 @Test fun expiryTargetCancelAndTokenReject(){for(mode in 0..3){var now=0L;val g=SecureEnrollmentGate{now};g.hold(key);g.request(key);g.observe(key,true,50_000);when(mode){0->now=30_000;1->g.hold(key.copy(target=2));2->g.clear();3->g.hold(key.copy(token=2))};assertThrows(IllegalStateException::class.java){g.commit(key){"forbidden"}}}}
 @Test fun renewedEvidenceDoesNotExtendHumanDeadline(){var now=0L;val g=SecureEnrollmentGate{now};g.hold(key);g.request(key);now=29_999;g.observe(key,true,40_000);now=30_000;assertFalse(g.current(key))}
 @Test fun falseOrStaleEvidenceCannotCommit(){var now=0L;val g=SecureEnrollmentGate{now};g.hold(key);g.request(key);g.observe(key,true,10);now=10;assertThrows(IllegalStateException::class.java){g.commit(key){0}};g.observe(key,false,100);assertThrows(IllegalStateException::class.java){g.commit(key){0}}}
}
