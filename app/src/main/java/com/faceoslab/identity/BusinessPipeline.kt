package com.faceoslab.identity

import android.content.Context
import com.faceoslab.camera.ScrfdDetector
import com.faceoslab.core.inference.ModelPreprocessing.Rgb
import org.json.JSONObject

/** One inference worker owns models and temporal state. No frame or embedding is persisted here. */
class BusinessPipeline private constructor(context:Context, private val repository:IdentityRepository,private val secureEnrollment:Boolean,private val fixture:SyntheticFixture?,private val diagnostic:Boolean=false,private val classroom:Boolean=false):java.io.Closeable {
 constructor(context:Context,repository:IdentityRepository=IdentityRepository.get(context)):this(context,repository,false,null)
 /** Debug instrumentation only: real models still run, PAD decision input is explicitly synthetic. */
 internal data class SyntheticFixture(val configuration:PolicyConfiguration.Loaded,val monotonic:()->Long,val wall:()->Long,val padScore:()->Double)
 companion object {
  internal fun classroom(context:Context,repository:IdentityRepository=IdentityRepository.classroom(context)):BusinessPipeline {
   ClassroomDemo.verifyModels(context)
   return BusinessPipeline(context,repository,true,null,classroom=true)
  }
  /** Available to the isolated diagnostic APK with an explicit repository only. */
  internal fun frozenDiagnostic(context:Context,repository:IdentityRepository):BusinessPipeline {
   check(context.packageName=="com.faceoslab.diagnostic")
   return BusinessPipeline(context,repository,false,null,true)
  }
  internal fun synthetic(context:Context,repository:IdentityRepository,fixture:SyntheticFixture,classroom:Boolean=false):BusinessPipeline {check(context.applicationInfo.flags and android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE != 0);return BusinessPipeline(context,repository,true,fixture,classroom=classroom)}}
 private fun monotonic()=fixture?.monotonic?.invoke() ?: android.os.SystemClock.elapsedRealtime()
 private fun wall()=fixture?.wall?.invoke() ?: System.currentTimeMillis()

