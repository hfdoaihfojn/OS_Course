package com.faceoslab

import android.content.Intent
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.camera.LiveScreen
import com.faceoslab.camera.M3TestHooks
import org.junit.Test
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.TimeUnit

/** Explicit opt-in: opens the actual front camera aimed at an empty wall; stores no images. */
class M3CameraRecoveryTest {
 @Test fun injectedListenerFailureThenActualCameraBinding(){
  assumeTrue("Requires operator to aim front camera at an empty wall",InstrumentationRegistry.getArguments().getString("cameraWallReady")=="true")
  val inst=InstrumentationRegistry.getInstrumentation()
  val power=inst.targetContext.getSystemService(android.os.PowerManager::class.java)
  val keyguard=inst.targetContext.getSystemService(android.app.KeyguardManager::class.java)
  assertTrue("Device must be awake and unlocked",power.isInteractive && !keyguard.isKeyguardLocked)
  android.os.ParcelFileDescriptor.AutoCloseInputStream(inst.uiAutomation.executeShellCommand("am start -W -n com.faceoslab/.MainActivity")).use{it.readBytes()}
  val events=CopyOnWriteArrayList<String>()
  fun await(predicate:()->Boolean){val end=System.nanoTime()+TimeUnit.SECONDS.toNanos(20);while(!predicate() && System.nanoTime()<end)Thread.sleep(20);assertTrue("Timed out: $events",predicate())}
  M3TestHooks.suppressCamera=true;M3TestHooks.event={_,_,name->events.add(name)}
  var scenario:androidx.test.core.app.ActivityScenario<LiveScreen>?=null
  try{
   scenario=androidx.test.core.app.ActivityScenario.launch(Intent(inst.targetContext,LiveScreen::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
   scenario.onActivity{it.window.addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)}
   await{events.contains("MODEL_READY")};inst.waitForIdleSync()
   scenario.onActivity{a->
    M3TestHooks.beforeListener={throw IllegalStateException("injected listener registration failure")};M3TestHooks.suppressCamera=false
    a.retryBindingForTest();assertFalse(a.bindingPendingForTest());assertEquals(0,a.diagnostics().second);assertTrue(a.diagnostics().third.startsWith("相机启动失败"));assertEquals(0,a.faceCountForTest())
    val retry=a.findViewById<android.widget.Button>(R.id.retry_startup)
    assertTrue(retry.isShown);assertEquals(a.getString(R.string.retry_camera),retry.text)
    M3TestHooks.beforeListener=null
    retry.performClick();retry.performClick()
    assertFalse(retry.isShown)
   }
   await{events.contains("CAMERA_BOUND")};await{events.contains("APPLIED")}
   scenario.onActivity{a->assertFalse(a.bindingPendingForTest());assertEquals(1,a.diagnostics().second);assertEquals(1,a.diagnostics().first)}
   assertTrue(events.indexOf("CAMERA_FAILED_IllegalStateException")<events.indexOf("CAMERA_BOUND"))
  }finally{try{scenario?.close();if(scenario!=null)await{events.contains("MODEL_CLOSED")}}finally{M3TestHooks.reset()}}
 }
}
