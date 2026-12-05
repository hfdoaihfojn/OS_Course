package com.faceoslab.camera

/** Place the confidence label in preview pixels after CameraX maps the face to the view. */
internal data class DetectionLabel(val x: Float, val y: Float) {
    companion object {
        fun place(left: Float, top: Float, right: Float, bottom: Float,
                  viewWidth: Int, viewHeight: Int, labelWidth: Float, labelHeight: Float): DetectionLabel? {
            if (right <= 0 || bottom <= 0 || left >= viewWidth || top >= viewHeight ||
                right <= left || bottom <= top || labelWidth > viewWidth || labelHeight > viewHeight) return null
            val x = left.coerceIn(0f, viewWidth - labelWidth)
            val y = if (top >= labelHeight) top - labelHeight else top.coerceAtLeast(0f)
            return DetectionLabel(x, y.coerceAtMost(viewHeight - labelHeight))
        }
    }
}
