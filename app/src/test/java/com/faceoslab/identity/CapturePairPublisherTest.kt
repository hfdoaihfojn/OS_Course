package com.faceoslab.identity
import java.nio.file.Files
import java.io.File
import org.junit.Test
import org.junit.Assert.*
class CapturePairPublisherTest {
 @Test fun failuresRollbackOnlyNewPair(){
  for(stage in listOf("MAPPING_WRITTEN","CAPTURE_WRITTEN")){
   val root=Files.createTempDirectory("capture-pair").toFile()
   try {val existing=File(root,"existing.json").apply{writeText("keep")};val m=File(root,"map");val t=File(root,"tmp");val d=File(root,"capture")
    try{CapturePairPublisher.publish(m,t,d,byteArrayOf(1),byteArrayOf(2)){if(it==stage)throw java.io.IOException("injected")};fail()}catch(_:java.io.IOException){}
    assertFalse(m.exists());assertFalse(t.exists());assertFalse(d.exists());assertEquals("keep",existing.readText())
   }finally{root.deleteRecursively()}
  }
 }
 @Test fun successRetainsBothFiles(){val root=Files.createTempDirectory("capture-pair").toFile();try{val m=File(root,"map");val t=File(root,"tmp");val d=File(root,"capture");CapturePairPublisher.publish(m,t,d,byteArrayOf(1),byteArrayOf(2));assertArrayEquals(byteArrayOf(1),m.readBytes());assertArrayEquals(byteArrayOf(2),d.readBytes());assertFalse(t.exists())}finally{root.deleteRecursively()}}
}
