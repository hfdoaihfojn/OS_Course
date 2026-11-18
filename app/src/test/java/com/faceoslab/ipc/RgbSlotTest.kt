package com.faceoslab.ipc
import org.junit.Assert.*
import org.junit.Test
class RgbSlotTest {
 @Test fun exactCapacityAndInvalidFrames(){
  assertTrue(RgbSlot.valid(720,1280,RgbSlot.CAPACITY));assertTrue(RgbSlot.valid(1280,720,RgbSlot.CAPACITY))
  assertFalse(RgbSlot.valid(721,1280,RgbSlot.CAPACITY));assertFalse(RgbSlot.valid(0,720,0))
  assertFalse(RgbSlot.valid(Int.MAX_VALUE,Int.MAX_VALUE,3));assertFalse(RgbSlot.valid(320,240,320*240))
 }
}
