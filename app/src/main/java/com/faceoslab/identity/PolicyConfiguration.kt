package com.faceoslab.identity
import org.json.JSONObject
import java.security.MessageDigest

/** Production stays closed. The parser validates candidate artifacts for controlled tests. */
object PolicyConfiguration {
 const val ALIGNMENT="alignment-similarity-rgb112-v1"
 const val MATCHER="max-template-cosine-l2-512-v1"
 const val PAD="minifas-v2-context2.7-softmax1-window-v1"
 data class Loaded(val policy:DecisionPolicy?,val digest:String,val expiresAtMs:Long,val message:String,val evidenceAgeMs:Long=1500)
 // Release authorization must be granted separately in source review.
 // The approved offline configuration is never a production asset approval.
 fun load():Loaded = Loaded(null,"",0,"正式策略未启用（研究采集仍按未标定处理）")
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
  require(checkNotNull(identity.margin)>0)
  val pad=PadStability.Policy(c.getDouble("live"),c.getDouble("attack"),temporal.getInt("samples"),temporal.getLong("max_gap_ms"),temporal.getLong("window_ms"),digest)
  return Loaded(DecisionPolicy(identity,pad),digest,until,"已加载批准的标定配置",pad.maxGapMs)
 }
}
