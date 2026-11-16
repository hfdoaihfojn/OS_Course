package com.faceoslab
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.identity.*
import org.junit.Test
import org.junit.Assert.*
import java.util.UUID
class M4CaptureContractTest {
 @Test fun configuredNullOutcomesSurvivePrivateSerialization(){
  val context=InstrumentationRegistry.getInstrumentation().targetContext
  val digest="a".repeat(64);val capture=ScoreCapture();val token=capture.start()
  listOf("NO_FACE","MULTIPLE_FACES","NO_RESULT","INPUT_ERROR","MODEL_ERROR","CANCELLED_BEFORE_RUN","CANCELLED_STALE_RESULT","PENDING").forEachIndexed{i,outcome->capture.add(token,ScoreCapture.Sample(i.toLong(),i.toLong(),1,-1,-1,outcome,configVersion=digest))}
  val file=ScoreCaptureStore.save(context,UUID.randomUUID().toString(),capture.stop(),"TEST",cameraSession=UUID.randomUUID().toString(),syntheticOnly=true)
  try{val rows=org.json.JSONObject(file.readText()).getJSONArray("rows");assertEquals(8,rows.length());for(i in 0 until rows.length()){assertEquals(digest,rows.getJSONObject(i).getString("config_version"));assertTrue(rows.getJSONObject(i).isNull("pad"))};assertEquals("CANCELLED_AT_STOP",rows.getJSONObject(7).getString("outcome"))}
  finally{file.delete();java.io.File(context.filesDir,"m4-private-maps/${file.name}").delete()}
 }

 @Test fun privateStorePreservesAttemptSessionConfigAndCancellation(){
  val context=InstrumentationRegistry.getInstrumentation().targetContext
  val session=UUID.randomUUID().toString();val attempt=UUID.randomUUID().toString();val alias=UUID.randomUUID().toString();val localId=UUID.randomUUID().toString()
  val c=ScoreCapture();val t=c.start()
  c.begin(t,ScoreCapture.Sample(1,10,3,1,8,"PENDING"));c.add(t,ScoreCapture.Sample(1,100,3,1,8,"MODEL_RESULT",.99,.8,null,1,"unconfigured",alias))
  c.add(t,ScoreCapture.Sample(2,200,3,1,8,"MODEL_RESULT",.99,.8,null,1,"unconfigured",alias))
  c.begin(t,ScoreCapture.Sample(3,300,3,1,8,"PENDING"));val rows=c.stop();assertEquals("CANCELLED_AT_STOP",rows.last().outcome)
  val file=ScoreCaptureStore.save(context,attempt,rows,"USER_STOP",cameraSession=session,candidateMap=mapOf(alias to localId),syntheticOnly=true,captureEndMs=500)
  try{
   val data=org.json.JSONObject(file.readText());assertEquals(500L,data.getLong("capture_end_ms"));assertEquals(2,data.getInt("contract_revision"));assertEquals(session,data.getString("session"));assertEquals(attempt,data.getString("attempt"));assertNotEquals(attempt,data.getString("file_id"));assertTrue(data.getBoolean("synthetic_only"))
   java.io.File(context.filesDir,"m4-contract-test.json").writeText(data.toString())
   java.io.File(context.filesDir,"m4-contract-map-test.json").writeText(java.io.File(context.filesDir,"m4-private-maps/${file.name}").readText())
  }finally{file.delete();java.io.File(context.filesDir,"m4-private-maps/${file.name}").delete()}
 }
}
