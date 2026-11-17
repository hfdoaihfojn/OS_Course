package com.faceoslab
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.ipc.*
import android.os.Process
import org.junit.Test
import org.junit.Assert.*
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
class M5aProtocolTest {
 @Test fun gatewayHandshakeWorkFailureAndUnbind(){
  val ins=InstrumentationRegistry.getInstrumentation();val context=ins.targetContext
  val queue=LinkedBlockingQueue<ProtocolEvent>();val events=mutableListOf<ProtocolEvent>()
  lateinit var g:RemoteGateway
  fun await(state:String,id:Long?=null):ProtocolEvent{
   val deadline=System.nanoTime()+TimeUnit.SECONDS.toNanos(10)
   while(System.nanoTime()<deadline){val e=queue.poll(200,TimeUnit.MILLISECONDS)?:continue;events.add(e);if(e.state==state && (id==null||e.requestId==id))return e}
   throw AssertionError("Missing $state id=$id observed="+events.map{it.state})
  }
  try{
   ins.runOnMainSync{g=RemoteGateway(context){queue.add(it)};g.bind()}
   val ready=await("READY");assertEquals(1,ready.value);assertNotEquals(Process.myPid(),ready.pid)
   var id=0L;ins.runOnMainSync{id=g.submit(7,100)}
   val accepted=await("ACCEPTED",id);val running=await("RUNNING",id);val result=await("RESULT",id)
   assertEquals(events.last{it.state=="SENT"&&it.requestId==id}.sentNs,accepted.sentNs)
   assertEquals(15,result.value);assertEquals(ready.pid,result.pid);assertNotEquals(result.pid,running.tid);assertNotEquals(accepted.tid,running.tid)
   assertTrue(result.sentNs<=accepted.eventNs && accepted.eventNs<=running.eventNs && running.eventNs<=result.eventNs && result.eventNs<=result.receivedNs)
   var busyId=0L;ins.runOnMainSync{id=g.submit(4,300);busyId=g.submit(5)};await("LOCAL_BUSY",busyId);await("RESULT",id)
   ins.runOnMainSync{id=g.submit(1,0,true)};await("FAILED_TEST",id)
   ins.runOnMainSync{id=g.submit(1001)};await("INVALID_REQUEST",id)
   ins.runOnMainSync{id=g.submit(1,500)};await("ACCEPTED",id)
   ins.runOnMainSync{g.close()};await("CANCELLED_UNBIND",id);await("UNBOUND")
   ins.runOnMainSync{id=g.submit(1)};await("UNAVAILABLE",id)
   // No automatic rebind. Explicitly create a fresh session for version failure.
   ins.runOnMainSync{g.bind(999)};await("VERSION_MISMATCH")
  }finally{
   ins.runOnMainSync{try{g.close()}catch(_:UninitializedPropertyAccessException){}}
   val arr=JSONArray();events.forEach{e->arr.put(JSONObject().put("session",e.session).put("id",e.requestId).put("state",e.state).put("value",e.value).put("sent_ns",e.sentNs).put("event_ns",e.eventNs).put("received_ns",e.receivedNs).put("pid",e.pid).put("tid",e.tid))}
   File(context.filesDir,"m5a-protocol-test.json").writeText(JSONObject().put("engine","deterministic integer test; no models").put("client_pid",Process.myPid()).put("events",arr).toString())
  }
 }
}
