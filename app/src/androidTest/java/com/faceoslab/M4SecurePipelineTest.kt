package com.faceoslab
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.identity.*
import com.faceoslab.camera.ScrfdDetector
import com.faceoslab.core.inference.ModelPreprocessing.Rgb
import org.junit.Test
import org.junit.Assert.*
import java.util.UUID
import java.security.KeyStore

/** Real model execution + synthetic decision scores/clock/config. Not real PAD accuracy. */
class M4SecurePipelineTest {
 @Test fun pipelineSamplesReviewsRevalidatesAndRejectsInvalidation(){
  val context=InstrumentationRegistry.getInstrumentation().targetContext
  val name="secure-pipeline-${UUID.randomUUID()}.db"
  var now=0L;var wall=100L
  val version="b".repeat(64)
  val policy=DecisionPolicy(IdentityMatching.Policy(.8,.1,version),PadStability.Policy(.8,.2,2,1500,3000,version))
  val config=PolicyConfiguration.Loaded(policy,version,100000,"synthetic-only",1500)
  val image=Rgb(160,128,ByteArray(160*128*3){(it%251).toByte()})
  val face=ScrfdDetector.Face(.9f,floatArrayOf(20f,25f,100f,110f),FaceAlignment.reference().map{it.toFloat()}.toFloatArray())
  try{IdentityRepository.isolated(context,name).use{repo->BusinessPipeline.synthetic(context,repo,BusinessPipeline.SyntheticFixture(config,{now},{wall},{.99})).use{p->
   fun tick():BusinessPipeline.Result {now+=500;return p.process(image,listOf(face),1,now,collectScores=true){}}
   fun ready():BusinessPipeline.Review {p.reset();p.enrollment.arm();repeat(4){tick()};assertEquals(3,p.enrollment.count());return p.review(p.enrollment.token())}
   val review=ready();assertTrue(p.isCurrent(review));assertEquals(version,p.policyVersion())
   repeat(10){tick()} // Human waits while stream remains active; no artificial gap.
   p.requestSecureSave(review)
   assertThrows(IllegalStateException::class.java){p.save(review,"too-early",false)}
   tick();assertThrows(IllegalStateException::class.java){p.save(review,"one-frame",false)}
   val fresh=tick();assertEquals(version,fresh.scores!!.configVersion)
   p.save(review,"synthetic-only",false);assertEquals(1,repo.summaries().size)
   assertThrows(IllegalStateException::class.java){p.save(review,"duplicate",false)}
   val stopped=ready();p.requestSecureSave(stopped);p.reset();assertFalse(p.isCurrent(stopped));assertThrows(IllegalStateException::class.java){p.save(stopped,"stopped",false)}
   val changed=ready();repo.delete(repo.summaries().single().id);assertFalse(p.isCurrent(changed));assertThrows(IllegalStateException::class.java){p.requestSecureSave(changed)}
   val expired=ready();wall=100000;assertFalse(p.isCurrent(expired));assertThrows(IllegalStateException::class.java){p.requestSecureSave(expired)};assertThrows(IllegalStateException::class.java){p.save(expired,"expired",false)};assertTrue(repo.summaries().isEmpty())
  }}}finally{context.deleteDatabase(name);KeyStore.getInstance("AndroidKeyStore").apply{load(null);deleteEntry("faceos-test-$name")}}
 }
}
