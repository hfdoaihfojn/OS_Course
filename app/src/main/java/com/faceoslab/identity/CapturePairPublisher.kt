package com.faceoslab.identity
import java.io.File
import java.io.FileOutputStream

/** Exception rollback for one new pair; not a crash-atomic filesystem transaction. */
internal object CapturePairPublisher {
 fun publish(mapping:File,temp:File,destination:File,mapBytes:ByteArray,captureBytes:ByteArray,checkpoint:(String)->Unit={}):File {
  check(!mapping.exists() && !temp.exists() && !destination.exists())
  var published=false
  try {
   FileOutputStream(mapping).use{it.write(mapBytes);it.fd.sync()}
   checkpoint("MAPPING_WRITTEN")
   FileOutputStream(temp).use{it.write(captureBytes);it.fd.sync()}
   checkpoint("CAPTURE_WRITTEN")
   check(temp.renameTo(destination)){"Capture publication failed"}
   published=true
   return destination
  }catch(error:Exception){
   if(!published)for(file in listOf(temp,mapping))if(file.exists() && !file.delete())error.addSuppressed(java.io.IOException("Cleanup failed: "+file.name))
   throw error
  }finally{if(temp.exists())temp.delete()}
 }
}
