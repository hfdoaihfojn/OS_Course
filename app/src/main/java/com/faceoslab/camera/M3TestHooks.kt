package com.faceoslab.camera

/** In-process instrumentation injection only; never populated from Intent or user input. */
internal object M3TestHooks {
 @Volatile var suppressCamera=false
 @Volatile var beforeModel:(()->Unit)?=null
 @Volatile var beforeRun:(()->Unit)?=null
 @Volatile var beforeApply:(()->Unit)?=null
 @Volatile var event:((String,Long,String)->Unit)?=null
 fun reset(){suppressCamera=false;beforeModel=null;beforeRun=null;beforeApply=null;event=null}
}
