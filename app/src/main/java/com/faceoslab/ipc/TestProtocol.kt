package com.faceoslab.ipc
object TestProtocol {
 const val VERSION=1
 const val MAX_DELAY_MS=500
 fun valid(id:Long,value:Int,delayMs:Int)=id>0 && value in -1000..1000 && delayMs in 0..MAX_DELAY_MS
 fun result(value:Int)=value*2+1
}
data class ProtocolEvent(val session:String,val requestId:Long,val state:String,val value:Int,val sentNs:Long,val eventNs:Long,val pid:Int,val tid:Int,val receivedNs:Long=android.os.SystemClock.elapsedRealtimeNanos())
