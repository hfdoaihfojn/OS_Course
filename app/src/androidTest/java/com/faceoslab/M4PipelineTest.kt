package com.faceoslab
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.identity.*
import com.faceoslab.camera.ScrfdDetector
import com.faceoslab.core.inference.ModelPreprocessing.Rgb
import org.junit.Test
import org.junit.Assert.*
class M4PipelineTest {
 @Test fun syntheticSingleFaceStagesAndNoFaceMultiFaceReset(){
  val context=InstrumentationRegistry.getInstrumentation().targetContext
  val image=Rgb(160,128,ByteArray(160*128*3){(it%251).toByte()})
  val face=ScrfdDetector.Face(.9f,floatArrayOf(20f,25f,100f,110f),FaceAlignment.reference().map{it.toFloat()}.toFloatArray())
  val events=mutableListOf<String>()
  val name="pipeline-${java.util.UUID.randomUUID()}.db"
  try{IdentityRepository.isolated(context,name).use{repository->BusinessPipeline(context,repository).use{p->
   val first=p.process(image,listOf(face),1,1000){events.add(it)}
   assertNull(first.scores)
   val captured=p.process(image,listOf(face),1,1050,collectScores=true){}
   assertNotNull(captured.scores);assertTrue(captured.scores!!.pad!! in 0.0..1.0);assertNull(captured.scores!!.cosine)
   assertEquals(listOf("PAD_START","PAD_END","EMBED_START","EMBED_END"),events);assertTrue(first.text.contains("未标定"));assertTrue(p.isCurrent(first))
   assertTrue(p.process(image,listOf(face,face),1,1100){}.text.contains("多人"))
   assertEquals("无人脸",p.process(image,emptyList(),1,1200){}.text)
   assertTrue(p.process(image,listOf(face),2,1300){}.text.contains("未标定"))
  }}}finally{context.deleteDatabase(name);java.security.KeyStore.getInstance("AndroidKeyStore").apply{load(null);deleteEntry("faceos-test-$name")}}
 }
 @Test fun samplingInvalidatesOnFailureGapSessionAndTemplateChange(){
  val context=InstrumentationRegistry.getInstrumentation().targetContext
  val name="pipeline-fault-${java.util.UUID.randomUUID()}.db"
  val image=Rgb(160,128,ByteArray(160*128*3){(it%251).toByte()})
  val face=ScrfdDetector.Face(.9f,floatArrayOf(20f,25f,100f,110f),FaceAlignment.reference().map{it.toFloat()}.toFloatArray())
  val contract=listOf("edgeface_xxs","minifas_v2").joinToString("|"){id->org.json.JSONObject(context.assets.open("m4/$id.json").bufferedReader().use{it.readText()}).getString("onnx_sha256")}+"|alignment-similarity-rgb112-v1"
  try{IdentityRepository.isolated(context,name).use{r->BusinessPipeline(context,r).use{p->
   fun sample(time:Long):BusinessPipeline.Result {p.enrollment.arm();return p.process(image,listOf(face),1,time){}}
   sample(1000);assertEquals(1,p.enrollment.count())
   assertThrows(IllegalArgumentException::class.java){p.process(image,listOf(face.copy(points=FloatArray(10))),1,1100){}}
   assertEquals(0,p.enrollment.count())
   sample(2000);assertEquals(1,p.enrollment.count())
   assertThrows(IllegalStateException::class.java){p.process(image,listOf(face),1,2100){if(it=="PAD_START")throw IllegalStateException("injected stage failure")}}
   assertEquals(0,p.enrollment.count())
   sample(3000);p.process(image,listOf(face),1,5001){};assertEquals(0,p.enrollment.count())
   sample(6000);p.process(image,listOf(face),2,6100){};assertEquals(0,p.enrollment.count())
   val old=sample(7000)
   val id=r.save("synthetic",listOf(FloatArray(512){if(it==0)1f else 0f}),contract,old.templateVersion)
   assertFalse(p.isCurrent(old));p.process(image,listOf(face),1,7600){};assertEquals(0,p.enrollment.count())
   val after=sample(8000);assertTrue(p.isCurrent(after));r.delete(id);assertFalse(p.isCurrent(after))
  }}}finally{context.deleteDatabase(name);java.security.KeyStore.getInstance("AndroidKeyStore").apply{load(null);deleteEntry("faceos-test-$name")}}
 }
}
