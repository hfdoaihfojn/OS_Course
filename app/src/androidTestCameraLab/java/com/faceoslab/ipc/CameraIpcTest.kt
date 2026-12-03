package com.faceoslab.ipc

import android.os.Debug
import android.os.Process
import android.os.SystemClock
import android.view.WindowManager
import androidx.test.runner.lifecycle.ActivityLifecycleMonitorRegistry
import androidx.test.runner.lifecycle.Stage
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.core.inference.ModelPreprocessing.Rgb
import java.io.File
import java.util.concurrent.CopyOnWriteArrayList
import java.util.zip.GZIPInputStream
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test

class CameraIpcTest {
    private val inst get()=InstrumentationRegistry.getInstrumentation()
    private val ctx get()=inst.targetContext
    private inner class ForegroundPage(val page:CameraDiagnosticActivity):AutoCloseable {
        fun onActivity(action:(CameraDiagnosticActivity)->Unit) = inst.runOnMainSync { action(page) }
        override fun close() = onActivity { if(!it.isFinishing) it.finish() }
    }
    private fun activity():ForegroundPage {
        require(ctx.packageName=="com.faceoslab.diagnostic")
        // Instrumentation restarts its target, so launch from the test shell after that restart.
        val component=ctx.packageName+"/"+CameraDiagnosticActivity::class.java.name
        val fd=inst.uiAutomation.executeShellCommand("am start -W -n $component")
        val result=android.os.ParcelFileDescriptor.AutoCloseInputStream(fd).bufferedReader().use { it.readText() }
        assertTrue(result,result.contains("Status: ok"))
        var resumed:CameraDiagnosticActivity?=null
        waitFor("diagnostic activity resumed") {
            inst.runOnMainSync {
                resumed=ActivityLifecycleMonitorRegistry.getInstance().getActivitiesInStage(Stage.RESUMED)
                    .filterIsInstance<CameraDiagnosticActivity>().singleOrNull()
            }
            resumed!=null
        }
        return ForegroundPage(checkNotNull(resumed)).also { foreground ->
            foreground.onActivity { it.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) }
        }
    }
    private fun fixture():Rgb = Rgb(320,240,inst.context.assets.open("m5c/pattern.rgb.gz").use {
        GZIPInputStream(it).use { compressed -> compressed.readBytes() }
    })
    private fun waitFor(label:String,test:()->Boolean) {
        val deadline=SystemClock.elapsedRealtime()+30000
        while(!test() && SystemClock.elapsedRealtime()<deadline) Thread.sleep(20)
        assertTrue(label,test())
    }
    private fun sample(stage:String) {
        android.util.Log.i("FaceOSCameraMem","stage=$stage pid=${Process.myPid()} pss_kib=${Debug.getPss()} fds=${File("/proc/self/fd").list()?.size} threads=${File("/proc/self/task").list()?.size}")
    }
    @Test fun localSynthetic() {
        activity().use {
            val local=RgbProbeEngine(ctx).use { engine -> JSONObject(engine.syntheticCameraSignature(fixture())) }
            assertEquals("THREE_MODELS_RAN",local.getString("status"))
            assertEquals(12,local.length())
            File(ctx.filesDir,"camera-synthetic-local.json").writeText(local.toString())
        }
    }
    @Test fun remoteSyntheticAndInflightStop() {
        val image=fixture()
        val local=JSONObject(File(ctx.filesDir,"camera-synthetic-local.json").readText())
        val events=CopyOnWriteArrayList<Map<String,Any>>()
        activity().use {
            val gateway=PoolGateway.syntheticCameraReference(ctx,events::add)
            gateway.timeoutMs=15000
            fun seen(name:String,id:Long)=events.any{it["state"]==name && it["request"]==id}
            try {
                gateway.bind();waitFor("registered"){gateway.isReady()}
                fun submit(frame:Long)=checkNotNull(gateway.offerCamera(image.bytes,320,240,RequestLedger.Frame("synthetic",1,frame,frame)))
                val id=submit(1)
                waitFor("release"){seen("PHYSICAL_RELEASED",id)}
                val result=events.single{it["state"]=="REMOTE_RESULT" && it["request"]==id}
                assertNotEquals(Process.myPid(),result["remote_pid"])
                val remote=JSONObject(result["digest"] as String)
                assertEquals(local.keys().asSequence().toSet(),remote.keys().asSequence().toSet())
                local.keys().forEach { k -> assertEquals(k,local.getString(k),remote.getString(k)) }
                assertTrue(seen("CAMERA_RESULT",id))
                gateway.delayMs=500
                val inflight=submit(2)
                waitFor("in flight"){seen("REMOTE_RUN_START",inflight)}
                gateway.close()
                waitFor("unbound"){events.any{it["state"]=="UNBOUND"}}
                assertTrue(seen("CANCELLED_CLOSE",inflight))
                assertFalse(seen("CAMERA_RESULT",inflight))
                assertTrue(seen("PHYSICAL_RELEASED",inflight))
                assertEquals(1,gateway.snapshot().physicalFree)
                assertEquals(1,gateway.snapshot().logicalFree)
                assertEquals(0,gateway.localDescriptors())
                File(ctx.filesDir,"camera-synthetic-events.json").writeText(org.json.JSONArray(events.map{JSONObject(it)}).toString())
            } finally {gateway.close()}
        }
    }

    @Test fun emptySceneLifecycle() {
        assumeTrue(InstrumentationRegistry.getArguments().getString("wallReady")=="yes")
        activity().use { scenario ->
            sample("main_before")
            lateinit var gateway:PoolGateway
            scenario.onActivity { it.startDiagnostic();gateway=checkNotNull(it.activeGateway()) }
            var text=""
            waitFor("remote empty scene"){scenario.onActivity { text=it.diagnosticText() };text.contains("无人脸")}
            sample("main_consuming")
            Thread.sleep(3000)
            scenario.onActivity { it.finish() }
            waitFor("physical shutdown") {gateway.workersShutdown() && gateway.localDescriptors()==0}
            assertEquals(1,gateway.snapshot().physicalFree)
            assertEquals(1,gateway.snapshot().logicalFree)
            sample("main_closed")
        }
    }
}
