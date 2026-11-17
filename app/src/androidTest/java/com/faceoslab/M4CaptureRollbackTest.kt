package com.faceoslab
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.identity.CapturePairPublisher
import org.junit.Test
import org.junit.Assert.*
import java.io.File
import java.util.UUID
class M4CaptureRollbackTest {
 @Test fun failedCaptureLeavesNoPrivateMap(){
  val dir=File(InstrumentationRegistry.getInstrumentation().targetContext.cacheDir,"pair-test-"+UUID.randomUUID()).apply{mkdirs()}
  try{for(stage in listOf("MAPPING_WRITTEN","CAPTURE_WRITTEN")){
   try{CapturePairPublisher.publish(File(dir,"map"),File(dir,"tmp"),File(dir,"capture"),byteArrayOf(1),byteArrayOf(2)){if(it==stage)throw java.io.IOException("injected")};fail()}catch(_:java.io.IOException){}
   assertEquals(0,dir.listFiles()!!.size)
  }}finally{dir.deleteRecursively()}
 }
}
