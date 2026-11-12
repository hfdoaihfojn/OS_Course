package com.faceoslab
import android.graphics.Rect
import androidx.camera.view.M3PreviewHarness
import androidx.camera.view.transform.*
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.*
import org.junit.Test
@androidx.annotation.OptIn(androidx.camera.view.TransformExperimental::class)
class M3CoordinateTest {
 @Test fun cropRotationAspectAndFrontMirrorAcrossActualPreviewTransform(){
  val i=InstrumentationRegistry.getInstrumentation()
  i.runOnMainSync {
   for(crop in listOf(Rect(0,0,640,480),Rect(80,40,560,360)))for(rotation in listOf(0,90,180,270))for(mirror in listOf(false,true))for(size in listOf(300 to 500,800 to 300)){
    val source=ImageProxyTransformFactory().apply{isUsingCropRect=true;isUsingRotationDegrees=true}.getOutputTransform(syntheticImage(crop,rotation))
    val target=checkNotNull(M3PreviewHarness.output(i.targetContext,crop,rotation,mirror,size.first,size.second))
    val w=(if(rotation%180==0)crop.width() else crop.height()).toFloat();val h=(if(rotation%180==0)crop.height() else crop.width()).toFloat()
    val scale=minOf(size.first/w,size.second/h);val dx=(size.first-w*scale)/2;val dy=(size.second-h*scale)/2
    val original=floatArrayOf(0f,0f,w,h,w*.25f,h*.75f,w/2,h/2);val actual=original.copyOf()
    CoordinateTransform(source,target).mapPoints(actual)
    for(k in original.indices step 2){assertEquals("rotation=$rotation mirror=$mirror x",dx+(if(mirror)w-original[k] else original[k])*scale,actual[k],.02f);assertEquals(dy+original[k+1]*scale,actual[k+1],.02f)}
   }
  }
 }
}
