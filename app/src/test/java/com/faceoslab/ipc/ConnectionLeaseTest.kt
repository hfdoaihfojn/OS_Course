package com.faceoslab.ipc
import org.junit.Assert.*
import org.junit.Test
class ConnectionLeaseTest {
 @Test fun queuedReadyCannotReviveInvalidConnection(){
  for(reason in listOf("DISCONNECTED","BINDING_DIED","NULL_BINDING","UNBOUND")){
   val old=ConnectionLease();assertTrue(old.connected());val queuedReady={old.ready(1)}
   old.invalidate();assertFalse(reason,queuedReady());assertFalse(old.canSubmit());assertFalse(old.connected())
   val fresh=ConnectionLease();assertFalse(fresh.canSubmit());assertTrue(fresh.connected());assertTrue(fresh.ready(1));assertTrue(fresh.canSubmit());assertFalse(old.ready(1))
  }
 }
 @Test fun handshakeRequiresConnectionAndVersion(){val l=ConnectionLease();assertFalse(l.ready(1));assertTrue(l.connected());assertFalse(l.ready(999));assertFalse(l.canSubmit());assertTrue(l.ready(1));l.invalidate();assertFalse(l.canSubmit())}
}
