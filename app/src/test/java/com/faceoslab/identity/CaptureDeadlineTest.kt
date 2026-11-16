package com.faceoslab.identity
import org.junit.Test
import org.junit.Assert.*
class CaptureDeadlineTest {
 @Test fun boundaryAndDelayedCallback(){val d=CaptureDeadline();d.arm("a",100);assertEquals(1L,d.remaining("a",15099));assertEquals(0L,d.remaining("a",15100));assertEquals(0L,d.remaining("a",18000))}
 @Test fun stoppedCallbackCannotStopNewAttempt(){val d=CaptureDeadline();d.arm("a",0);d.cancel();d.arm("b",1000);assertNull(d.remaining("a",16000));assertEquals(1L,d.remaining("b",15999))}
 @Test fun cancelledAttemptStaysInactive(){val d=CaptureDeadline();d.arm("a",0);d.cancel();assertNull(d.remaining("a",20000))}
 @Test fun cannotOverwriteActiveDeadline(){val d=CaptureDeadline();d.arm("a",0);try{d.arm("b",1);fail()}catch(_:IllegalStateException){};assertEquals(14999L,d.remaining("a",1))}
}
