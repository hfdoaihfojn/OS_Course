package com.faceoslab.identity
import android.os.Bundle
import android.content.Intent
import android.widget.*
import android.app.AlertDialog
import androidx.activity.ComponentActivity
import java.util.concurrent.Executors

class IdentityActivity:ComponentActivity(){
 private val worker=Executors.newSingleThreadExecutor()
 private val main=android.os.Handler(android.os.Looper.getMainLooper())
 private lateinit var content:LinearLayout
 private lateinit var message:TextView
 private var alive=true;private var epoch=0
 override fun onCreate(savedInstanceState:Bundle?){super.onCreate(savedInstanceState)
  content=LinearLayout(this).apply{orientation=LinearLayout.VERTICAL;setPadding(32,32,32,32)}
  setContentView(ScrollView(this).apply{addView(content)})
  androidx.core.view.ViewCompat.setOnApplyWindowInsetsListener(content){v,i->val b=i.getInsets(androidx.core.view.WindowInsetsCompat.Type.systemBars());v.setPadding(b.left+32,b.top+24,b.right+32,b.bottom+24);i}
 }
 override fun onResume(){super.onResume();refresh()}
 private fun refresh(){val current=++epoch;content.removeAllViews();content.addView(TextView(this).apply{text="身份管理";textSize=26f});message=TextView(this).apply{text="加密模板只保存在本机；目前阈值未标定，不用于身份认证。"};content.addView(message)
  val nickname=EditText(this).apply{hint="注册昵称（最多40字）"};content.addView(nickname)
  content.addView(Button(this).apply{text="本人注册采样";setOnClickListener{
   val name=nickname.text.toString().trim();if(name.isEmpty()||name.length>40){message.text="请输入1至40字昵称";return@setOnClickListener}
   AlertDialog.Builder(this@IdentityActivity).setTitle("确认本地注册用途").setMessage("仅本人实时画面；采集3个特征模板，加密保存在本机，不保存照片、不上传、不备份，可在此删除。当前PAD/身份阈值未标定，采样成功不代表活体或身份认证通过。").setNegativeButton("取消",null).setPositiveButton("同意并采样"){_,_->startActivity(Intent(this@IdentityActivity,com.faceoslab.camera.LiveScreen::class.java).putExtra("m4",true).putExtra("enroll",name))}.show()
  }})
  content.addView(Button(this).apply{text="返回";setOnClickListener{finish()}})
  worker.execute{try{val list=IdentityRepository.get(this).summaries();main.post{if(alive && epoch==current){
   if(list.isEmpty())content.addView(TextView(this).apply{text="暂无已保存模板"})
   list.forEach{entry->content.addView(Button(this).apply{text="删除：${entry.nickname}";setOnClickListener{AlertDialog.Builder(this@IdentityActivity).setTitle("删除模板？").setMessage("删除 ${entry.nickname} 的本地模板；旧版本结果将失效。").setNegativeButton("取消",null).setPositiveButton("删除"){_,_->worker.execute{try{IdentityRepository.get(this@IdentityActivity).delete(entry.id);main.post{if(alive)refresh()}}catch(e:Exception){main.post{if(alive)message.text="删除失败，请重试"}}}}.show()}})}
  }}}catch(e:Exception){main.post{if(alive && epoch==current)message.text="模板库不可读取，请检查后重试"}}}
 }
 override fun onStop(){epoch++;super.onStop()}
 override fun onDestroy(){alive=false;worker.shutdown();super.onDestroy()}
}
