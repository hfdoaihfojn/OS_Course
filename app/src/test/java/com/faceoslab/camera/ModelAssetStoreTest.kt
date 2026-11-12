package com.faceoslab.camera
import org.junit.Test
import org.junit.Assert.*
import java.nio.file.Files
import java.util.concurrent.Executors
import java.util.concurrent.Callable
import java.util.concurrent.TimeUnit
import com.faceoslab.core.inference.CpuModel
class ModelAssetStoreTest {
 @Test fun concurrentPublishAndFailedReplacementProtectApprovedFile(){
  val dir=Files.createTempDirectory("model-store").toFile();val pool=Executors.newFixedThreadPool(4)
  try {val bytes=ByteArray(10000){(it%251).toByte()};val fixture=dir.resolve("fixture").apply{writeBytes(bytes)};val hash=CpuModel.sha256(fixture)
   val futures=pool.invokeAll(List(8){Callable{ModelAssetStore.obtain(dir,hash){bytes.inputStream()}}})
   val files=futures.map{it.get(10,TimeUnit.SECONDS)};assertEquals(1,files.toSet().size);assertArrayEquals(bytes,files[0].readBytes())
   val other="0".repeat(64);assertThrows(IllegalArgumentException::class.java){ModelAssetStore.obtain(dir,other){byteArrayOf(1).inputStream()}}
   assertArrayEquals(bytes,files[0].readBytes());assertFalse(dir.resolve("scrfd-$other.onnx").exists());assertFalse(dir.listFiles()!!.any{it.extension=="partial"})
  }finally{pool.shutdownNow();dir.deleteRecursively()}
 }
 @Test fun sourceFailureLeavesNoPublishedOrPartialFile(){val dir=Files.createTempDirectory("model-store-failure").toFile();try{assertThrows(java.io.IOException::class.java){ModelAssetStore.obtain(dir,"0".repeat(64)){throw java.io.IOException("injected")}};assertFalse(dir.listFiles()!!.any{it.extension in listOf("onnx","partial")})}finally{dir.deleteRecursively()}}
}
