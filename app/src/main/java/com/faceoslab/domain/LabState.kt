package com.faceoslab.domain

/** Selection vocabulary only: M1 does not start inference or an AI service. */
enum class ProcessMode(val label: String) {
    SINGLE_PROCESS("单进程"),
    DUAL_PROCESS("双进程"),
}

enum class ModelState(val label: String) {
    NOT_INTEGRATED("未接入"),
    LOADING("加载中"),
    READY("就绪"),
    FAILED("加载失败"),
}

enum class RunState(val label: String) {
    NOT_STARTED("未启动"),
    RUNNING("运行中"),
    STOPPED("已停止"),
    FAILED("失败"),
}

enum class LabError(val label: String) {
    CAMERA_PERMISSION_DENIED("未获得相机权限"),
    CAMERA_UNAVAILABLE("无法读取相机能力"),
    DEVICE_INFO_UNAVAILABLE("无法读取设备信息"),
    EXPORT_FAILED("设备摘要导出失败"),
    MODEL_NOT_INTEGRATED("模型尚未接入"),
}

enum class CameraPermissionState(val label: String) {
    NOT_REQUESTED("尚未申请"),
    GRANTED("已授权"),
    DENIED("已拒绝，可再次申请"),
    NOT_GRANTED("未授权，可再次申请或检查设置"),
    ;

    val canRequest: Boolean get() = this != GRANTED
    val showSettings: Boolean get() = this == DENIED || this == NOT_GRANTED

    companion object {
        /** Missing rationale cannot distinguish revoked permission from a suppressed system prompt. */
        fun resolve(
            granted: Boolean,
            requestedBefore: Boolean,
            shouldShowRationale: Boolean,
        ): CameraPermissionState = when {
            granted -> GRANTED
            !requestedBefore -> NOT_REQUESTED
            shouldShowRationale -> DENIED
            else -> NOT_GRANTED
        }
    }
}
