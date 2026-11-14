package com.faceoslab.identity
import android.content.Context
import org.json.JSONObject
import java.security.MessageDigest

/** Only a separately approved, hash-pinned build asset can enable production decisions. */
object PolicyConfiguration {
 const val ALIGNMENT="alignment-similarity-rgb112-v1"
 const val MATCHER="max-template-cosine-l2-512-v1"
 const val PAD="minifas-v2-context2.7-softmax1-window-v1"
 data class Loaded(val policy:DecisionPolicy?,val digest:String,val expiresAtMs:Long,val message:String,val evidenceAgeMs:Long=1500)
 fun load(context:Context):Loaded {
  val bytes=try{context.assets.open("m4/policy.json").use{it.readBytes()}}catch(_:java.io.IOException){return Loaded(null,"",0,"未标定：缺少正式配置")}
  return try {
   val approved=context.assets.open("m4/approved-policy.sha256").bufferedReader().use{it.readText().trim()}
   val bindings=JSONObject().put("alignment",ALIGNMENT).put("matcher",MATCHER).put("pad",PAD).put("preprocessing","m2-edge-rgb-normalized-pad-bgr-v1").put("detector_postprocess","scrfd640-letterbox-raw-nms-v1")
   val detector=JSONObject(context.assets.open("m3/spec.json").bufferedReader().use{it.readText()})
   bindings.put("scrfd_500m_kps_onnx",detector.getString("onnx_sha256")).put("scrfd_500m_kps_weights",detector.getString("weight_sha256"))
   for(id in listOf("edgeface_xxs","minifas_v2")){
    val spec=JSONObject(context.assets.open("m4/$id.json").bufferedReader().use{it.readText()})
    bindings.put(id+"_onnx",spec.getString("onnx_sha256")).put(id+"_weights",spec.getString("weight_sha256"))
   }
   parse(bytes,approved,bindings,System.currentTimeMillis())
  }catch(_:Exception){Loaded(null,"",0,"配置无效或版本不匹配，拒绝放行")}
 }
 internal fun parse(bytes:ByteArray,approved:String,expected:JSONObject,now:Long):Loaded {
  val digest=MessageDigest.getInstance("SHA-256").digest(bytes).joinToString(""){"%02x".format(it)}
  require(approved.matches(Regex("[0-9a-f]{64}")) && approved==digest)
  val json=JSONObject(bytes.toString(Charsets.UTF_8))
  require(json.getInt("schema")==1 && !json.getBoolean("synthetic_only") && json.getBoolean("production_approved"))
  val binding=json.getJSONObject("binding")
  require(binding.keys().asSequence().toSet()==expected.keys().asSequence().toSet());for(k in expected.keys())require(binding.getString(k)==expected.getString(k))
  require(json.getString("data_version").isNotBlank())
  require(json.getString("source_sha256").matches(Regex("[0-9a-f]{64}")))
  val from=json.getLong("valid_from_ms");val until=json.getLong("valid_until_ms");require(from<=now && now<until)
  val c=json.getJSONObject("candidate");val temporal=json.getJSONObject("temporal")
  val identity=IdentityMatching.Policy(c.getDouble("identity_threshold"),c.getDouble("margin"),digest)
  require(identity.margin>0)
  val pad=PadStability.Policy(c.getDouble("live"),c.getDouble("attack"),temporal.getInt("samples"),temporal.getLong("max_gap_ms"),temporal.getLong("window_ms"),digest)
  return Loaded(DecisionPolicy(identity,pad),digest,until,"已加载批准的标定配置",pad.maxGapMs)
 }
}
