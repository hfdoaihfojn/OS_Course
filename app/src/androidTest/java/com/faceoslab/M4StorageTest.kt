package com.faceoslab
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.identity.IdentityRepository
import org.junit.Test
import org.junit.Assert.*
import java.util.UUID
import java.security.KeyStore
class M4StorageTest {
 private val context=InstrumentationRegistry.getInstrumentation().targetContext
 private fun vector()=FloatArray(512){if(it==0)1f else 0f}
 private fun cleanup(name:String){context.deleteDatabase(name);KeyStore.getInstance("AndroidKeyStore").apply{load(null);deleteEntry("faceos-test-$name")}}
 @Test fun persistenceDeletionAndStaleVersion(){val name="test-${UUID.randomUUID()}.db"
  try{
   var id=""
   IdentityRepository.isolated(context,name).use{r->assertEquals(0,r.snapshot("test-v1").entries.size);id=r.save("synthetic",listOf(vector()),"test-v1",0);assertFalse(r.isCurrent(0));assertThrows(IllegalStateException::class.java){r.save("stale",listOf(vector()),"test-v1",0)}}
   IdentityRepository.isolated(context,name).use{r->val s=r.snapshot("test-v1");assertEquals(1,s.entries.size);assertArrayEquals(vector(),s.entries.single().templates.single(),1e-6f);assertTrue(r.isCurrent(s.version));r.delete(id);assertFalse(r.isCurrent(s.version));assertTrue(r.snapshot("test-v1").entries.isEmpty())}
   IdentityRepository.isolated(context,name).use{assertTrue(it.snapshot("test-v1").entries.isEmpty())}
  }finally{cleanup(name)}
 }
 @Test fun missingKeyAndWrongContractFailClosed(){val name="test-${UUID.randomUUID()}.db"
  try{IdentityRepository.isolated(context,name).use{r->val id=r.save("synthetic",listOf(vector()),"test-v1",0);assertThrows(IdentityRepository.UnreadableTemplate::class.java){r.snapshot("different")}
   KeyStore.getInstance("AndroidKeyStore").apply{load(null);deleteEntry("faceos-test-$name")}
   assertThrows(IdentityRepository.UnreadableTemplate::class.java){r.snapshot("test-v1")};assertThrows(IllegalStateException::class.java){r.save("new",listOf(vector()),"test-v1",1)}
   r.delete(id);assertTrue(r.snapshot("test-v1").entries.isEmpty())
  }}finally{cleanup(name)}
 }
 @Test fun uniqueIvAndCiphertextTamperingRejected(){val name="test-${UUID.randomUUID()}.db"
  try{
   IdentityRepository.isolated(context,name).use{r->r.save("a",listOf(vector()),"test-v1",0);r.save("b",listOf(vector()),"test-v1",1)}
   android.database.sqlite.SQLiteDatabase.openDatabase(context.getDatabasePath(name).path,null,android.database.sqlite.SQLiteDatabase.OPEN_READWRITE).use{db->
    db.rawQuery("SELECT id,iv,encrypted FROM identities ORDER BY createdMs",null).use{c->assertTrue(c.moveToFirst());val id=c.getString(0);val first=c.getBlob(1);val encrypted=c.getBlob(2);assertTrue(c.moveToNext());assertFalse(first.contentEquals(c.getBlob(1)));assertFalse(encrypted.contentEquals(c.getBlob(2)));encrypted[0]=(encrypted[0].toInt() xor 1).toByte();db.execSQL("UPDATE identities SET encrypted=? WHERE id=?",arrayOf(encrypted,id))}
   }
   IdentityRepository.isolated(context,name).use{r->assertThrows(IdentityRepository.UnreadableTemplate::class.java){r.snapshot("test-v1")}}
  }finally{cleanup(name)}
 }

 @Test fun confirmedReplacementKeepsIdAndRejectsStaleReview(){val name="test-${UUID.randomUUID()}.db"
  try{IdentityRepository.isolated(context,name).use{r->val id=r.save("first",listOf(vector()),"test-v1",0);val updated=FloatArray(512){if(it==1)1f else 0f};assertEquals(id,r.save("updated",listOf(updated),"test-v1",1,id));val snapshot=r.snapshot("test-v1");assertEquals(1,snapshot.entries.size);assertEquals("updated",snapshot.entries.single().nickname);assertArrayEquals(updated,snapshot.entries.single().templates.single(),1e-6f);assertThrows(IllegalStateException::class.java){r.save("stale",listOf(vector()),"test-v1",1,id)};r.delete(id);assertThrows(IllegalStateException::class.java){r.save("removed",listOf(vector()),"test-v1",3,id)};assertTrue(r.snapshot("test-v1").entries.isEmpty())}}finally{cleanup(name)}
 }

 @Test fun laterRowFailureWipesEarlierDecodedArrays(){
  for(mode in listOf("ciphertext","iv","contract")){
   val name="cleanup-${UUID.randomUUID()}.db"
   try{IdentityRepository.isolated(context,name).use{r->
    r.save("first",listOf(vector()),"test-v1",0);r.save("second",listOf(vector()),"test-v1",1)
    android.database.sqlite.SQLiteDatabase.openDatabase(context.getDatabasePath(name).path,null,android.database.sqlite.SQLiteDatabase.OPEN_READWRITE).use{db->
     db.rawQuery("SELECT id,encrypted FROM identities ORDER BY createdMs",null).use{c->assertTrue(c.moveToFirst());assertTrue(c.moveToNext());val id=c.getString(0)
      when(mode){
       "ciphertext"->{val bytes=c.getBlob(1);bytes[0]=(bytes[0].toInt() xor 1).toByte();db.execSQL("UPDATE identities SET encrypted=? WHERE id=?",arrayOf(bytes,id))}
       "iv"->db.execSQL("UPDATE identities SET iv=? WHERE id=?",arrayOf(byteArrayOf(),id))
       else->db.execSQL("UPDATE identities SET contract=? WHERE id=?",arrayOf("wrong",id))
      }
     }
    }
    val allocated=mutableListOf<FloatArray>();r.decodedArrayObserverForTest={allocated.add(it)}
    try{assertThrows(IdentityRepository.UnreadableTemplate::class.java){r.snapshot("test-v1")};assertTrue(allocated.isNotEmpty());assertTrue(allocated.all{v->v.all{it==0f}});assertFalse(r.isCurrent(2))}finally{r.decodedArrayObserverForTest=null}
   }}finally{cleanup(name)}
  }
 }
}
