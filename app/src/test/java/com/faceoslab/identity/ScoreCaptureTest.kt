package com.faceoslab.identity
import org.junit.Test
import org.junit.Assert.*
class ScoreCaptureTest {
 @Test fun stoppedInflightFrameRemainsCancelled(){val c=ScoreCapture();val t=c.start();assertTrue(c.begin(t,ScoreCapture.Sample(1,0,0,0,0,"PENDING")));val rows=c.stop();assertEquals("CANCELLED_AT_STOP",rows.single().outcome);assertFalse(c.add(t,rows.single().copy(outcome="MODEL_RESULT")))}
 @Test fun configuredCancellationAndErrorsKeepBinding(){for(outcome in listOf("INPUT_ERROR","MODEL_ERROR","NO_FACE","MULTIPLE_FACES","CANCELLED_BEFORE_RUN","CANCELLED_STALE_RESULT","PENDING")){val c=ScoreCapture();val t=c.start();val s=ScoreCapture.Sample(1,0,3,-1,-1,outcome,configVersion="a".repeat(64));c.add(t,s);val r=c.stop().single();assertEquals(s.configVersion,r.configVersion);assertNull(r.pad);assertNull(r.cosine)}}
 private fun sample()=ScoreCapture.Sample(1,10,0,1,0,"MODEL_RESULT",.8,.6,null,1)
 @Test fun defaultOffAndOldTokensCannotWrite(){val c=ScoreCapture();assertNull(c.token());val old=c.start();assertTrue(c.add(old,sample()));assertEquals(1,c.stop().size);val fresh=c.start();assertFalse(c.add(old,sample()));assertTrue(c.add(fresh,sample()));assertEquals(1,c.stop().size)}
 @Test fun boundAndNoResultPreserved(){val c=ScoreCapture(1);val t=c.start();assertTrue(c.add(t,sample().copy(outcome="NO_FACE",pad=null,cosine=null)));assertFalse(c.add(t,sample()));assertTrue(c.isFull());assertEquals("NO_FACE",c.stop().single().outcome)}
 @Test fun invalidScoreRejected(){val c=ScoreCapture();val t=c.start();try{c.add(t,sample().copy(pad=Double.NaN));fail()}catch(_:IllegalArgumentException){};assertTrue(c.stop().isEmpty())}
}
