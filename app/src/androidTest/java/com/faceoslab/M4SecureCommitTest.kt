package com.faceoslab
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.identity.*
import org.junit.Test
import org.junit.Assert.*
import java.util.UUID
import java.security.KeyStore

/** Synthetic component integration, not a BusinessPipeline/camera or production policy test. */
class M4SecureCommitTest {
 @Test fun freshTemporalEvidenceCommitsEncryptedTemplatesAndStaleVersionRejects(){
  val context=InstrumentationRegistry.getInstrumentation().targetContext
  val name="secure-test-${UUID.randomUUID()}.db"
  var now=0L
  val vector=FloatArray(512){if(it==0)1f else 0f}
  try{IdentityRepository.isolated(context,name).use{repo->
   for(stale in listOf(false,true)){
    val b=EnrollmentBuffer{now};val gate=SecureEnrollmentGate{now};val token=b.arm();val version=repo.version()
    val k=SecureEnrollmentGate.Key(1,1,version,"synthetic-only",token)
    val start=now
    for(offset in listOf(0L,500L,1000L)){now=start+offset;b.offer(token,EnrollmentBuffer.Key(1,1,version),now,vector)}
    gate.hold(k);now+=10_000;gate.request(k)
    val policy=DecisionPolicy(IdentityMatching.Policy(.8,.1,"synthetic-only"),PadStability.Policy(.8,.2,2,1500,3000,"synthetic-only"))
    val padKey=PadStability.Key(1,1,version,0)
    val first=policy.evaluate(padKey,now,.99,vector,emptyList());assertEquals(DecisionPolicy.Status.INSUFFICIENT,first.status)
    gate.observe(k,false,now+1500)
    assertThrows(IllegalStateException::class.java){gate.commit(k){repo.save("forbidden",listOf(vector),"synthetic-contract",version)}}
    now+=500;assertEquals(DecisionPolicy.Status.UNKNOWN,policy.evaluate(padKey,now,.99,vector,emptyList()).status)
    gate.observe(k,true,now+1500)
    if(stale)repo.save("concurrent",listOf(vector),"synthetic-contract",version)
    val before=repo.summaries().size
    if(stale){assertThrows(IllegalStateException::class.java){gate.commit(k){b.commit(token,version){repo.save("stale",it,"synthetic-contract",version)}}};assertEquals(before,repo.summaries().size)}
    else{gate.commit(k){b.commit(token,version){repo.save("synthetic",it,"synthetic-contract",version)}};assertEquals(before+1,repo.summaries().size)}
    assertFalse(gate.current(k));assertEquals(0,b.count())
    val snapshot=repo.snapshot("synthetic-contract")
    try{assertTrue(snapshot.entries.all{e->e.templates.all{it.size==512 && it[0]==1f}})}finally{snapshot.entries.forEach{e->e.templates.forEach{it.fill(0f)}}}
   }
  }}finally{vector.fill(0f);context.deleteDatabase(name);KeyStore.getInstance("AndroidKeyStore").apply{load(null);deleteEntry("faceos-test-$name")}}
 }
}
