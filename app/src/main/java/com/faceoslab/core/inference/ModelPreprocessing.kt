package com.faceoslab.core.inference

import kotlin.math.floor
import kotlin.math.min

/** RGB byte input, no camera dependency. Caller supplies aligned RGB for EdgeFace. */
object ModelPreprocessing {
    data class Rgb(val width: Int, val height: Int, val bytes: ByteArray) {
        init { require(width > 0 && height > 0 && bytes.size.toLong() == width.toLong() * height * 3) }
    }
    fun prepare(model: String, image: Rgb, bbox: IntArray? = null, profile: ((String) -> Unit)? = null): FloatArray {
        return when (model) {
            "scrfd_500m_kps" -> {
                val scale = min(640.0 / image.width, 640.0 / image.height)
                val width = (image.width * scale).toInt(); val height = (image.height * scale).toInt()
                profile?.invoke("RESIZE_START")
                val resized = resize(image, width, height)
                profile?.invoke("RESIZE_END")
                profile?.invoke("PAD_START")
                val padded = ByteArray(640 * 640 * 3)
                for (y in 0 until height) resized.bytes.copyInto(padded, y * 640 * 3, y * width * 3, (y + 1) * width * 3)
                profile?.invoke("PAD_END")
                profile?.invoke("CHW_START")
                val result = chw(Rgb(640, 640, padded), false) { (it - 127.5f) / 128f }
                profile?.invoke("CHW_END")
                result
            }
            "edgeface_xxs" -> {
                require(image.width == 112 && image.height == 112) { "Aligned 112x112 RGB required" }
                chw(image, false) { (it / 255f - .5f) / .5f }
            }
            "minifas_v2", "minifas_v1se_reference" -> {
                val box = requireNotNull(bbox); require(box.size == 4 && box[2] > 0 && box[3] > 0)
                val bounds = cropBox(image.width, image.height, box, if (model == "minifas_v2") 2.7 else 4.0)
                val width = bounds[2] - bounds[0] + 1; val height = bounds[3] - bounds[1] + 1
                require(bounds[0] >= 0 && bounds[1] >= 0 && bounds[2] < image.width && bounds[3] < image.height)
                val bytes = ByteArray(width * height * 3)
                for (y in 0 until height) {
                    val start = ((bounds[1] + y) * image.width + bounds[0]) * 3
                    image.bytes.copyInto(bytes, y * width * 3, start, start + width * 3)
                }
                chw(resize(Rgb(width, height, bytes), 80, 80), true) { it }
            }
            else -> error("Unknown model: $model")
        }
    }
    private fun chw(image: Rgb, bgr: Boolean, normalize: (Float) -> Float): FloatArray {
        val pixels = image.width * image.height
        return FloatArray(pixels * 3) { i ->
            val channel = if (bgr) 2 - i / pixels else i / pixels
            normalize((image.bytes[(i % pixels) * 3 + channel].toInt() and 255).toFloat())
        }
    }
    fun cropBox(width: Int, height: Int, box: IntArray, requestedScale: Double): IntArray {
        val x = box[0]; val y = box[1]; val w = box[2]; val h = box[3]
        require(w > 0 && h > 0)
        val scale = min(min((height - 1).toDouble() / h, (width - 1).toDouble() / w), requestedScale)
        val cx = x + w / 2.0; val cy = y + h / 2.0
        var l = cx - w * scale / 2; var r = cx + w * scale / 2
        var t = cy - h * scale / 2; var b = cy + h * scale / 2
        if (l < 0) { r -= l; l = 0.0 }; if (t < 0) { b -= t; t = 0.0 }
        if (r > width - 1) { l -= r - width + 1; r = width - 1.0 }
        if (b > height - 1) { t -= b - height + 1; b = height - 1.0 }
        return intArrayOf(l.toInt(), t.toInt(), r.toInt(), b.toInt())
    }
    private fun resize(image: Rgb, width: Int, height: Int): Rgb {
        val out = ByteArray(width * height * 3)
        fun value(x: Int, y: Int, c: Int) = (image.bytes[(y * image.width + x) * 3 + c].toInt() and 255).toDouble()
        for (y in 0 until height) for (x in 0 until width) {
            val sx = ((x + .5) * image.width / width - .5).coerceIn(0.0, image.width - 1.0)
            val sy = ((y + .5) * image.height / height - .5).coerceIn(0.0, image.height - 1.0)
            val x0 = floor(sx).toInt(); val y0 = floor(sy).toInt()
            val x1 = min(x0 + 1, image.width - 1); val y1 = min(y0 + 1, image.height - 1)
            val wx = sx - x0; val wy = sy - y0
            for (c in 0..2) {
                val v = (value(x0, y0, c) * (1 - wx) + value(x1, y0, c) * wx) * (1 - wy) +
                    (value(x0, y1, c) * (1 - wx) + value(x1, y1, c) * wx) * wy
                out[(y * width + x) * 3 + c] = floor(v + .5).toInt().coerceIn(0, 255).toByte()
            }
        }
        return Rgb(width, height, out)
    }
}
