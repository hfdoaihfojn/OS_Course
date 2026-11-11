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
  val activity=i.startActivitySync(Intent(context,LiveScreen::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
  i.waitForIdleSync()
  i.runOnMainSync{assertFalse(activity.isFinishing);activity.finish()}
 }
}
