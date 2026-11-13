package com.faceoslab.identity
import android.content.Context
import com.faceoslab.camera.ModelAssetStore
import com.faceoslab.core.inference.CpuModel
import com.faceoslab.core.inference.ModelPreprocessing
import org.json.JSONObject
import java.io.File

private class LockedBusinessModel(context:Context,id:String):java.io.Closeable {
 private val spec=JSONObject(context.assets.open("m4/$id.json").bufferedReader().use{it.readText()})
 private val names=spec.getJSONArray("output_names").let{a->List(a.length()){a.getString(it)}}
 private val file=ModelAssetStore.obtain(File(context.cacheDir,"m4-models"),spec.getString("onnx_sha256")){context.assets.open("m4/$id.onnx")}
 private val model=CpuModel(file,spec.getString("onnx_sha256"),spec.getString("input_name"),spec.getJSONArray("input_shape").let{a->LongArray(a.length()){a.getLong(it)}},names)
 fun run(input:FloatArray):FloatArray {check(names.size==1);return model.run(input).getValue(names.single()).values}
 override fun close()=model.close()
}
class Embedder(context:Context):java.io.Closeable {
 private val model=LockedBusinessModel(context,"edgeface_xxs")
 fun rawAligned(image:ModelPreprocessing.Rgb):FloatArray=model.run(ModelPreprocessing.prepare("edgeface_xxs",image)).also{require(it.size==512)}
 fun extract(image:ModelPreprocessing.Rgb,points:FloatArray):FloatArray=IdentityMatching.normalize(rawAligned(FaceAlignment.warp(image,FaceAlignment.fit(points))))
 override fun close()=model.close()
}
class PadClassifier(context:Context):java.io.Closeable {
 private val model=LockedBusinessModel(context,"minifas_v2")
 fun logits(source:ModelPreprocessing.Rgb,boxXywh:IntArray):FloatArray=model.run(ModelPreprocessing.prepare("minifas_v2",source,boxXywh)).also{require(it.size==3)}
 fun score(source:ModelPreprocessing.Rgb,boxXywh:IntArray)=PadStability.liveProbability(logits(source,boxXywh))
 override fun close()=model.close()
}
