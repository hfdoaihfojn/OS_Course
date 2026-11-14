package com.faceoslab
import com.faceoslab.identity.PolicyConfiguration
import org.json.JSONObject
import org.junit.Test
import org.junit.Assert.*
import java.security.MessageDigest
class M4PolicyConfigurationTest {
 private fun payload()=JSONObject().put("schema",1).put("data_version","synthetic-fixture-only").put("synthetic_only",false).put("production_approved",true).put("binding",JSONObject().put("test","fixture-only")).put("source_sha256","a".repeat(64)).put("valid_from_ms",10).put("valid_until_ms",100).put("candidate",JSONObject().put("identity_threshold",.8).put("margin",.1).put("live",.8).put("attack",.2)).put("temporal",JSONObject().put("samples",2).put("max_gap_ms",100).put("window_ms",200))
 private fun bytes(j:JSONObject)=j.toString().toByteArray()
 private fun sha(b:ByteArray)=MessageDigest.getInstance("SHA-256").digest(b).joinToString(""){"%02x".format(it)}
 @Test fun approvedBindingParsesAndRejectsInvalidInputs(){
  val expected=JSONObject().put("test","fixture-only");val b=bytes(payload());assertNotNull(PolicyConfiguration.parse(b,sha(b),expected,20).policy)
  assertThrows(IllegalArgumentException::class.java){PolicyConfiguration.parse(b,"b".repeat(64),expected,20)}
  for(time in listOf(9L,100L))assertThrows(IllegalArgumentException::class.java){PolicyConfiguration.parse(b,sha(b),expected,time)}
  assertThrows(IllegalArgumentException::class.java){PolicyConfiguration.parse(b,sha(b),JSONObject().put("test","changed"),20)}
  for(j in listOf(payload().put("synthetic_only",true),payload().put("production_approved",false))){val bad=bytes(j);assertThrows(IllegalArgumentException::class.java){PolicyConfiguration.parse(bad,sha(bad),expected,20)}}
 }
}
