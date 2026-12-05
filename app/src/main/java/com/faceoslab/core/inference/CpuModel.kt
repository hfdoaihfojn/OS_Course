package com.faceoslab.core.inference

import ai.onnxruntime.OnnxJavaType
import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import ai.onnxruntime.TensorInfo
import java.io.Closeable
import java.io.File
import java.nio.FloatBuffer
import java.security.MessageDigest

/** CPU FP32 adapter shared by fixed-input tests and future application pipelines. */
class CpuModel(
    file: File,
    expectedSha256: String,
    private val inputName: String,
    private val shape: LongArray,
    private val outputNames: List<String>,
    intraOpThreads: Int = 1,
    graphOptimization: OrtSession.SessionOptions.OptLevel? = null,
) : Closeable {
    data class Output(val shape: LongArray, val values: FloatArray)
    private val environment = OrtEnvironment.getEnvironment()
    private val session: OrtSession
    private var closed = false
    init {
        require(intraOpThreads in 1..2)
        require(sha256(file) == expectedSha256) { "Model SHA-256 mismatch" }
        session = OrtSession.SessionOptions().use { options ->
            options.setIntraOpNumThreads(intraOpThreads)
            options.setInterOpNumThreads(1)
            if (graphOptimization != null) options.setOptimizationLevel(graphOptimization)
            environment.createSession(file.absolutePath, options)
        }
        try {
            require(session.inputNames == setOf(inputName)) { "Input names mismatch" }
            val info = session.inputInfo.getValue(inputName).info as TensorInfo
            require(info.type == OnnxJavaType.FLOAT && info.shape.contentEquals(shape)) { "Input contract mismatch" }
            require(session.outputNames == outputNames.toSet()) { "Output names mismatch" }
        } catch (failure: Exception) { session.close(); throw failure }
    }
    @Synchronized
    fun run(input: FloatArray, runTiming:((Long,Long)->Unit)?=null): Map<String, Output> {
        check(!closed) { "Model already closed" }
        require(input.size.toLong() == shape.fold(1L) { a, b -> a * b }) { "Input element count mismatch" }
        require(input.all { it.isFinite() }) { "Input must be finite" }
        return OnnxTensor.createTensor(environment, FloatBuffer.wrap(input), shape).use { tensor ->
            val feeds=mapOf(inputName to tensor)
            val begin=if(runTiming!=null) android.os.SystemClock.elapsedRealtimeNanos() else 0L
            session.run(feeds).use { results ->
                runTiming?.invoke(begin,android.os.SystemClock.elapsedRealtimeNanos())
                outputNames.associateWith { name ->
                    val output = results.get(name).orElseThrow() as OnnxTensor
                    require(output.info.type == OnnxJavaType.FLOAT)
                    val buffer = output.floatBuffer
                    val copy = FloatArray(buffer.remaining())
                    buffer.get(copy)
                    check(copy.all { it.isFinite() }) { "Non-finite model output" }
                    Output(output.info.shape.copyOf(), copy)
                }
            }
        }
    }
    @Synchronized
    override fun close() {
        if (!closed) { closed = true; session.close() }
        // The process-wide OrtEnvironment is shared; individual models must not close it.
    }
    companion object {
        fun sha256(file: File): String {
            val digest = MessageDigest.getInstance("SHA-256")
            file.inputStream().use { stream ->
                val buffer = ByteArray(65536)
                while (true) { val count = stream.read(buffer); if (count < 0) break; digest.update(buffer, 0, count) }
            }
            return digest.digest().joinToString("") { "%02x".format(it.toInt() and 255) }
        }
    }
}
