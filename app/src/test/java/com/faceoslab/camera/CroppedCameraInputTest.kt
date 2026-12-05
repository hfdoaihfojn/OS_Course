package com.faceoslab.camera

import java.nio.ByteBuffer
import org.junit.Assert.*
import org.junit.Test

class CroppedCameraInputTest {
    private val width = 6
    private val height = 5
    private val y = ByteArray(width * height) { (70 + it * 2).toByte() }
    private val u = ByteArray(9) { (75 + it * 6).toByte() }
    private val v = ByteArray(9) { (170 - it * 4).toByte() }
    private fun plane(bytes: ByteArray, row: Int) = FrameTransformer.Plane(ByteBuffer.wrap(bytes), row, 1)

    // Camera planes may be offset views into the same allocation, in either chroma order.
    private fun sharedChroma(uFirst: Boolean): List<FrameTransformer.Plane> {
        val row = 8
        val raw = ByteBuffer.allocateDirect(2 * row + 6)
        for (i in u.indices) {
            val offset = (i / 3) * row + (i % 3) * 2
            raw.put(offset, if (uFirst) u[i] else v[i])
            raw.put(offset + 1, if (uFirst) v[i] else u[i])
        }
        fun channel(start: Int) = FrameTransformer.Plane(raw.duplicate().apply {
            position(start)
            limit(2 * row + 5 + start)
        }.asReadOnlyBuffer(), row, 2)
        return listOf(plane(y, width), channel(if (uFirst) 0 else 1), channel(if (uFirst) 1 else 0))
    }

    @Test fun everyCropAndRotationMatchesTheFullUprightPixelsInBothLayouts() {
        val planar = listOf(plane(y, width), plane(u, 3), plane(v, 3))
        val full = FrameTransformer.rgb(width, height, planar, 0).bytes.toList().chunked(3).chunked(width)
        for (planes in listOf(sharedChroma(true), sharedChroma(false))) {
            val positions = planes.map { it.data.position() }
            for (left in 0 until width) for (top in 0 until height) {
                for (w in 1..width-left) for (h in 1..height-top) {
                    var pixels = full.drop(top).take(h).map { it.drop(left).take(w) }
                    for (angle in listOf(0, 90, 180, 270)) {
                        val actual = FrameTransformer.rgb(w, h, planes, angle, left, top)
                        assertEquals(pixels.size, actual.height)
                        assertEquals(pixels.first().size, actual.width)
                        assertArrayEquals(pixels.flatten().flatten().toByteArray(), actual.bytes)
                        pixels = pixels.first().indices.map { x -> pixels.asReversed().map { it[x] } }
                    }
                }
            }
            assertEquals(positions, planes.map { it.data.position() })
        }
    }

    @Test fun truncatedLastChromaSampleIsOnlyRequiredForCropsThatTouchIt() {
        val planes = sharedChroma(false)
        val chroma = planes[1].data
        chroma.limit(chroma.limit() - 1)
        FrameTransformer.rgb(4, height, planes, 270)
        assertThrows(IllegalArgumentException::class.java) {
            FrameTransformer.rgb(1, 1, planes, 90, width - 1, height - 1)
        }
    }
}
