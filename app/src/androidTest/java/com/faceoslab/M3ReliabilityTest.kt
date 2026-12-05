package com.faceoslab
import com.faceoslab.identity.*
import android.content.Intent
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.camera.LiveScreen
import com.faceoslab.camera.M3TestHooks
import org.junit.Test
import org.junit.Assert.*
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
class M3ReliabilityTest {
 private val inst=InstrumentationRegistry.getInstrumentation()
 private val sessions=java.util.concurrent.ConcurrentHashMap<String,CopyOnWriteArrayList<Pair<Long,String>>>()
 private var selected=""
 private val events get()=sessions.getOrPut(selected){CopyOnWriteArrayList()}
 private lateinit var scenario:androidx.test.core.app.ActivityScenario<LiveScreen>
 private fun await(predicate:()->Boolean){val end=System.nanoTime()+TimeUnit.SECONDS.toNanos(20);while(!predicate() && System.nanoTime()<end)Thread.sleep(20);assertTrue("Timed out; events=$events",predicate())}
 private fun launch(onEvent:((String,Long,String)->Unit)?=null):LiveScreen {
  val power=inst.targetContext.getSystemService(android.os.PowerManager::class.java)
  val keyguard=inst.targetContext.getSystemService(android.app.KeyguardManager::class.java)
  assertTrue("Device must be awake and unlocked",power.isInteractive && !keyguard.isKeyguardLocked)
  // Foreground setup is explicit; it does not establish cold/background launch reliability.
  val packageName=inst.targetContext.packageName
  val launcher=checkNotNull(inst.targetContext.packageManager.getLaunchIntentForPackage(packageName)?.component)
  android.os.ParcelFileDescriptor.AutoCloseInputStream(inst.uiAutomation.executeShellCommand("am start -W -n ${launcher.flattenToString()}")).use{it.readBytes()}
  M3TestHooks.suppressCamera=true;M3TestHooks.event={session,id,name->sessions.getOrPut(session){CopyOnWriteArrayList()}.add(id to name);onEvent?.invoke(session,id,name)}
  scenario=androidx.test.core.app.ActivityScenario.launch(Intent(inst.targetContext,LiveScreen::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
  lateinit var activity:LiveScreen
  scenario.onActivity{activity=it;selected=it.sessionForTest();it.window.addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)}
  return activity
 }
 private fun witness(a:LiveScreen, label:String) {
  check(android.os.Looper.myLooper()==android.os.Looper.getMainLooper())
  android.util.Log.i("FaceOSLifeCheck","t="+android.os.SystemClock.elapsedRealtime()+" label="+label+" tid="+android.os.Process.myTid()+" lifecycle="+a.lifecycle.currentState+" focus="+a.hasWindowFocus()+" epoch="+a.epochForTest()+" session="+a.sessionForTest()+" modelReady="+events.any{it.second=="MODEL_READY"}+" last="+events.lastOrNull()+" faces="+a.faceCountForTest()+" text="+a.diagnostics().third)
 }
 private fun finish(a:LiveScreen){scenario.close();await{events.any{it.second=="MODEL_CLOSED"}};M3TestHooks.reset()}
 @Test fun staleEpochCannotPublishCapturedModelResult(){
  val entered=CountDownLatch(1);val release=CountDownLatch(1);val a=launch()
  try{await{events.any{it.second=="MODEL_READY"}};inst.runOnMainSync{a.beginScoreTest()}
   M3TestHooks.beforeRun={entered.countDown();check(release.await(10,TimeUnit.SECONDS))}
   a.consume(syntheticImage());assertTrue(entered.await(10,TimeUnit.SECONDS));inst.runOnMainSync{a.invalidateEpochForTest()};release.countDown()
   await{!a.busyForTest()};inst.waitForIdleSync();val rows=a.endScoreTest()
   assertEquals(1,rows.size);assertEquals("CANCELLED_STALE_RESULT",rows.single().outcome);assertNull(rows.single().pad);assertNull(rows.single().cosine)
  }finally{release.countDown();finish(a)}
 }
 @Test fun modelLoadFailureVisibleAndNoBinding(){M3TestHooks.beforeModel={throw IllegalStateException("injected")};val a=launch();try{await{events.any{it.second.startsWith("MODEL_FAILED_")}};inst.waitForIdleSync();inst.runOnMainSync{assertTrue(a.diagnostics().third.contains("模型加载失败"));assertEquals(0,a.diagnostics().second)}}finally{finish(a)}}
 @Test fun modelFailureSurvivesStopStartWithoutReloadOrBinding(){
  M3TestHooks.beforeModel={throw IllegalStateException("injected")};val a=launch()
  try{await{events.any{it.second.startsWith("MODEL_FAILED_")}};inst.waitForIdleSync()
   inst.runOnMainSync{assertEquals(a.getString(R.string.model_load_failed),a.diagnostics().third);a.seedOverlayForTest()}
   scenario.moveToState(androidx.lifecycle.Lifecycle.State.CREATED)
   inst.runOnMainSync{assertEquals(0,a.faceCountForTest());assertEquals(a.getString(R.string.model_load_failed),a.diagnostics().third)}
   scenario.moveToState(androidx.lifecycle.Lifecycle.State.RESUMED);inst.waitForIdleSync()
   inst.runOnMainSync{assertEquals(0,a.faceCountForTest());assertEquals(a.getString(R.string.model_load_failed),a.diagnostics().third);assertEquals(1,a.diagnostics().first);assertEquals(0,a.diagnostics().second)}
   assertEquals(1,events.count{it.second=="MODEL_START"});assertFalse(events.any{it.second in listOf("MODEL_READY","BIND_ELIGIBLE","CAMERA_BOUND","APPLIED")})
   M3TestHooks.beforeModel=null
   inst.runOnMainSync {
    val retry=a.findViewById<android.widget.Button>(R.id.retry_startup)
    assertTrue(retry.isShown)
    assertEquals(a.getString(R.string.retry_models),retry.text)
    retry.performClick()
    retry.performClick()
    assertFalse(retry.isShown)
    assertEquals(2,a.diagnostics().first)
   }
   await{events.any{it.second=="MODEL_READY"} && events.any{it.second=="BIND_ELIGIBLE"}}
   assertEquals(2,events.count{it.second=="MODEL_START"})
  }finally{finish(a)}
 }
 @Test fun destroyDuringInitializationClosesLateModelWithoutBinding(){val entered=CountDownLatch(1);val release=CountDownLatch(1);M3TestHooks.beforeModel={entered.countDown();check(release.await(15,TimeUnit.SECONDS))};val a=launch();try{assertTrue(entered.await(10,TimeUnit.SECONDS));scenario.close();release.countDown();await{events.any{it.second=="MODEL_CLOSED"}};assertFalse(events.any{it.second=="CAMERA_BOUND"})}finally{release.countDown();M3TestHooks.reset()}}
 @Test fun stopDuringInitializationDoesNotBind(){
  val entered=CountDownLatch(1);val release=CountDownLatch(1)
  val stopped=java.util.concurrent.atomic.AtomicBoolean(false)
  M3TestHooks.beforeModel={entered.countDown();check(release.await(60,TimeUnit.SECONDS)){"test model gate timed out before STOP"};check(stopped.get()){"test gate released without STOP"}}
  // Release at the observed lifecycle event, not after ActivityScenario's blocking transition returns.
  val a=launch{session,_,name->if(session==selected && name=="STOP"){stopped.set(true);release.countDown()}}
  try {assertTrue(entered.await(10,TimeUnit.SECONDS));scenario.moveToState(androidx.lifecycle.Lifecycle.State.CREATED);assertTrue(stopped.get());await{events.any{it.second=="MODEL_READY"}};inst.waitForIdleSync();assertFalse(events.any{it.second.startsWith("MODEL_FAILED_")});assertFalse(events.any{it.second=="BIND_ELIGIBLE"});assertFalse(events.any{it.second=="CAMERA_BOUND"});scenario.moveToState(androidx.lifecycle.Lifecycle.State.RESUMED);await{events.any{it.second=="BIND_ELIGIBLE"}}}
  finally{release.countDown();finish(a)}
 }
 @Test fun runFailureReleasesFrameAndBusy(){M3TestHooks.beforeRun={throw IllegalStateException("injected")};checkFrameFailure("FAILED_RUN")}
 @Test fun uiFailureInvalidatesActualPipelineHistory() {
  val page = launch()
  val ctx = inst.targetContext
  val worker = java.util.concurrent.Executors.newSingleThreadExecutor()
  val name = "history-" + java.util.UUID.randomUUID() + ".db"
  val image = com.faceoslab.core.inference.ModelPreprocessing.Rgb(160,128,ByteArray(160*128*3){(it%251).toByte()})
  val face = com.faceoslab.camera.ScrfdDetector.Face(.9f,floatArrayOf(20f,25f,100f,110f),FaceAlignment.reference().map{it.toFloat()}.toFloatArray())
  try {
   await {events.any {it.second=="MODEL_READY"}}
   worker.submit {
    var now = 0L
    val config = PolicyConfiguration.Loaded(FrozenDiagnosticPolicy.create(),FrozenDiagnosticPolicy.CONFIG_SHA,100000,"synthetic",1500)
    val fixture = BusinessPipeline.SyntheticFixture(config,{now},{100L},{.99})
    IdentityRepository.isolated(ctx,name).use { repo ->
     BusinessPipeline.synthetic(ctx,repo,fixture).use { pipeline ->
      fun frame():BusinessPipeline.Result {
       now += 100
       page.beforeInferenceFrame(pipeline::reset)
       return pipeline.process(image,listOf(face),1,now){}
      }
      val before = listOf(frame(),frame(),frame())
      assertEquals(listOf("活体证据不足，暂不判定身份","活体证据不足，暂不判定身份","未知身份"),before.map{it.text})
      M3TestHooks.beforeApply={throw IllegalStateException("synthetic presentation fault")}
      inst.runOnMainSync {page.applyForTest(301,page.epochForTest())}
      await {events.any{it==(301L to "FAILED_APPLY_IllegalStateException")}}
      val after = listOf(frame(),frame(),frame())
      assertEquals(before.map{it.text},after.map{it.text})
      assertFalse(pipeline.isCurrent(before.last()))
      assertTrue(repo.summaries().isEmpty())
     }
    }
   }.get(30,TimeUnit.SECONDS)
  } finally {
   worker.shutdown();finish(page);ctx.deleteDatabase(name)
   java.security.KeyStore.getInstance("AndroidKeyStore").apply{load(null);deleteEntry("faceos-test-$name")}
  }
 }
 @Test fun uiFailureBreaksFrozenPadHistoryBeforeNextInference() {
  val page=launch()
  val worker=java.util.concurrent.Executors.newSingleThreadExecutor()
  val policy=com.faceoslab.identity.FrozenDiagnosticPolicy.create()
  val feature=FloatArray(512).apply { this[0]=1f }
  val owner=com.faceoslab.identity.IdentityMatching.Candidate("fixture",listOf(feature))
  val statuses=mutableListOf<String>()
  fun tick(ms:Long) {
   statuses+=worker.submit<String> {
    page.beforeInferenceFrame(policy::clear)
    policy.evaluate(com.faceoslab.identity.PadStability.Key(1,1,8,0),ms,.99,feature,listOf(owner)).status.name
   }.get(5,TimeUnit.SECONDS)
  }
  try {
   await { events.any{it.second=="MODEL_READY"} }
   tick(0);tick(100)
   inst.runOnMainSync {page.applyForTest(101,page.epochForTest())}
   await {events.any{it==(101L to "APPLIED")}}
   tick(200)
   M3TestHooks.beforeApply={throw IllegalStateException("synthetic presentation fault")}
   inst.runOnMainSync {page.applyForTest(102,page.epochForTest())}
   await {events.any{it==(102L to "FAILED_APPLY_IllegalStateException")}}
   inst.runOnMainSync {assertEquals(0,page.faceCountForTest());assertNull(page.businessStateForTest().first)}
   tick(300);tick(400);tick(500)
   android.util.Log.i("FaceOSPolicyTest","synthetic_ms=0,100,200,300,400,500 statuses="+statuses.joinToString(","))
   assertEquals(listOf("INSUFFICIENT","INSUFFICIENT","MATCH","INSUFFICIENT","INSUFFICIENT","MATCH"),statuses)
  } finally {worker.shutdown();finish(page)}
 }
 @Test fun uiApplyFailureContainedAndBusyReleased(){M3TestHooks.beforeApply={throw IllegalArgumentException("injected transform")};checkFrameFailure("FAILED_APPLY")}
 @Test fun rejectedExecutorAndCloseFallback(){checkFrameFailure("FAILED_CONVERT_OR_SUBMIT",true)}
 @Test fun resumedBeforeReadyAndQueuedDisplayAreDistinct() {
  val entered=CountDownLatch(1)
  val release=CountDownLatch(1)
  M3TestHooks.beforeModel={entered.countDown();check(release.await(20,TimeUnit.SECONDS))}
  val a=launch()
  try {
   assertTrue(entered.await(10,TimeUnit.SECONDS))
   inst.runOnMainSync {
    witness(a,"resumed-before-ready")
    assertEquals(androidx.lifecycle.Lifecycle.State.RESUMED,a.lifecycle.currentState)
    assertFalse(events.any{it.second=="MODEL_READY"})
   }
   release.countDown()
   await{events.any{it.second=="MODEL_READY"}}
   inst.runOnMainSync {
    a.applyForTest(701,a.epochForTest())
    witness(a,"ready-before-queued-display")
    assertFalse(events.any{it==(701L to "APPLIED")})
   }
   await{events.any{it==(701L to "APPLIED")}}
   inst.runOnMainSync {witness(a,"applied");assertEquals(1,a.faceCountForTest())}
  } finally {release.countDown();finish(a)}
 }
 @Test fun stopStartInvalidatesTextAndRejectsOldGeneration(){
  val a=launch()
  try{await{events.any{it.second=="MODEL_READY"}};var old=0L
   inst.runOnMainSync{witness(a,"submit");old=a.epochForTest();a.applyForTest(101,old)};inst.waitForIdleSync()
   inst.runOnMainSync{witness(a,"before-stop");assertEquals(1,a.faceCountForTest());assertTrue(a.diagnostics().third.contains("帧 101"))}
   scenario.moveToState(androidx.lifecycle.Lifecycle.State.CREATED)
   inst.runOnMainSync{witness(a,"after-stop");assertEquals(0,a.faceCountForTest());assertFalse(a.diagnostics().third.contains("帧"));assertFalse(a.diagnostics().third.contains("人"))}
   scenario.moveToState(androidx.lifecycle.Lifecycle.State.RESUMED)
   inst.runOnMainSync{witness(a,"resumed");assertEquals("等待新的检测结果",a.diagnostics().third);a.applyForTest(102,old)};inst.waitForIdleSync()
   inst.runOnMainSync{witness(a,"old-result");assertEquals(0,a.faceCountForTest());assertEquals("等待新的检测结果",a.diagnostics().third);a.applyForTest(103,a.epochForTest())};inst.waitForIdleSync()
   inst.runOnMainSync{witness(a,"new-result");assertEquals(1,a.faceCountForTest());assertTrue(a.diagnostics().third.contains("帧 103"))}
   assertTrue(events.any{it.first==102L && it.second=="CANCELLED_BEFORE_APPLY"});assertFalse(events.any{it.first==102L && it.second=="APPLIED"})
  }finally{finish(a)}
 }
 @Test fun synchronousProviderFailureClearsPendingAndAllowsRetry(){checkSynchronousBindingFailure(false)}
 @Test fun synchronousListenerFailureClearsPendingAndAllowsRetry(){checkSynchronousBindingFailure(true)}
 private fun checkSynchronousBindingFailure(listener:Boolean){val a=launch();val attempts=AtomicInteger()
  try{await{events.any{it.second=="MODEL_READY"}};inst.waitForIdleSync()
   val fault:()->Unit={attempts.incrementAndGet();throw IllegalStateException("injected synchronous camera initialization")}
   if(listener)M3TestHooks.beforeListener=fault else M3TestHooks.beforeProvider=fault
   inst.runOnMainSync{M3TestHooks.suppressCamera=false;try{repeat(2){a.retryBindingForTest();assertFalse(a.bindingPendingForTest());assertEquals(0,a.faceCountForTest());assertTrue(a.diagnostics().third.startsWith("相机启动失败"))}}finally{M3TestHooks.suppressCamera=true}}
   assertEquals(2,attempts.get());assertEquals(0,a.diagnostics().second)
  }finally{finish(a)}
 }
 private fun checkFrameFailure(prefix:String,reject:Boolean=false){val a=launch();try{await{events.any{it.second=="MODEL_READY"}};if(reject)a.rejectInferenceForTest();inst.runOnMainSync{a.seedOverlayForTest();assertEquals(1,a.faceCountForTest())};val closes=AtomicInteger();a.consume(syntheticImage(closed=closes));await{events.any{it.first==1L && it.second.startsWith(prefix)}};await{!a.busyForTest()};assertEquals(1,closes.get());assertEquals(1,events.count{it.first==1L && it.second.startsWith("FAILED_")});assertFalse(events.any{it.first==1L && it.second=="APPLIED"});inst.runOnMainSync{assertTrue(a.diagnostics().third.contains("检测失败"));assertEquals(0,a.faceCountForTest())}}finally{finish(a)}}
 @Test fun closeFailureStillTerminatesInactiveAndAcceptedFrames(){
  for(inactive in listOf(true,false)){
   val a=launch()
   try{await{events.any{it.second=="MODEL_READY"}}
    if(inactive)scenario.moveToState(androidx.lifecycle.Lifecycle.State.CREATED)
    val closes=AtomicInteger();val base=syntheticImage(closed=closes)
    val broken=object:androidx.camera.core.ImageProxy by base {
     override fun close(){base.close();throw IllegalStateException("injected ImageProxy close")}
    }
    a.consume(broken)
    val expected=if(inactive)"FAILED_CLOSE_IllegalStateException" else "FAILED_CONVERT_OR_SUBMIT_IllegalStateException"
    await{events.any{it.first==1L && it.second==expected}};await{!a.busyForTest()}
    assertEquals(1,closes.get());assertEquals(1,events.count{it.first==1L && it.second.startsWith("FAILED_")})
    assertFalse(events.any{it.first==1L && it.second in listOf("SUBMITTED","APPLIED")})
    if(inactive)scenario.moveToState(androidx.lifecycle.Lifecycle.State.RESUMED)
    val recoveryCloses=AtomicInteger();a.consume(syntheticImage(closed=recoveryCloses))
    await{events.any{it.first==2L && (it.second=="APPLIED" || it.second=="DROPPED_NO_TRANSFORM")}}
    await{!a.busyForTest()};assertEquals(1,recoveryCloses.get())
   }finally{finish(a)}
  }
 }
 @Test fun busyCasRejectionAndCloseFailurePreserveOwner(){
  val entered=CountDownLatch(1);val release=CountDownLatch(1)
  M3TestHooks.beforeRun={entered.countDown();check(release.await(15,TimeUnit.SECONDS))}
  val a=launch()
  try{await{events.any{it.second=="MODEL_READY"}};a.consume(syntheticImage());assertTrue(entered.await(10,TimeUnit.SECONDS))
   val closes=AtomicInteger();val base=syntheticImage(closed=closes)
   a.consume(object:androidx.camera.core.ImageProxy by base{override fun close(){base.close();throw IllegalStateException("injected busy close")}})
   assertTrue(a.busyForTest());assertEquals(1,closes.get());assertEquals(1,events.count{it.first==2L && it.second=="FAILED_CLOSE_IllegalStateException"})
   assertFalse(events.any{it.first==2L && it.second=="SUBMITTED"});release.countDown();M3TestHooks.beforeRun=null
   await{!a.busyForTest()};a.consume(syntheticImage());await{events.any{it.first==3L && (it.second=="APPLIED" || it.second=="DROPPED_NO_TRANSFORM")}};await{!a.busyForTest()}
  }finally{release.countDown();finish(a)}
 }
 @Test fun completedDecisionCannotRestoreBusinessAfterTemplateMutation(){
  val a=launch();val name="ui-version-${java.util.UUID.randomUUID()}.db";val context=inst.targetContext
  try{await{events.any{it.second=="MODEL_READY"}}
   com.faceoslab.identity.IdentityRepository.isolated(context,name).use{r->com.faceoslab.identity.BusinessPipeline(context,r).use{p->
    val contract=listOf("edgeface_xxs","minifas_v2").joinToString("|"){id->org.json.JSONObject(context.assets.open("m4/$id.json").bufferedReader().use{it.readText()}).getString("onnx_sha256")}+"|alignment-similarity-rgb112-v1"
    val v=FloatArray(512){if(it==0)1f else 0f};val id=r.save("synthetic",listOf(v),contract,0)
    for(replace in listOf(true,false)){
     val version=r.snapshot(contract).also{it.entries.forEach{e->e.templates.forEach{it.fill(0f)}}}.version
     val pending=com.faceoslab.identity.BusinessPipeline.Result("obsolete business",version,3,p.enrollment.token())
     if(replace)r.save("replacement",listOf(v),contract,version,id) else r.delete(id)
     inst.runOnMainSync{a.intent.putExtra("enroll","synthetic");a.updateBusiness(pending,a.epochForTest(),p);assertNull(a.businessStateForTest().first);assertFalse(a.businessStateForTest().second)}
    }
   }}
  }finally{finish(a);context.deleteDatabase(name);java.security.KeyStore.getInstance("AndroidKeyStore").apply{load(null);deleteEntry("faceos-test-$name")}}
 }
 @Test fun businessEvidenceExpiresWithoutNewFrameAndOldTimerCannotClearNewResult(){
  val a=launch();val context=inst.targetContext;val name="expiry-${java.util.UUID.randomUUID()}.db"
  try{await{events.any{it.second=="MODEL_READY"}};com.faceoslab.identity.IdentityRepository.isolated(context,name).use{r->com.faceoslab.identity.BusinessPipeline(context,r).use{p->
   inst.runOnMainSync{witness(a,"expiry-submit");a.updateBusiness(com.faceoslab.identity.BusinessPipeline.Result("synthetic-current",-1,validUntilMs=android.os.SystemClock.elapsedRealtime()+80),a.epochForTest(),p);assertEquals("synthetic-current",a.businessStateForTest().first)}
   var cleared=false;await{inst.runOnMainSync{cleared=a.businessStateForTest().first==null};cleared};inst.runOnMainSync{witness(a,"expiry-cleared");assertTrue(a.diagnostics().third.contains("过期"))}
   inst.runOnMainSync{a.updateBusiness(com.faceoslab.identity.BusinessPipeline.Result("old",-1,validUntilMs=android.os.SystemClock.elapsedRealtime()+80),a.epochForTest(),p);a.updateBusiness(com.faceoslab.identity.BusinessPipeline.Result("new",-1),a.epochForTest(),p)}
   Thread.sleep(150);inst.waitForIdleSync();inst.runOnMainSync{witness(a,"replacement-survives");assertEquals("new",a.businessStateForTest().first)}
  }}}finally{finish(a);context.deleteDatabase(name);java.security.KeyStore.getInstance("AndroidKeyStore").apply{load(null);deleteEntry("faceos-test-$name")}}
 }
}
