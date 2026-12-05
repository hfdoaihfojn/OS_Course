package com.faceoslab.ipc

import java.security.MessageDigest

/** M2 procedural SCRFD image, with the K90 three-model reference from the M5c RGB suite. */
internal object RecoveryFixture {
    const val WIDTH = 320
    const val HEIGHT = 240
    private const val REFERENCE = "1649f18af3125fda60ba3fce50c441b2686a21b01ea672d25f74c372c62b3a56"
    val rgb = ByteArray(WIDTH * HEIGHT * 3).also { bytes ->
        var i = 0
        for (y in 0 until HEIGHT) for (x in 0 until WIDTH) {
            bytes[i++] = (x * 3 + y).toByte()
            bytes[i++] = (y * 5 + 17).toByte()
            bytes[i++] = (x + y * 7 + 93).toByte()
        }
    }

    fun matches(fields: Map<String, String>): Boolean {
        if (fields.size != 12) return false
        val sorted = fields.toSortedMap().entries.joinToString("", transform = { "${it.key}=${it.value}\n" })
        return MessageDigest.getInstance("SHA-256").digest(sorted.toByteArray())
            .joinToString("") { "%02x".format(it) } == REFERENCE
    }
}
