package com.faceoslab.camera
import org.junit.Test
import org.junit.Assert.*
class FrameReleaseTest {
 @Test fun normalClosesOnce(){var calls=0;val r=FrameRelease{calls++};assertNull(r.attempt());assertNull(r.attempt());assertEquals(1,calls)}
 @Test fun failureReturnedWithoutRetry(){var calls=0;val error=IllegalStateException("injected close failure");val r=FrameRelease{calls++;throw error};assertSame(error,r.attempt());assertNull(r.attempt());assertEquals(1,calls)}
 @Test fun terminalCanBeRecordedAfterFailure(){val events=mutableListOf<String>();val r=FrameRelease{throw IllegalStateException("injected")};val e=r.attempt();events.add(if(e==null)"DROPPED" else "FAILED_CLOSE");assertEquals(listOf("FAILED_CLOSE"),events)}
}
