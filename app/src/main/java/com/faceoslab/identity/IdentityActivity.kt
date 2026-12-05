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
 private val classroom by lazy { intent.getBooleanExtra(ClassroomDemo.EXTRA,false) }
 private val repository by lazy { if(classroom) IdentityRepository.classroom(this) else IdentityRepository.get(this) }
 override fun onCreate(savedInstanceState:Bundle?){super.onCreate(savedInstanceState)
  content=LinearLayout(this).apply{orientation=LinearLayout.VERTICAL;setPadding(32,32,32,32)}
  setContentView(ScrollView(this).apply{addView(content)})
  androidx.core.view.ViewCompat.setOnApplyWindowInsetsListener(content){v,i->val b=i.getInsets(androidx.core.view.WindowInsetsCompat.Type.systemBars());v.setPadding(b.left+32,b.top+24,b.right+32,b.bottom+24);i}
 }
 override fun onResume(){super.onResume();refresh()}
 private fun refresh(){val current=++epoch;content.removeAllViews();content.addView(TextView(this).apply{text=if(classroom)"单身份课堂演示" else "身份管理";textSize=26f});message=TextView(this).apply{text=if(classroom)"使用独立的本机课堂模板。请经同意后入镜；结果仅供本次课程演示。" else "加密模板只保存在本机；目前阈值未标定，不用于身份认证。"};content.addView(message)
  val cameraGranted=checkSelfPermission(android.Manifest.permission.CAMERA)==android.content.pm.PackageManager.PERMISSION_GRANTED
  if(!cameraGranted)content.addView(TextView(this).apply{setText(com.faceoslab.R.string.identity_camera_permission_hint)})
  if(classroom){
   if(!ClassroomDemo.supported(this)){message.text="此课堂配置仅用于目标 K90";return}
   content.addView(Button(this).apply{text="打开前摄 · 活体与身份匹配";isEnabled=cameraGranted;setOnClickListener{startActivity(Intent(this@IdentityActivity,com.faceoslab.camera.LiveScreen::class.java).putExtra("m4",true).putExtra(ClassroomDemo.EXTRA,true))}})
  }
  val nickname=EditText(this).apply{hint="注册昵称（最多40字）"};content.addView(nickname)
  val register=Button(this).apply{text="本人注册采样";isEnabled=cameraGranted && !classroom;setOnClickListener{
   val name=nickname.text.toString().trim();if(name.isEmpty()||name.length>40){message.text="请输入1至40字昵称";return@setOnClickListener}
   val consent=if(classroom)"仅采集本人。活体判断后采样，确认保存后再核验活体。3个特征模板加密保存在本机课堂库，可在此删除；不保存照片或实验分数。" else "仅本人实时画面；采集3个特征模板，加密保存在本机，不保存照片、不上传、不备份，可在此删除。当前PAD/身份阈值未标定，采样成功不代表活体或身份认证通过。"
   AlertDialog.Builder(this@IdentityActivity).setTitle("确认本地注册用途").setMessage(consent).setNegativeButton("取消",null).setPositiveButton("同意并采样"){_,_->startActivity(Intent(this@IdentityActivity,com.faceoslab.camera.LiveScreen::class.java).putExtra("m4",true).putExtra(ClassroomDemo.EXTRA,classroom).putExtra("enroll",name))}.show()
  }}
  content.addView(register)
  content.addView(Button(this).apply{text="返回";setOnClickListener{finish()}})
  worker.execute{try{val list=repository.summaries();main.post{if(alive && epoch==current){
   if(classroom){register.isEnabled=cameraGranted && list.isEmpty();nickname.isEnabled=cameraGranted && list.isEmpty();if(list.isNotEmpty())message.text="已有课堂身份；更换前请先删除原身份。"}
   if(list.isEmpty())content.addView(TextView(this).apply{text="暂无已保存模板"})
   list.forEach{entry->content.addView(Button(this).apply{text="删除：${entry.nickname}";setOnClickListener{AlertDialog.Builder(this@IdentityActivity).setTitle("删除模板？").setMessage("删除 ${entry.nickname} 的本地模板；旧版本结果将失效。").setNegativeButton("取消",null).setPositiveButton("删除"){_,_->worker.execute{try{repository.delete(entry.id);main.post{if(alive)refresh()}}catch(e:Exception){main.post{if(alive)message.text="删除失败，请重试"}}}}.show()}})}
  }}}catch(e:Exception){main.post{if(alive && epoch==current)message.text="模板库不可读取，请检查后重试"}}}
 }
 override fun onStop(){epoch++;super.onStop()}
 override fun onDestroy(){alive=false;worker.shutdown();super.onDestroy()}
}
