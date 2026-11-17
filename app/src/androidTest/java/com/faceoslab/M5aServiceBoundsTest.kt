package com.faceoslab
import android.content.*
import android.os.IBinder
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.ipc.*
import org.junit.Test
import org.junit.Assert.*
import java.util.UUID
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
class M5aServiceBoundsTest {
 @Test fun serviceRejectsBusyAndMalformedRequests(){
  val i=InstrumentationRegistry.getInstrumentation();val context=i.targetContext;val queue=LinkedBlockingQueue<Pair<Long,String>>();val s=UUID.randomUUID().toString()
  var control:ITestControl?=null
  val cb=object:ITestCallback.Stub(){override fun onEvent(session:String?,id:Long,state:String?,value:Int,sent:Long,time:Long,pid:Int,tid:Int){if(session==s && state!=null)queue.add(id to state)}}
  val conn=object:ServiceConnection{
   override fun onServiceConnected(name:ComponentName,binder:IBinder){control=ITestControl.Stub.asInterface(binder);control!!.hello(1,s,cb)}
   override fun onServiceDisconnected(name:ComponentName){}
  }
  fun await(id:Long,state:String){val deadline=System.nanoTime()+TimeUnit.SECONDS.toNanos(10);while(System.nanoTime()<deadline){val e=queue.poll(100,TimeUnit.MILLISECONDS)?:continue;if(e==Pair(id,state))return};fail("Missing $id $state")}
  i.runOnMainSync{assertTrue(context.bindService(Intent(context,AiService::class.java),conn,Context.BIND_AUTO_CREATE))}
  try{await(0,"READY");val r=checkNotNull(control);r.submit(s,1,2,500,false,android.os.SystemClock.elapsedRealtimeNanos());r.submit(s,2,3,0,false,android.os.SystemClock.elapsedRealtimeNanos());await(2,"BUSY");await(1,"RESULT");r.submit(s,3,1,501,false,android.os.SystemClock.elapsedRealtimeNanos());await(3,"INVALID_REQUEST")}
  finally{i.runOnMainSync{try{control?.goodbye(s)}finally{context.unbindService(conn)}}}
 }
}
