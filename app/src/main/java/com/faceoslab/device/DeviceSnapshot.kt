package com.faceoslab.device

import org.json.JSONArray
import org.json.JSONObject

/** A missing measurement is null, never a fabricated zero. */
enum class Availability(val label: String) {
    AVAILABLE("已获得"),
    UNAVAILABLE("无法读取"),
    UNSUPPORTED("不支持"),
    NOT_COLLECTED("未采集"),
}

data class DeviceField(
    val key: String,
    val label: String,
    val value: String?,
    val source: String,
    val status: Availability,
    val note: String? = null,
) {
    init {
        require(key.isNotBlank() && label.isNotBlank() && source.isNotBlank())
        require(if (status == Availability.AVAILABLE) !value.isNullOrBlank() else value == null) {
            "AVAILABLE fields need a value; missing fields must use null"
        }
    }
}

data class DeviceSnapshot(
    val collectedElapsedRealtimeNanos: Long,
    val fields: List<DeviceField>,
) {
    init {
        require(collectedElapsedRealtimeNanos >= 0L)
        require(fields.map { it.key }.distinct().size == fields.size)
    }

    fun toJson(): String = JSONObject().apply {
        put("schemaVersion", 1)
        put("stage", "M1")
        put("clock", "SystemClock.elapsedRealtimeNanos")
        put("clockUnit", "nanoseconds")
        put("timestampMeaning", "collection_started_since_boot_including_sleep")
        put("collectedElapsedRealtimeNanos", collectedElapsedRealtimeNanos)
        put("scope", "device_capabilities_only_no_camera_binding_no_model_execution")
        put("fields", JSONArray().apply {
            fields.forEach { field ->
                put(JSONObject().apply {
                    put("key", field.key)
                    put("label", field.label)
                    put("value", field.value ?: JSONObject.NULL)
                    put("source", field.source)
                    put("status", field.status.name)
                    put("note", field.note ?: JSONObject.NULL)
                })
            }
        })
    }.toString(2)
}
