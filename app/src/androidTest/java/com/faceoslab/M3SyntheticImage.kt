package com.faceoslab
import android.graphics.Rect
import android.graphics.Matrix
import androidx.camera.core.ImageProxy
import androidx.camera.core.ImageInfo
import java.lang.reflect.Proxy
import java.nio.ByteBuffer
import java.util.concurrent.atomic.AtomicInteger
internal fun syntheticImage(crop:Rect=Rect(0,0,8,6),rotation:Int=0,closed:AtomicInteger=AtomicInteger()):ImageProxy {
 fun <T:Any> proxy(type:Class<T>,body:(String)->Any?):T = requireNotNull(type.cast(Proxy.newProxyInstance(type.classLoader,arrayOf(type)){_,method,_->body(method.name)}))
 val info=proxy(ImageInfo::class.java){when(it){"getRotationDegrees"->rotation;"getTimestamp"->0L;"getSensorToBufferTransformMatrix"->Matrix();else->null}}
 val planes=Array(3){i->proxy(ImageProxy.PlaneProxy::class.java){when(it){"getBuffer"->ByteBuffer.wrap(ByteArray(if(i==0)640*480 else 320*240){if(i==0)16 else 128.toByte()});"getRowStride"->if(i==0)640 else 320;"getPixelStride"->1;else->null}}}
 return proxy(ImageProxy::class.java){when(it){"getCropRect"->crop;"getWidth"->640;"getHeight"->480;"getImageInfo"->info;"getPlanes"->planes;"getFormat"->35;"close"->{closed.incrementAndGet();null};else->null}}
}
