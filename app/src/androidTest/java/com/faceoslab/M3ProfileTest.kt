package com.faceoslab
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.camera.ScrfdDetector
import com.faceoslab.core.inference.ModelPreprocessing
import org.junit.Test
import org.junit.Assert.*
import org.json.JSONObject
import org.json.JSONArray
class M3ProfileTest {
 @Test fun syntheticPreprocessingProfile(){
  val context=InstrumentationRegistry.getInstrumentation().targetContext;val rows=JSONArray()
  ScrfdDetector(context).use { detector ->
   for((w,h) in listOf(320 to 240,640 to 480)) {
    val image=ModelPreprocessing.Rgb(w,h,ByteArray(w*h*3){(it%251).toByte()})
    repeat(2){detector.detect(image)}
    repeat(5){index->val times=mutableMapOf<String,Long>();detector.detect(image){times[it]=android.os.SystemClock.elapsedRealtimeNanos()}
     val row=JSONObject().put("width",w).put("height",h).put("iteration",index)
     for(stage in listOf("RESIZE","PAD","CHW","PREPROCESS","ORT")){val elapsed=times.getValue(stage+"_END")-times.getValue(stage+"_START");assertTrue(elapsed>0);row.put(stage+"_ns",elapsed)}
     rows.put(row)
    }
   }
  }
  val report=JSONObject().put("scope","Synthetic local diagnostic, 2 warmup + 5 samples per size; ORT is CpuModel.run including checks/tensor creation/copy, not native session.run; no accuracy or optimization claim").put("samples",rows)
  java.io.File(context.filesDir,"m3-profile.json").writeText(report.toString(2))
 }
}
