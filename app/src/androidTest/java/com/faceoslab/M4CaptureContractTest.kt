package com.faceoslab
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.identity.*
import org.junit.Test
import org.junit.Assert.*
import java.util.UUID
class M4CaptureContractTest {
 @Test fun privateStorePreservesAttemptSessionConfigAndCancellation(){
  val context=InstrumentationRegistry.getInstrumentation().targetContext
  val session=UUID.randomUUID().toString();val attempt=UUID.randomUUID().toString();val alias=UUID.randomUUID().toString();val localId=UUID.randomUUID().toString()
  val c=ScoreCapture();val t=c.start()
  c.begin(t,ScoreCapture.Sample(1,10,3,1,8,"PENDING"));c.add(t,ScoreCapture.Sample(1,100,3,1,8,"MODEL_RESULT",.99,.8,null,1,"unconfigured",alias))
  c.add(t,ScoreCapture.Sample(2,200,3,1,8,"MODEL_RESULT",.99,.8,null,1,"unconfigured",alias))
  c.begin(t,ScoreCapture.Sample(3,300,3,1,8,"PENDING"));val rows=c.stop();assertEquals("CANCELLED_AT_STOP",rows.last().outcome)
  val file=ScoreCaptureStore.save(context,attempt,rows,"USER_STOP",cameraSession=session,candidateMap=mapOf(alias to localId),syntheticOnly=true)
  try{
   val data=org.json.JSONObject(file.readText());assertEquals(2,data.getInt("contract_revision"));assertEquals(session,data.getString("session"));assertEquals(attempt,data.getString("attempt"));assertNotEquals(attempt,data.getString("file_id"));assertTrue(data.getBoolean("synthetic_only"))
   java.io.File(context.filesDir,"m4-contract-test.json").writeText(data.toString())
  }finally{file.delete();java.io.File(context.filesDir,"m4-private-maps/${file.name}").delete()}
 }
}
