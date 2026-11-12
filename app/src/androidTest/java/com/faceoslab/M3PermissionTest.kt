package com.faceoslab
import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.camera.LiveScreen
import org.junit.Test
import org.junit.Assert.*
class M3PermissionTest {
 @Test fun deniedCameraActivityDoesNotStartCamera(){
  val i=InstrumentationRegistry.getInstrumentation();val context=i.targetContext
  assertEquals(PackageManager.PERMISSION_DENIED,context.checkSelfPermission(Manifest.permission.CAMERA))
  // Instrumentation startup may kill a pre-launched app. Foreground setup must be in this process.
  if(InstrumentationRegistry.getArguments().getString("foregroundSetup")=="true") {
   android.os.ParcelFileDescriptor.AutoCloseInputStream(i.uiAutomation.executeShellCommand("am start -W -n com.faceoslab/.MainActivity")).use{it.readBytes()}
   i.waitForIdleSync()
  }
  val activity=i.startActivitySync(Intent(context,LiveScreen::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
  i.waitForIdleSync()
  i.runOnMainSync{assertFalse(activity.isFinishing)
   val d=(activity as LiveScreen).diagnostics()
   assertEquals(0,d.first);assertEquals(0,d.second)
   assertEquals("未授权相机，请返回实时页申请",d.third)
   activity.finish()}
 }
}
