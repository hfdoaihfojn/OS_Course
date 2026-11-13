package com.faceoslab.identity
import org.junit.Test
import org.junit.Assert.*
class EnrollmentBufferTest {
 private val key=EnrollmentBuffer.Key(1,1,0)
 private fun feature()=FloatArray(512){if(it==0)1f else 0f}
 @Test fun explicitArmThreeSpacedSamples(){val b=EnrollmentBuffer();b.offer(b.token(),key,0,feature());assertEquals(0,b.count());val token=b.arm();b.offer(token,key,0,feature());b.offer(token,key,100,feature());assertEquals(1,b.count());b.offer(token,key,500,feature());b.offer(token,key,1000,feature());assertEquals(3,b.ready(token)!!.second.size)}
 @Test fun oldWorkCannotJoinRearmedCapture(){val b=EnrollmentBuffer();val old=b.arm();val new=b.arm();b.offer(old,key,100,feature());assertEquals(0,b.count());b.offer(new,key,200,feature());assertEquals(1,b.count())}
 @Test fun targetVersionSessionChangeCancels(){for(changed in listOf(key.copy(session=2),key.copy(target=2),key.copy(version=2))){val b=EnrollmentBuffer();val token=b.arm();b.offer(token,key,0,feature());b.offer(token,changed,500,feature());assertEquals(0,b.count());assertNull(b.ready(token))}}
 @Test fun clearInvalidatesReadyAndCopiesIndependent(){val b=EnrollmentBuffer();val token=b.arm();repeat(3){b.offer(token,key,it*500L,feature())};val copy=b.ready(token)!!.second;copy[0][0]=0f;assertEquals(1f,b.ready(token)!!.second[0][0]);b.clear();assertNull(b.ready(token));assertEquals(0,b.count())}
 @Test fun lostTargetInvalidatesPendingConfirmation(){val b=EnrollmentBuffer();val token=b.arm();repeat(3){b.offer(token,key,it*500L,feature())};b.invalidate();assertNull(b.ready(token))}
}
