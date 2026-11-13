package com.faceoslab.camera
/** One owner attempts release once; failures are returned so terminal accounting can still run. */
internal class FrameRelease(private val release:()->Unit){
 private var attempted=false
 fun attempt():Exception? {
  if(attempted)return null
  attempted=true
  return try{release();null}catch(e:Exception){e}
 }
}
