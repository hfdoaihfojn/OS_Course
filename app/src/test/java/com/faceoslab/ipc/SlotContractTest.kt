package com.faceoslab.ipc
import org.junit.Assert.*
import org.junit.Test
class SlotContractTest {
 @Test fun shapesAndOverflow(){assertTrue(SlotContract.valid("BYTES",65536,1,65536,65536));assertTrue(SlotContract.valid("GRAY8",16,8,128,65536));assertTrue(SlotContract.valid("F32",8,4,128,65536));assertFalse(SlotContract.valid("F32",Int.MAX_VALUE,Int.MAX_VALUE,1,65536));assertFalse(SlotContract.valid("GRAY8",0,8,0,65536));assertFalse(SlotContract.valid("RGBA",1,1,4,65536));assertFalse(SlotContract.valid("BYTES",65537,1,65537,65536))}
 @Test fun logicalTerminalDoesNotRelease(){val o=SlotOwnership();o.acquire(1);o.quarantine();assertFalse(o.writable());assertFalse(o.release(2));assertTrue(o.occupied);assertTrue(o.release(1));assertFalse(o.release(1));assertFalse(o.writable())}
 @Test fun releaseAllowsNextRequestOnly(){val o=SlotOwnership();o.acquire(1);assertFalse(o.writable());assertTrue(o.release(1));assertTrue(o.writable());o.acquire(2);assertFalse(o.release(1));assertTrue(o.occupied)}
}
