package androidx.camera.view
import android.content.Context
import android.graphics.Matrix
import android.graphics.Rect
import android.util.Size
import android.view.Surface
import androidx.camera.core.SurfaceRequest
import androidx.camera.view.transform.OutputTransform
/** Test-only fixture for pinned CameraX 1.4.2; metadata only, no camera/pixel stream. */
@androidx.annotation.OptIn(androidx.camera.view.TransformExperimental::class)
object M3PreviewHarness {
 fun output(context:Context,crop:Rect,rotation:Int,mirror:Boolean,w:Int,h:Int):OutputTransform? {
  val view=PreviewView(context)
  view.implementationMode=PreviewView.ImplementationMode.COMPATIBLE
  view.scaleType=PreviewView.ScaleType.FIT_CENTER;view.layout(0,0,w,h)
  view.mPreviewTransform.setTransformationInfo(SurfaceRequest.TransformationInfo.of(crop,rotation,Surface.ROTATION_0,true,Matrix(),mirror),Size(640,480),mirror)
  return view.outputTransform
 }
}
