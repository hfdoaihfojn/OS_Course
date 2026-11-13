package com.faceoslab.identity
import org.junit.Test
import org.junit.Assert.*
class DecisionPolicyTest {
 private val key=PadStability.Key(1,1,1,1)
 private fun vector(i:Int)=FloatArray(512){if(it==i)1f else 0f}
 private val known=listOf(IdentityMatching.Candidate("synthetic",listOf(vector(0))))
 private fun policy()=DecisionPolicy(IdentityMatching.Policy(.8,.1,"synthetic-only"),PadStability.Policy(.8,.2,2,100,200,"synthetic-only"))
 @Test fun noCalibrationNeverIdentifies(){val p=DecisionPolicy();for(t in 0L..3L){val r=p.evaluate(key,t,1.0,vector(0),known);assertEquals(DecisionPolicy.Status.UNCALIBRATED,r.status);assertNull(r.identityId)}}
 @Test fun liveEvidencePrecedesIdentity(){val p=policy();assertEquals(DecisionPolicy.Status.INSUFFICIENT,p.evaluate(key,0,.9,vector(0),known).status);assertEquals("synthetic",p.evaluate(key,20,.9,vector(0),known).identityId)}
 @Test fun attackImmediatelyRevokesOldIdentity(){val p=policy();p.evaluate(key,0,.9,vector(0),known);p.evaluate(key,20,.9,vector(0),known);val first=p.evaluate(key,40,.1,vector(0),known);assertNull(first.identityId);assertEquals(DecisionPolicy.Status.INSUFFICIENT,first.status);assertEquals(DecisionPolicy.Status.ATTACK_SUSPECTED,p.evaluate(key,60,.1,vector(0),known).status)}
 @Test fun unknownAndEmptyCannotIdentify(){for(c in listOf(known,emptyList())){val p=policy();p.evaluate(key,0,.9,vector(1),c);val r=p.evaluate(key,20,.9,vector(1),c);assertEquals(DecisionPolicy.Status.UNKNOWN,r.status);assertNull(r.identityId)}}
 @Test fun interruptionsAndVersionsInvalidate(){for(next in listOf(key.copy(session=2),key.copy(target=2),key.copy(templates=2),key.copy(config=2))){val p=policy();p.evaluate(key,0,.9,vector(0),known);p.evaluate(key,20,.9,vector(0),known);assertNull(p.evaluate(next,40,.9,vector(0),known).identityId)}
  val p=policy();p.evaluate(key,0,.9,vector(0),known);p.evaluate(key,20,.9,vector(0),known);assertNull(p.evaluate(key,200,.9,vector(0),known).identityId);p.clear();assertNull(p.evaluate(key,210,.9,vector(0),known).identityId)
 }
 @Test fun partialOrMixedCalibrationRejected(){assertThrows(IllegalArgumentException::class.java){DecisionPolicy(IdentityMatching.Policy(.8,.1,"a"),null)};assertThrows(IllegalArgumentException::class.java){DecisionPolicy(IdentityMatching.Policy(.8,.1,"a"),PadStability.Policy(.8,.2,2,100,200,"b"))}}
}
