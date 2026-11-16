package com.faceoslab.identity
import org.junit.Test
import org.junit.Assert.*
class EvidenceClockTest {
 @Test fun sharedExpiryAndObservationFixture(){javaClass.classLoader!!.getResourceAsStream("m4/evidence-clock.csv")!!.bufferedReader().use{it.readLines()}.drop(1).forEach{line->val x=line.split(',');assertEquals(line,x[6],EvidenceClock.observedState(x[0],x[1].toLong(),x[2].toLong(),x[3].toLong(),x[4].toLong(),x[5].toLong()))}}
}
