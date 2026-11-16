package com.faceoslab.identity
import org.junit.Test
import org.junit.Assert.*
class EnrollmentBufferTest {
 @Test fun expiringEvidenceInvalidatesReviewAndSave(){
  var time=0L;val b=EnrollmentBuffer{time};val token=b.arm()
  repeat(3){b.offer(token,EnrollmentBuffer.Key(1,1,0),it*500L,FloatArray(512){i->if(i==0)1f else 0f},2000)}
  time=1999;assertNotNull(b.ready(token));time=2000;assertNull(b.ready(token));assertFalse(b.current(token))
  assertThrows(IllegalStateException::class.java){b.commit(token,0){fail("expired save")}}
 }
 @Test fun expiredOfferCannotReviveSamples(){val b=EnrollmentBuffer{100L};val token=b.arm();b.offer(token,EnrollmentBuffer.Key(1,1,0),0,FloatArray(512){if(it==0)1f else 0f},100);assertFalse(b.current(token));assertEquals(0,b.count())}
 @Test fun oldExpiredOfferCannotCancelNewGeneration(){val b=EnrollmentBuffer{100L};val old=b.arm();val fresh=b.arm();b.offer(old,EnrollmentBuffer.Key(1,1,0),0,FloatArray(512){if(it==0)1f else 0f},50);assertTrue(b.current(fresh));b.offer(fresh,EnrollmentBuffer.Key(1,1,0),100,FloatArray(512){if(it==0)1f else 0f},500);assertEquals(1,b.count())}
 private val key=EnrollmentBuffer.Key(1,1,0)
 private fun feature()=FloatArray(512){if(it==0)1f else 0f}
 @Test fun explicitArmThreeSpacedSamples(){val b=EnrollmentBuffer();b.offer(b.token(),key,0,feature());assertEquals(0,b.count());val token=b.arm();b.offer(token,key,0,feature());b.offer(token,key,100,feature());assertEquals(1,b.count());b.offer(token,key,500,feature());b.offer(token,key,1000,feature());assertEquals(3,b.ready(token)!!.second.size)}
 @Test fun oldWorkCannotJoinRearmedCapture(){val b=EnrollmentBuffer();val old=b.arm();val new=b.arm();b.offer(old,key,100,feature());assertEquals(0,b.count());b.offer(new,key,200,feature());assertEquals(1,b.count())}
 @Test fun targetVersionSessionChangeCancels(){for(changed in listOf(key.copy(session=2),key.copy(target=2),key.copy(version=2))){val b=EnrollmentBuffer();val token=b.arm();b.offer(token,key,0,feature());b.offer(token,changed,500,feature());assertEquals(0,b.count());assertNull(b.ready(token))}}
 @Test fun clearInvalidatesReadyAndCopiesIndependent(){val b=EnrollmentBuffer();val token=b.arm();repeat(3){b.offer(token,key,it*500L,feature())};val copy=b.ready(token)!!.second;copy[0][0]=0f;assertEquals(1f,b.ready(token)!!.second[0][0]);b.clear();assertNull(b.ready(token));assertEquals(0,b.count())}
 @Test fun lostTargetInvalidatesPendingConfirmation(){val b=EnrollmentBuffer();val token=b.arm();repeat(3){b.offer(token,key,it*500L,feature())};b.invalidate();assertNull(b.ready(token))}
 @Test fun commitRejectsStaleTokenAndVersion(){val b=EnrollmentBuffer();val token=b.arm();repeat(3){b.offer(token,key,it*500L,feature())};assertThrows(IllegalStateException::class.java){b.commit(token,1){error("must not run")}};b.arm();assertThrows(IllegalStateException::class.java){b.commit(token,0){error("must not run")}}}
 @Test fun commitFailureWipesOwnedSamples(){val b=EnrollmentBuffer();val token=b.arm();repeat(3){b.offer(token,key,it*500L,feature())};var owned=listOf<FloatArray>();assertThrows(IllegalArgumentException::class.java){b.commit(token,0){owned=it;throw IllegalArgumentException("failure")}};assertTrue(owned.all{v->v.all{it==0f}});assertEquals(0,b.count());assertFalse(b.current(token))}
 @Test fun successfulCommitCannotRepeat(){val b=EnrollmentBuffer();val token=b.arm();repeat(3){b.offer(token,key,it*500L,feature())};assertEquals("saved",b.commit(token,0){"saved"});assertThrows(IllegalStateException::class.java){b.commit(token,0){"duplicate"}}}
 @Test fun invalidationBeforeCommitRejectsAndCommitBeforeInvalidationSerializes(){
  fun fill(b:EnrollmentBuffer):Long {val t=b.arm();repeat(3){b.offer(t,key,it*500L,feature())};return t}
  val cancelled=EnrollmentBuffer();val stale=fill(cancelled);cancelled.invalidate();assertThrows(IllegalStateException::class.java){cancelled.commit(stale,0){"forbidden"}}
  val b=EnrollmentBuffer();val token=fill(b);val entered=java.util.concurrent.CountDownLatch(1);val release=java.util.concurrent.CountDownLatch(1)
  val pool=java.util.concurrent.Executors.newFixedThreadPool(2)
  try{val save=pool.submit<String>{b.commit(token,0){entered.countDown();check(release.await(3,java.util.concurrent.TimeUnit.SECONDS));"committed"}}
   assertTrue(entered.await(3,java.util.concurrent.TimeUnit.SECONDS));val clear=pool.submit{b.clear()}
   release.countDown();assertEquals("committed",save.get(3,java.util.concurrent.TimeUnit.SECONDS));clear.get(3,java.util.concurrent.TimeUnit.SECONDS);assertFalse(b.current(token));assertEquals(0,b.count())
  }finally{release.countDown();pool.shutdownNow()}
 }
}
