package com.faceoslab.identity
import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

object ScoreCaptureStore {
 fun save(context:Context,attempt:String,rows:List<ScoreCapture.Sample>,reason:String,purpose:ScoreCapture.Purpose=ScoreCapture.Purpose.SELF):File {
  require(attempt.matches(Regex("[a-f0-9-]{36}")))
  val root=File(context.filesDir,"m4-private-scores");check(root.exists() || root.mkdirs())
  val assets=JSONObject()
  for(path in listOf("m3/spec.json","m4/edgeface_xxs.json","m4/minifas_v2.json")) assets.put(path,JSONObject(context.assets.open(path).bufferedReader().use{it.readText()}))
  val array=JSONArray()
  rows.forEach {s->array.put(JSONObject().put("frame_id",s.frame).put("time_ms",s.elapsedMs).put("epoch",s.epoch).put("target",s.target).put("template_version",s.templateVersion).put("outcome",s.outcome).put("pad",s.pad?:JSONObject.NULL).put("cosine",s.cosine?:JSONObject.NULL).put("gap",s.gap?:JSONObject.NULL).put("candidates",s.candidates))}
  val data=JSONObject().put("schema","m4-score-capture-v2").put("time_basis","policy-start-relative;model-error=error-observed-relative").put("synthetic_only",false).put("participant",purpose.participant).put("consent_reference",purpose.consent).put("attempt",attempt).put("session",attempt).put("device",android.os.Build.MODEL).put("date",java.time.LocalDate.now().toString()).put("alignment","alignment-similarity-rgb112-v1").put("assets",assets).put("stop_reason",reason).put("label",purpose.label).put("rows",array)
  val dest=File(root,"$attempt.json");check(!dest.exists())
  val temp=File(root,"$attempt.tmp")
  try {java.io.FileOutputStream(temp).use{it.write(data.toString().toByteArray(Charsets.UTF_8));it.fd.sync()};check(temp.renameTo(dest));return dest}finally{temp.delete()}
 }
}
