package com.faceoslab.identity
import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

object ScoreCaptureStore {
 fun save(context:Context,attempt:String,rows:List<ScoreCapture.Sample>,reason:String,purpose:ScoreCapture.Purpose=ScoreCapture.Purpose.SELF,cameraSession:String=attempt,candidateMap:Map<String,String> = emptyMap(),syntheticOnly:Boolean=false,captureEndMs:Long?=null):File {
  require(attempt.matches(Regex("[a-f0-9-]{36}")))
  val root=File(context.filesDir,"m4-private-scores");check(root.exists() || root.mkdirs())
  require(cameraSession.matches(Regex("[a-f0-9-]{36}")))
  val fileId=java.util.UUID.randomUUID().toString()
  val mappingRoot=File(context.filesDir,"m4-private-maps");check(mappingRoot.exists() || mappingRoot.mkdirs())
  val mapping=JSONObject().put("schema","m4-candidate-map-v1").put("camera_session",cameraSession).put("candidates",JSONObject(candidateMap))
  val mappingFile=File(mappingRoot,"$fileId.json")
  java.io.FileOutputStream(mappingFile).use{it.write(mapping.toString().toByteArray(Charsets.UTF_8));it.fd.sync()}
  val assets=JSONObject()
  for(path in listOf("m3/spec.json","m4/edgeface_xxs.json","m4/minifas_v2.json")) assets.put(path,JSONObject(context.assets.open(path).bufferedReader().use{it.readText()}))
  val array=JSONArray()
  rows.forEach {s->array.put(JSONObject().put("frame_id",s.frame).put("time_ms",s.elapsedMs).put("epoch",s.epoch).put("target",s.target).put("template_version",s.templateVersion).put("outcome",s.outcome).put("pad",s.pad?:JSONObject.NULL).put("cosine",s.cosine?:JSONObject.NULL).put("gap",s.gap?:JSONObject.NULL).put("candidates",s.candidates).put("config_version",s.configVersion).put("top_candidate",s.topCandidate?:JSONObject.NULL))}
  val data=JSONObject().put("schema","m4-score-capture-v2").put("contract_revision",2).put("file_id",fileId).put("camera_session",cameraSession).put("pad_history","reset-before-arm").put("denominator","admitted-frames;busy-callbacks-not-samples").put("time_basis","policy-start-relative;model-error=error-observed-relative").put("synthetic_only",syntheticOnly).put("participant",purpose.participant).put("consent_reference",purpose.consent).put("attempt",attempt).put("session",cameraSession).put("device",android.os.Build.MODEL).put("date",java.time.LocalDate.now().toString()).put("alignment","alignment-similarity-rgb112-v1").put("assets",assets).put("stop_reason",reason).put("label",purpose.label).put("rows",array)
  if(captureEndMs!=null){require(captureEndMs>=0 && rows.all{it.elapsedMs<=captureEndMs});data.put("capture_end_ms",captureEndMs).put("end_time_basis","capture-stop-relative")}
  val dest=File(root,"$fileId.json");check(!dest.exists())
  val temp=File(root,"$fileId.tmp")
  try {java.io.FileOutputStream(temp).use{it.write(data.toString().toByteArray(Charsets.UTF_8));it.fd.sync()};check(temp.renameTo(dest));return dest}finally{temp.delete()}
 }
}
