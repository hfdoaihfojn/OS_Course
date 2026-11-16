package com.faceoslab.identity
import org.junit.Test
import org.junit.Assert.*
class SecureEnrollmentGateTest {
 private val key=SecureEnrollmentGate.Key(1,1,1,"config",1)
 @Test fun humanDelayRequiresNewEvidence(){var now=0L;val g=SecureEnrollmentGate{now};g.hold(key);g.observe(key,true,1500);now=20_000;g.request(key);assertThrows(IllegalStateException::class.java){g.commit(key){"old"}};g.observe(key,true,21_000);assertEquals("saved",g.commit(key){"saved"});assertFalse(g.current(key))}
 @Test fun expiryTargetCancelAndTokenReject(){for(mode in 0..3){var now=0L;val g=SecureEnrollmentGate{now};g.hold(key);g.request(key);g.observe(key,true,50_000);when(mode){0->now=30_000;1->g.hold(key.copy(target=2));2->g.clear();3->g.hold(key.copy(token=2))};assertThrows(IllegalStateException::class.java){g.commit(key){"forbidden"}}}}
 @Test fun renewedEvidenceDoesNotExtendHumanDeadline(){var now=0L;val g=SecureEnrollmentGate{now};g.hold(key);g.request(key);now=29_999;g.observe(key,true,40_000);now=30_000;assertFalse(g.current(key))}
 @Test fun falseOrStaleEvidenceCannotCommit(){var now=0L;val g=SecureEnrollmentGate{now};g.hold(key);g.request(key);g.observe(key,true,10);now=10;assertThrows(IllegalStateException::class.java){g.commit(key){0}};g.observe(key,false,100);assertThrows(IllegalStateException::class.java){g.commit(key){0}}}
}
