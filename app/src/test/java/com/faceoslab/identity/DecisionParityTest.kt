package com.faceoslab.identity
import org.junit.Test
import org.junit.Assert.*
class DecisionParityTest {
 @Test fun sharedTemporalFixture(){
  val p=DecisionPolicy(IdentityMatching.Policy(.8,.1,"fixture"),PadStability.Policy(.9,.2,2,3000,6000,"fixture"))
  val feature=FloatArray(512){if(it==0)1f else 0f}
  val rows=javaClass.classLoader!!.getResourceAsStream("m4/decision-parity.csv")!!.bufferedReader().readLines().drop(1)
  for(line in rows){val x=line.split(',');val actual=p.evaluate(PadStability.Key(x[1].toLong(),x[2].toLong(),x[3].toLong(),x[4].toLong()),x[0].toLong(),x[5].toDouble(),feature,emptyList());assertEquals(line,x[6],actual.status.name)}
 }
}
