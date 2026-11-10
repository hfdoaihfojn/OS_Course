package com.faceoslab

import android.content.ContentResolver
import android.net.Uri
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** Keeps a user-selected export and its feedback alive across screen rotation. */
class DeviceExportViewModel : ViewModel() {
    private val _busy = MutableStateFlow(false)
    val busy = _busy.asStateFlow()
    private val _message = MutableStateFlow<String?>(null)
    val message = _message.asStateFlow()

    fun clearFeedback() {
        if (!_busy.value) _message.value = null
    }

    fun export(resolver: ContentResolver, uri: Uri, json: String) {
        if (_busy.value) return
        _busy.value = true
        _message.value = "正在保存设备摘要"
        viewModelScope.launch {
            try {
                withContext(Dispatchers.IO) {
                    requireNotNull(resolver.openOutputStream(uri, "wt")) { "目标不可写" }
                        .bufferedWriter(Charsets.UTF_8).use { it.write(json) }
                }
                _message.value = "设备摘要已保存到所选位置"
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (error: Exception) {
                _message.value = "导出失败：${error.javaClass.simpleName}，请重新选择可写位置"
            } finally { _busy.value = false }
        }
    }
}
