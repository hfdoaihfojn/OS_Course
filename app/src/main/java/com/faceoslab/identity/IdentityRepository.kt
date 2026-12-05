package com.faceoslab.identity

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import androidx.room.*
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import java.nio.ByteBuffer
import java.util.UUID

@Entity(tableName="identities")
data class IdentityRow(@PrimaryKey val id:String,val nickname:String,val iv:ByteArray,val encrypted:ByteArray,val contract:String,val createdMs:Long)
@Entity(tableName="revision")
data class Revision(@PrimaryKey val id:Int=1,val version:Long=0)
@Dao interface IdentityDao {
 @Query("SELECT * FROM identities ORDER BY createdMs") fun all():List<IdentityRow>
 @Insert(onConflict=OnConflictStrategy.ABORT) fun insert(row:IdentityRow)
 @Query("DELETE FROM identities WHERE id=:id") fun delete(id:String):Int
 @Query("SELECT version FROM revision WHERE id=1") fun version():Long?
 @Insert(onConflict=OnConflictStrategy.REPLACE) fun revision(value:Revision)
}
@Database(entities=[IdentityRow::class,Revision::class],version=1,exportSchema=true)
abstract class IdentityDatabase:RoomDatabase(){abstract fun identities():IdentityDao}

/** Main-process owner; no plaintext persistence, no destructive migration or key fallback. */
class IdentityRepository private constructor(context:Context,private val databaseName:String,private val keyAlias:String):java.io.Closeable {
 private val db=Room.databaseBuilder(context.applicationContext,IdentityDatabase::class.java,databaseName).build()
 private val dao=db.identities()
 @Volatile private var observedVersion=-1L
 internal var decodedArrayObserverForTest:((FloatArray)->Unit)?=null
 data class Identity(val id:String,val nickname:String,val templates:List<FloatArray>)
 data class Snapshot(val version:Long,val entries:List<Identity>)
 class UnreadableTemplate(cause:Exception):IllegalStateException("模板不可读取，请删除失效身份并重新注册",cause)
 // Bind ciphertext to its row and exact model/alignment contract, preventing row swapping.
 private fun aad(row:IdentityRow)=(row.id+"|"+row.contract+"|"+row.nickname+"|"+row.createdMs).toByteArray(Charsets.UTF_8)
 private fun key(create:Boolean):SecretKey {
  val store=KeyStore.getInstance("AndroidKeyStore").apply{load(null)}
  val existing=store.getKey(keyAlias,null) as? SecretKey
  if(existing!=null)return existing
  check(create){"Template key missing"}
  return KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore").apply{
   init(KeyGenParameterSpec.Builder(keyAlias,KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT).setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).setRandomizedEncryptionRequired(true).build())
  }.generateKey()
 }
 @Synchronized fun snapshot(contract:String):Snapshot {
  val version=dao.version()?:0L;observedVersion=version
  val allocated=mutableListOf<FloatArray>()
  try {
  val entries=dao.all().map{row->
   try{
    check(row.contract==contract){"Model/alignment version mismatch"}
    val cipher=Cipher.getInstance("AES/GCM/NoPadding");cipher.init(Cipher.DECRYPT_MODE,key(false),GCMParameterSpec(128,row.iv));cipher.updateAAD(aad(row))
    val plaintext=cipher.doFinal(row.encrypted)
    try{val buffer=ByteBuffer.wrap(plaintext);val count=buffer.int;require(count in 1..5 && plaintext.size==4+count*512*4)
     Identity(row.id,row.nickname,List(count){FloatArray(512).also{v->allocated.add(v);decodedArrayObserverForTest?.invoke(v);for(i in v.indices)v[i]=buffer.float;require(v.all{it.isFinite()})}})
    }finally{plaintext.fill(0)}
   }catch(e:Exception){throw UnreadableTemplate(e)}
  }
  return Snapshot(version,entries)
  }catch(e:Exception){allocated.forEach{it.fill(0f)};observedVersion=-1L;throw e}
 }
 data class Summary(val id:String,val nickname:String)
 @Synchronized fun summaries()=dao.all().map{Summary(it.id,it.nickname)}
 @Synchronized fun version()=dao.version()?:0L
 @Synchronized fun save(nickname:String,templates:List<FloatArray>,contract:String,expectedVersion:Long,replaceId:String?=null):String {
  require(nickname.isNotBlank() && nickname.length<=40 && contract.isNotBlank() && templates.size in 1..5)
  check(version()==expectedVersion){"Template library changed; retry confirmation"}
  val normalized=templates.map{IdentityMatching.normalize(it)}
  val plain=ByteBuffer.allocate(4+normalized.size*512*4).putInt(normalized.size).apply{normalized.forEach{v->v.forEach{putFloat(it)}}}.array()
  try{
   // Existing ciphertext with missing key must not silently create an unrelated replacement key.
   val cipher=Cipher.getInstance("AES/GCM/NoPadding");cipher.init(Cipher.ENCRYPT_MODE,key(dao.all().isEmpty()))
   val row=IdentityRow((replaceId?:UUID.randomUUID().toString()),nickname.trim(),cipher.iv,byteArrayOf(),contract,System.currentTimeMillis())
   cipher.updateAAD(aad(row));val encrypted=row.copy(encrypted=cipher.doFinal(plain))
   observedVersion=-1L
   db.runInTransaction{check((dao.version()?:0)==expectedVersion);if(replaceId!=null)check(dao.delete(replaceId)==1){"Identity removed"};dao.insert(encrypted);dao.revision(Revision(version=expectedVersion+1))}
   observedVersion=expectedVersion+1
   return row.id
  }finally{plain.fill(0);normalized.forEach{it.fill(0f)}}
 }
 @Synchronized fun delete(id:String){observedVersion=-1L;db.runInTransaction{if(dao.delete(id)>0)dao.revision(Revision(version=(dao.version()?:0)+1))};observedVersion=dao.version()?:0L}
 /** Check again on the UI thread before displaying a result derived from a snapshot. */
 fun isCurrent(snapshotVersion:Long)=observedVersion>=0 && observedVersion==snapshotVersion
 @Synchronized override fun close()=db.close()
 companion object {
  @Volatile private var shared:IdentityRepository?=null
  @Synchronized fun get(context:Context)=shared?:IdentityRepository(context,"identities.db","faceos-identities-v1").also{shared=it}
  @Volatile private var classroom:IdentityRepository?=null
  @Synchronized internal fun classroom(context:Context)=classroom?:IdentityRepository(context,"classroom-identity.db","faceos-classroom-v1").also{classroom=it}
  internal fun isolated(context:Context,name:String)=IdentityRepository(context,name,"faceos-test-$name")
 }
}
