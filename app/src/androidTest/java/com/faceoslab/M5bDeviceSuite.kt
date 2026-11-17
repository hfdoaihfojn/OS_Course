package com.faceoslab
import androidx.test.core.app.ActivityScenario
import com.faceoslab.ipc.IpcTestActivity
import android.view.WindowManager
import org.junit.BeforeClass
import org.junit.AfterClass
import org.junit.runner.RunWith
import org.junit.runners.Suite

/** Foreground fixture only: no camera, automatic requests or global device settings. */
@RunWith(Suite::class)
@Suite.SuiteClasses(M5bSharedSlotTest::class,M5aProtocolTest::class,M5aServiceBoundsTest::class,M5aRecoveryTest::class)
class M5bDeviceSuite {
 companion object {
  private var screen:ActivityScenario<IpcTestActivity>?=null
  @JvmStatic @BeforeClass fun foreground(){screen=ActivityScenario.launch(IpcTestActivity::class.java);screen!!.onActivity{it.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)}}
  @JvmStatic @AfterClass fun finish(){screen?.close();screen=null}
 }
}
