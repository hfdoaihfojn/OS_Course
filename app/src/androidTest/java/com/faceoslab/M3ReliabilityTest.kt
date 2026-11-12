package com.faceoslab
import android.content.Intent
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.camera.LiveScreen
import com.faceoslab.camera.M3TestHooks
import org.junit.Test
import org.junit.Assert.*
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
class M3ReliabilityTest {
 private val inst=InstrumentationRegistry.getInstrumentation()
 private val sessions=java.util.concurrent.ConcurrentHashMap<String,CopyOnWriteArrayList<Pair<Long,String>>>()
 private var selected=""
 private val events get()=sessions.getOrPut(selected){CopyOnWriteArrayList()}
 private lateinit var scenario:androidx.test.core.app.ActivityScenario<LiveScreen>
 private fun await(predicate:()->Boolean){val end=System.nanoTime()+TimeUnit.SECONDS.toNanos(20);while(!predicate() && System.nanoTime()<end)Thread.sleep(20);assertTrue("Timed out; events=$events",predicate())}
 private fun launch():LiveScreen {
  val power=inst.targetContext.getSystemService(android.os.PowerManager::class.java)
  val keyguard=inst.targetContext.getSystemService(android.app.KeyguardManager::class.java)
  assertTrue("Device must be awake and unlocked",power.isInteractive && !keyguard.isKeyguardLocked)
  // Foreground setup is explicit; it does not establish cold/background launch reliability.
  android.os.ParcelFileDescriptor.AutoCloseInputStream(inst.uiAutomation.executeShellCommand("am start -W -n com.faceoslab/.MainActivity")).use{it.readBytes()}
  M3TestHooks.suppressCamera=true;M3TestHooks.event={session,id,name->sessions.getOrPut(session){CopyOnWriteArrayList()}.add(id to name)}
  scenario=androidx.test.core.app.ActivityScenario.launch(Intent(inst.targetContext,LiveScreen::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
  lateinit var activity:LiveScreen
  scenario.onActivity{activity=it;selected=it.sessionForTest();it.window.addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)}
  return activity
 }
 private fun finish(a:LiveScreen){scenario.close();await{events.any{it.second=="MODEL_CLOSED"}};M3TestHooks.reset()}
 @Test fun modelLoadFailureVisibleAndNoBinding(){M3TestHooks.beforeModel={throw IllegalStateException("injected")};val a=launch();try{await{events.any{it.second.startsWith("MODEL_FAILED_")}};inst.waitForIdleSync();inst.runOnMainSync{assertTrue(a.diagnostics().third.contains("模型加载失败"));assertEquals(0,a.diagnostics().second)}}finally{finish(a)}}
 @Test fun destroyDuringInitializationClosesLateModelWithoutBinding(){val entered=CountDownLatch(1);val release=CountDownLatch(1);M3TestHooks.beforeModel={entered.countDown();check(release.await(15,TimeUnit.SECONDS))};val a=launch();try{assertTrue(entered.await(10,TimeUnit.SECONDS));scenario.close();release.countDown();await{events.any{it.second=="MODEL_CLOSED"}};assertFalse(events.any{it.second=="CAMERA_BOUND"})}finally{release.countDown();M3TestHooks.reset()}}
 @Test fun stopDuringInitializationDoesNotBind(){
  val entered=CountDownLatch(1);val release=CountDownLatch(1)
  M3TestHooks.beforeModel={entered.countDown();check(release.await(15,TimeUnit.SECONDS))}
  val a=launch()
  try {assertTrue(entered.await(10,TimeUnit.SECONDS));scenario.moveToState(androidx.lifecycle.Lifecycle.State.CREATED);await{events.any{it.second=="STOP"}};release.countDown();await{events.any{it.second=="MODEL_READY"}};inst.waitForIdleSync();assertFalse(events.any{it.second=="BIND_ELIGIBLE"});assertFalse(events.any{it.second=="CAMERA_BOUND"});scenario.moveToState(androidx.lifecycle.Lifecycle.State.RESUMED);await{events.any{it.second=="BIND_ELIGIBLE"}}}
  finally{release.countDown();finish(a)}
 }
 @Test fun runFailureReleasesFrameAndBusy(){M3TestHooks.beforeRun={throw IllegalStateException("injected")};checkFrameFailure("FAILED_RUN")}
 @Test fun uiApplyFailureContainedAndBusyReleased(){M3TestHooks.beforeApply={throw IllegalArgumentException("injected transform")};checkFrameFailure("FAILED_APPLY")}
 @Test fun rejectedExecutorAndCloseFallback(){checkFrameFailure("FAILED_CONVERT_OR_SUBMIT",true)}
 private fun checkFrameFailure(prefix:String,reject:Boolean=false){val a=launch();try{await{events.any{it.second=="MODEL_READY"}};if(reject)a.rejectInferenceForTest();inst.runOnMainSync{a.seedOverlayForTest();assertEquals(1,a.faceCountForTest())};val closes=AtomicInteger();a.consume(syntheticImage(closed=closes));await{events.any{it.first==1L && it.second.startsWith(prefix)}};await{!a.busyForTest()};assertEquals(1,closes.get());assertEquals(1,events.count{it.first==1L && it.second.startsWith("FAILED_")});assertFalse(events.any{it.first==1L && it.second=="APPLIED"});inst.runOnMainSync{assertTrue(a.diagnostics().third.contains("检测失败"));assertEquals(0,a.faceCountForTest())}}finally{finish(a)}}
}
