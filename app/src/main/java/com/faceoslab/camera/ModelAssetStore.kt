package com.faceoslab.camera

import java.io.File
import java.io.InputStream
import java.io.RandomAccessFile
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import com.faceoslab.core.inference.CpuModel

/** Immutable, digest-addressed files; never truncate a path another session may be loading. */
object ModelAssetStore {
    @Synchronized
    fun obtain(directory: File, sha: String, source: () -> InputStream): File {
        require(sha.matches(Regex("[0-9a-f]{64}")))
        check(directory.isDirectory || directory.mkdirs())
        val target = File(directory, "scrfd-$sha.onnx")
        RandomAccessFile(File(directory, "publish.lock"), "rw").use { lockFile ->
            lockFile.channel.lock().use {
                if (target.isFile && CpuModel.sha256(target) == sha) return target
                val temporary = File.createTempFile("scrfd-", ".partial", directory)
                try {
                    source().use { input -> temporary.outputStream().use { output -> input.copyTo(output); output.fd.sync() } }
                    require(CpuModel.sha256(temporary) == sha) { "Asset SHA-256 mismatch" }
                    Files.move(temporary.toPath(), target.toPath(), StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING)
                    return target
                } finally { temporary.delete() }
            }
        }
    }
}
