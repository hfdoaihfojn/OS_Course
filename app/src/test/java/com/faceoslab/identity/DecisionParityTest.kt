package com.faceoslab.identity
import org.junit.Test
import org.junit.Assert.*
class DecisionParityTest {
 @Test fun sharedTemporalFixture(){
  val p=DecisionPolicy(IdentityMatching.Policy(.8,.1,"fixture"),PadStability.Policy(.9,.2,2,3000,6000,"fixture"))
  val feature=FloatArray(512){if(it==0)1f else 0f}
  val rows=javaClass.classLoader!!.getResourceAsStream("m4/decision-parity.csv")!!.bufferedReader().readLines().drop(1)
  for(line in rows){val x=line.split(',');val count=x[7].toInt();val candidates=(0 until count).map{i->val score=x[8].toDouble()-(if(i==1)x[9].toDouble() else 0.0);val v=FloatArray(512);v[0]=score.toFloat();v[1]=kotlin.math.sqrt(1-score*score).toFloat();IdentityMatching.Candidate(i.toString(),listOf(v))};val actual=p.evaluate(PadStability.Key(x[1].toLong(),x[2].toLong(),x[3].toLong(),x[4].toLong()),x[0].toLong(),x[5].toDouble(),feature,candidates);assertEquals(line,x[6],actual.status.name)}
 }
}
