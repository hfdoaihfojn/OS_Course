package com.faceoslab.ipc

internal object RgbSlot {
 const val RECOVERY_VERSION=10
 const val EXIT_AT_RUN="M5D_EXIT_AT_RUN"
 const val CAMERA_REFERENCE_VERSION=7
 const val CAMERA_VERSION=6
 const val VERSION=4
 const val TWO_SLOT_VERSION=5
 const val CAPACITY=1280*720*3
 fun valid(width:Int,height:Int,length:Int):Boolean =
  width>0 && height>0 && maxOf(width,height)<=1280 && minOf(width,height)<=720 &&
   width.toLong()*height*3==length.toLong()
}
