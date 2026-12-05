package com.faceoslab

import android.content.Intent
import android.os.ParcelFileDescriptor
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.camera.*
import com.faceoslab.core.inference.ModelPreprocessing.Rgb
import com.faceoslab.identity.*
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Before
import org.junit.Test
import java.io.File
import java.security.KeyStore
import java.util.UUID

class E1FieldTest {
    private val inst = InstrumentationRegistry.getInstrumentation()
    private val context = inst.targetContext

    @Before fun bringAppToForeground() {
        val launcher = checkNotNull(context.packageManager.getLaunchIntentForPackage(context.packageName)?.component)
        val fd = inst.uiAutomation.executeShellCommand("am start -W -n ${launcher.flattenToString()}")
        ParcelFileDescriptor.AutoCloseInputStream(fd).bufferedReader().use { check("Status: ok" in it.readText()) }
    }

    @Test fun landingPageRequiresActionBeforeCameraOrRecording() {
        fun buttons(v: View): List<Button> = when (v) {
            is Button -> listOf(v)
            is ViewGroup -> (0 until v.childCount).flatMap { buttons(v.getChildAt(it)) }
            else -> emptyList()
        }
        val dir = FieldRecord.directory(context)
        val before = dir.list().orEmpty().toSet()
        val intent = Intent(context, PairedFieldActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        ActivityScenario.launch<PairedFieldActivity>(intent).use { page ->
            page.onActivity { a ->
                val all = buttons(a.window.decorView)
                assertTrue(all.single { it.text == "准备当前场景" }.isEnabled)
                assertFalse(all.single { it.text == "开始 15 秒" }.isEnabled)
                assertFalse(all.single { it.text == "提前结束" }.isEnabled)
                assertTrue(a.window.attributes.flags and android.view.WindowManager.LayoutParams.FLAG_SECURE != 0)
            }
        }
        assertEquals(before, dir.list().orEmpty().toSet())
    }

    @Test fun sameRgbIndependentHistoryAndPrivateReceipts() {
        val db = "field-test-${UUID.randomUUID()}.db"
        val directory = File(context.cacheDir, "field-test-${UUID.randomUUID()}")
        val rgb = Rgb(320,240,inst.context.assets.open("m5c/pattern.rgb").use { it.readBytes() })
        val blank = Rgb(320,240,ByteArray(rgb.bytes.size))
        try {
            IdentityRepository.isolated(context,db).use { repo ->
                assertThrows(IllegalArgumentException::class.java) { PairedFieldEngine(context,repo) }
                val contract = listOf("edgeface_xxs","minifas_v2").joinToString("|") { id ->
                    JSONObject(context.assets.open("m4/$id.json").bufferedReader().use { it.readText() }).getString("onnx_sha256")
                } + "|" + PolicyConfiguration.ALIGNMENT
                val points = floatArrayOf(129.88687f,100.425644f,181.02376f,101.01676f,154.18494f,
                    124.228806f,134.13577f,155.63116f,173.61827f,156.29254f)
                val ref = Embedder(context).use { it.extract(rgb,points) }
                val id = repo.save("private-test-alias",listOf(ref),contract,repo.version())
                PairedFieldEngine(context,repo).use { e ->
                    val record = FieldRecord(directory,FieldScene.SCREEN,e.version)
                    record.save("STARTED",0)
                    assertTrue(FieldRecord.counts(directory).isEmpty())
                    for ((i, img) in listOf(rgb,rgb,rgb,blank,rgb).withIndex()) {
                        val row = e.pair(img,i+1,500L*i)
                        record.rows.put(row)
                        for (arm in listOf("off","on")) {
                            val v = row.getJSONObject(arm)
                            assertEquals(setOf("faces","pad","cosine","state"),v.keys().asSequence().toSet())
                            if (i == 3) {
                                assertEquals("NO_FACE",v.getString("state")); assertTrue(v.isNull("pad") && v.isNull("cosine"))
                            } else {
                                assertTrue(v.getDouble("pad") <= .20 && v.getDouble("cosine") > .99)
                                assertEquals(if (i==2) "ATTACK_SUSPECTED" else "INSUFFICIENT",v.getString("state"))
                            }
                        }
                    }
                    record.save("WINDOW_COMPLETE",FieldRecord.WINDOW_MS)
                    val another = FieldRecord(directory,FieldScene.SELF,e.version)
                    another.save("PAGE_STOP",3000)
                    assertEquals(mapOf("SCREEN" to 1),FieldRecord.counts(directory))
                    val saved = File(directory,"${record.id}.json").readText()
                    assertFalse(saved.contains("private-test-alias") || saved.contains(id))
                    assertEquals(5,JSONObject(saved).getJSONArray("rows").length())
                    File(context.cacheDir,"e1-field-synthetic-check.json").writeText(saved)
                    repo.delete(id)
                    assertThrows(IllegalStateException::class.java) { e.pair(blank,6,2500) }
                }
                ref.fill(0f)
            }
        } finally {
            context.deleteDatabase(db)
            KeyStore.getInstance("AndroidKeyStore").apply { load(null); deleteEntry("faceos-test-$db") }
            directory.listFiles().orEmpty().forEach { it.delete() }
            directory.delete()
        }
    }
}