 private val contract=listOf("edgeface_xxs","minifas_v2").joinToString("|"){id->JSONObject(context.assets.open("m4/$id.json").bufferedReader().use{it.readText()}).getString("onnx_sha256")}+"|alignment-similarity-rgb112-v1"
 val enrollment=EnrollmentBuffer{monotonic()}
 private val embedder=Embedder(context)
 private val pad=try{PadClassifier(context)}catch(e:Exception){embedder.close();throw e}
 // Until calibration has independent evidence, scores cannot assert identity or liveness.
 private val configuration=fixture?.configuration ?: if(classroom)
  PolicyConfiguration.Loaded(FrozenDiagnosticPolicy.create(),FrozenDiagnosticPolicy.CONFIG_SHA,Long.MAX_VALUE,"单身份课堂演示")
 else PolicyConfiguration.load()
 private val secureGate=SecureEnrollmentGate{monotonic()}
 @Volatile private var secureKey:SecureEnrollmentGate.Key?=null
 private var pendingSave:Pair<Review,String>?=null // Owned by the inference worker.
 private val decisionPolicy=if(diagnostic) FrozenDiagnosticPolicy.create() else configuration.policy?:DecisionPolicy()
 private val candidateAliases=java.util.concurrent.ConcurrentHashMap<String,String>()
 fun policyVersion()=if(diagnostic) FrozenDiagnosticPolicy.CONFIG_SHA else configuration.digest.ifBlank{"unconfigured"}
 fun privateCandidateMap():Map<String,String> = candidateAliases.entries.associate{it.value to it.key}
 private val resultGeneration=java.util.concurrent.atomic.AtomicLong()
 private var session=-1L
 private var lastBox:FloatArray?=null
 private var target=0L
 private var lastTime=-1L
 data class Result(val text:String,val templateVersion:Long,val sampleCount:Int=0,val enrollmentToken:Long=0,val validUntilMs:Long=Long.MAX_VALUE,val scores:ScoreCapture.Sample?=null,val generation:Long=0,val classroomSaved:Boolean=false,val policyStatus:DecisionPolicy.Status?=null)
 fun process(image:Rgb,faces:List<ScrfdDetector.Face>,epoch:Long,timeMs:Long,collectScores:Boolean=false,event:(String)->Unit):Result = try {
  processFrame(image,faces,epoch,timeMs,event,collectScores).copy(generation=resultGeneration.get())
 }catch(e:Exception){reset();throw e}
 private fun processFrame(image:Rgb,faces:List<ScrfdDetector.Face>,epoch:Long,timeMs:Long,event:(String)->Unit,collectScores:Boolean):Result {
  val startedMs=monotonic()
  val captureToken=enrollment.token()
  if(session!=epoch || lastTime<0 || timeMs-lastTime>1500){reset();session=epoch}
  lastTime=timeMs
  if(faces.size!=1){reset();return Result(if(faces.isEmpty())"无人脸" else "多人：等待唯一目标，身份与活体结果已失效",-1)}
  val face=faces.single();val box=face.box
  if(lastBox?.let{overlap(it,box)<.5f}!=false){target++;resultGeneration.incrementAndGet();decisionPolicy.clear();enrollment.invalidate()}
  lastBox=box.copyOf()
  val left=box[0].toInt().coerceIn(0,image.width-1);val top=box[1].toInt().coerceIn(0,image.height-1)
  val right=box[2].toInt().coerceIn(0,image.width-1);val bottom=box[3].toInt().coerceIn(0,image.height-1)
  if(right-left<20 || bottom-top<20){reset();return Result("人脸过小，证据不足",-1)}
  val transform=FaceAlignment.fit(face.points)
  if(transform.rmse>5.0){reset();return Result("姿态/关键点质量不足",-1)}
  event("PAD_START");val rawScore=pad.score(image,intArrayOf(left,top,right-left,bottom-top));val score=fixture?.padScore?.invoke() ?: rawScore;event("PAD_END")
  event("EMBED_START");val feature=embedder.extract(image,face.points);event("EMBED_END")
  try{
   val snapshot=repository.snapshot(contract)
   try{
    val decision=decisionPolicy.evaluate(PadStability.Key(epoch,target,snapshot.version,0),timeMs,score,feature,snapshot.entries.map{IdentityMatching.Candidate(it.id,it.templates)})
    if(diagnostic){
     return Result("仅诊断 · ${decision.status.name}",snapshot.version,enrollmentToken=captureToken,
      validUntilMs=startedMs+configuration.evidenceAgeMs)
    }
    val expired=configuration.policy!=null && !EvidenceClock.configValid(wall(),configuration.expiresAtMs)
    if(expired)decisionPolicy.clear()
    val text=if(expired)"标定配置已过期，拒绝放行" else when(decision.status){
     DecisionPolicy.Status.UNCALIBRATED->"三模型已执行；${configuration.message}，暂不作判定"
     DecisionPolicy.Status.INSUFFICIENT->"活体证据不足，暂不判定身份"
     DecisionPolicy.Status.ATTACK_SUSPECTED->"疑似攻击，身份结果已失效"
     DecisionPolicy.Status.UNKNOWN->if(classroom && snapshot.entries.isEmpty())"真人证据有效；尚无课堂身份" else if(classroom)"真人证据有效；未知身份" else "未知身份"
     DecisionPolicy.Status.UNCERTAIN->"匹配不确定，拒绝放行"
     DecisionPolicy.Status.MATCH->"真人证据有效；已注册身份：${snapshot.entries.firstOrNull{it.id==decision.identityId}?.nickname?:"模板已失效"}"
    }
    val remainingAge=if(configuration.policy==null)configuration.evidenceAgeMs else (configuration.expiresAtMs-wall()).coerceIn(0L,configuration.evidenceAgeMs)
    val deadline=minOf(startedMs+configuration.evidenceAgeMs,monotonic()+remainingAge)
    val liveEvidence=decision.status in setOf(DecisionPolicy.Status.MATCH,DecisionPolicy.Status.UNKNOWN,DecisionPolicy.Status.UNCERTAIN)
    if(!secureEnrollment)enrollment.offer(captureToken,EnrollmentBuffer.Key(epoch,target,snapshot.version),timeMs,feature)
    else {
     val k=SecureEnrollmentGate.Key(epoch,target,snapshot.version,configuration.digest,captureToken)
     if(secureKey!=null && secureKey!=k){secureGate.clear();enrollment.invalidate()}
     secureKey=k
     if(configuration.policy==null || expired || (classroom && (snapshot.entries.isNotEmpty() || monotonic()>=deadline)) || decision.status==DecisionPolicy.Status.ATTACK_SUSPECTED){secureGate.clear();enrollment.invalidate()}
     else if(enrollment.count()<3){
      if(liveEvidence){enrollment.offer(captureToken,EnrollmentBuffer.Key(epoch,target,snapshot.version),timeMs,feature);if(enrollment.count()==3)secureGate.hold(k)}
      else enrollment.invalidate()
     }else{if(!secureGate.current(k))enrollment.invalidate() else secureGate.observe(k,liveEvidence,deadline)}
    }
    pendingSave?.let { (review,nickname) ->
     if(!isCurrent(review)) pendingSave=null
     else if(liveEvidence && monotonic()<deadline){
      pendingSave=null
      val samples=enrollment.ready(review.token)?.second ?: error("课堂采样已失效")
      val matches=try {
       IdentityMatching.match(feature,listOf(IdentityMatching.Candidate("enrollment",samples)),FrozenDiagnosticPolicy.identity).id!=null
      }finally{samples.forEach{it.fill(0f)}}
      if(!matches){
       reset()
       return Result("确认人脸与采样不符，请重新采样",-1)
      }
      commitSecure(review,nickname,false)
      return Result("课堂身份已保存",-1,classroomSaved=true)
     }
    }
    val measurement=if(collectScores){
     val ranked=snapshot.entries.map{entry->entry.id to entry.templates.maxOf{IdentityMatching.cosine(feature,it)}}.sortedByDescending{it.second}
     ScoreCapture.Sample(0,timeMs,epoch,target,snapshot.version,"MODEL_RESULT",score.toDouble(),ranked.firstOrNull()?.second,if(ranked.size>1)ranked[0].second-ranked[1].second else null,ranked.size,configuration.digest.ifBlank{"unconfigured"},ranked.firstOrNull()?.first?.let{candidateAliases.getOrPut(it){java.util.UUID.randomUUID().toString()}})
    }else null
    return Result(text,snapshot.version,enrollment.count(),captureToken,deadline,measurement,policyStatus=decision.status)
   }finally{snapshot.entries.forEach{entry->entry.templates.forEach{it.fill(0f)}}}
  }finally{feature.fill(0f)}
 }
 fun isCurrent(result:Result)=result.generation==resultGeneration.get() && monotonic()<result.validUntilMs && (configuration.policy==null || EvidenceClock.configValid(wall(),configuration.expiresAtMs)) && (result.templateVersion<0 || (repository.isCurrent(result.templateVersion) && enrollment.current(result.enrollmentToken)))
 fun isCurrent(review:Review)=repository.isCurrent(review.version) && enrollment.current(review.token) && (!secureEnrollment || (configuration.policy!=null && EvidenceClock.configValid(wall(),configuration.expiresAtMs) && secureKey?.let{secureGate.current(it)}==true))
 private fun overlap(a:FloatArray,b:FloatArray):Float {val w=(minOf(a[2],b[2])-maxOf(a[0],b[0])).coerceAtLeast(0f);val h=(minOf(a[3],b[3])-maxOf(a[1],b[1])).coerceAtLeast(0f);val inter=w*h;return inter/((a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-inter).coerceAtLeast(1f)}
 fun reset(){resultGeneration.incrementAndGet();pendingSave=null;secureGate.clear();secureKey=null;enrollment.invalidate();lastBox=null;lastTime=-1;decisionPolicy.clear()}
 data class Review(val token:Long,val version:Long,val nearestId:String?,val nearestName:String?,val score:Double?)
 fun review(token:Long):Review {
  check(!diagnostic){"诊断模式不支持注册"}
  val candidate=checkNotNull(enrollment.ready(token)){"采样已失效，请重试"}
  try{val snapshot=repository.snapshot(contract);try{
   check(snapshot.version==candidate.first.version){"模板库已变化，请重新采样"}
   val ranked=snapshot.entries.map{entry->entry to candidate.second.maxOf{q->entry.templates.maxOf{IdentityMatching.cosine(q,it)}}}.maxByOrNull{it.second}
   return Review(token,snapshot.version,ranked?.first?.id,ranked?.first?.nickname,ranked?.second)
  }finally{snapshot.entries.forEach{e->e.templates.forEach{it.fill(0f)}}}}finally{candidate.second.forEach{it.fill(0f)}}
 }
 fun requestSecureSave(review:Review){check(secureEnrollment && isCurrent(review));secureGate.request(checkNotNull(secureKey));decisionPolicy.clear()}
 internal fun confirmClassroomEnrollment(review:Review,nickname:String){
  check(classroom && review.nearestId==null)
  require(nickname.isNotBlank() && nickname.length<=40)
  requestSecureSave(review)
  pendingSave=review to nickname
 }
 fun save(review:Review,nickname:String,replace:Boolean){
  check(!diagnostic && !classroom){"当前模式不支持直接保存"}
  if(secureEnrollment)commitSecure(review,nickname,replace) else persist(review,nickname,replace)
 }
 private fun commitSecure(review:Review,nickname:String,replace:Boolean){
  check(isCurrent(review))
  secureGate.commit(checkNotNull(secureKey)){persist(review,nickname,replace)}
 }
 private fun persist(review:Review,nickname:String,replace:Boolean){
  if(classroom)check(!replace && review.nearestId==null && repository.summaries().isEmpty()){"课堂库已有身份"}
  enrollment.commit(review.token,review.version){templates->
   if(secureEnrollment)check(configuration.policy!=null && EvidenceClock.configValid(wall(),configuration.expiresAtMs)){"正式配置无效或过期"}
   repository.save(nickname,templates,contract,review.version,if(replace)checkNotNull(review.nearestId) else null)
  }
 }
 override fun close(){enrollment.clear();try{embedder.close()}finally{pad.close()}}
}
