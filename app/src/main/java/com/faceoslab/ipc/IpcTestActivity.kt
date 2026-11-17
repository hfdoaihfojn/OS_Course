package com.faceoslab.ipc
import android.os.Bundle
import android.widget.*
import androidx.activity.ComponentActivity
class IpcTestActivity:ComponentActivity(){
 private lateinit var gateway:RemoteGateway
 private lateinit var log:TextView
 private val lines=ArrayDeque<String>()
 override fun onCreate(savedInstanceState:Bundle?){super.onCreate(savedInstanceState)
  val layout=LinearLayout(this).apply{orientation=LinearLayout.VERTICAL;setPadding(32,64,32,32)}
  layout.addView(TextView(this).apply{text="M5a 确定性通信测试（不运行人脸模型）"})
  log=TextView(this)
  gateway=RemoteGateway(this){e->if(lines.size>=80)lines.removeFirst();lines.addLast("${e.state} id=${e.requestId} value=${e.value} PID/TID=${e.pid}/${e.tid}");log.text=lines.joinToString("\n")}
  fun button(title:String,action:()->Unit){layout.addView(Button(this).apply{text=title;setOnClickListener{action()}})}
  button("连接独立测试进程"){gateway.close();gateway.bind()}
  button("发送7，预期结果15"){gateway.submit(7,100)}
  button("注入测试失败"){gateway.submit(7,100,true)}
  button("解绑"){gateway.close()}
  button("返回"){finish()}
  layout.addView(ScrollView(this).apply{addView(log)},LinearLayout.LayoutParams(-1,0,1f));setContentView(layout)
 }
 override fun onStop(){gateway.close();super.onStop()}
}
