package com.faceoslab.ipc
import org.junit.Assert.*
import org.junit.Test
class RegistrationProofTest {
 @Test fun onlyPendingProofOnce(){val p=RegistrationProof();p.begin(1);assertFalse(p.consumeRejected(1,0,1));assertFalse(p.consumeRejected(1,3,0));assertTrue(p.consumeRejected(1,0,0));assertFalse(p.consumeRejected(1,0,0))}
 @Test fun oldGenerationCannotReleaseNew(){val p=RegistrationProof();p.begin(1);p.begin(2);assertFalse(p.consumeRejected(1,0,0));assertTrue(p.consumeRejected(2,0,0))}
 @Test fun acceptedRegistrationCannotConsumeReject(){val p=RegistrationProof();p.begin(1);p.accepted(1);assertFalse(p.consumeRejected(1,0,0))}
}
