package com.faceoslab.identity
import org.junit.Test
import org.junit.Assert.*
class PadStabilityTest {
 private val key=PadStability.Key(1,1,1,1)
 private fun policy()=PadStability(PadStability.Policy(.8,.2,2,100,200,"synthetic-only"))
 @Test fun uncalibratedNeverConfirms(){assertEquals(PadStability.State.INSUFFICIENT,PadStability(null).update(key,1,1.0))}
 @Test fun stableAndAlternating(){val p=policy();assertEquals(PadStability.State.INSUFFICIENT,p.update(key,0,.9));assertEquals(PadStability.State.LIVE_TENDENCY,p.update(key,50,.9));assertEquals(PadStability.State.INSUFFICIENT,p.update(key,100,.1));assertEquals(PadStability.State.ATTACK_SUSPECTED,p.update(key,150,.1))}
 @Test fun versionAndTargetChangesInvalidate(){for(k in listOf(key.copy(session=2),key.copy(target=2),key.copy(templates=2),key.copy(config=2))){val p=policy();p.update(key,0,.9);p.update(key,20,.9);assertEquals(PadStability.State.INSUFFICIENT,p.update(k,40,.9))}}
 @Test fun gapMissingAndResetInvalidate(){val p=policy();p.update(key,0,.9);p.update(key,20,.9);assertEquals(PadStability.State.INSUFFICIENT,p.update(key,200,.9));assertEquals(PadStability.State.INSUFFICIENT,p.update(key,210,null));assertEquals(PadStability.State.INSUFFICIENT,p.update(key,220,.9));p.clear();assertEquals(PadStability.State.INSUFFICIENT,p.update(key,230,.9))}
 @Test fun softmaxStableAndClassOne(){assertEquals(1.0/3,PadStability.liveProbability(floatArrayOf(10000f,10000f,10000f)),1e-9);assertTrue(PadStability.liveProbability(floatArrayOf(-10000f,10000f,0f))>.999);assertThrows(IllegalArgumentException::class.java){PadStability.liveProbability(floatArrayOf(Float.NaN,0f,0f))}}
}
