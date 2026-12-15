package com.home.edjooyyjunmarui.data

import android.content.Context
import android.net.Uri
import com.home.edjooyyjunmarui.routine.RoutineStartScheduler
import com.home.edjooyyjunmarui.schedule.ScheduleManager
import org.json.JSONObject
import java.io.ByteArrayOutputStream

internal object MaruiBackup {
    private const val FILE_FORMAT = "com.home.edjooyyjunmarui.backup"
    private const val FILE_VERSION = 1
    private const val MAX_BYTES = 4 * 1024 * 1024

    fun write(context: Context, uri: Uri) {
        val backup = JSONObject()
            .put("format", FILE_FORMAT)
            .put("version", FILE_VERSION)
            .put("settings", AppPreferences(context).exportBackupSettings())
        val bytes = backup.toString(2).toByteArray(Charsets.UTF_8)
        require(bytes.size <= MAX_BYTES)
        val stream = checkNotNull(context.contentResolver.openOutputStream(uri, "wt"))
        stream.use { it.write(bytes) }
    }

    fun read(context: Context, uri: Uri): JSONObject {
        val stream = checkNotNull(context.contentResolver.openInputStream(uri))
        val bytes = ByteArrayOutputStream()
        stream.use {
            val buffer = ByteArray(8192)
            while (true) {
                val size = it.read(buffer)
                if (size == -1) break
                require(bytes.size() + size <= MAX_BYTES)
                bytes.write(buffer, 0, size)
            }
        }
        val backup = JSONObject(bytes.toString(Charsets.UTF_8.name()))
        require(backup.optString("format") == FILE_FORMAT && backup.opt("version") == FILE_VERSION)
        return backup.getJSONObject("settings")
    }

    fun restore(context: Context, settings: JSONObject) {
        val prefs = AppPreferences(context)
        synchronized(ScheduleManager) {
            synchronized(RoutineStartScheduler) {
                val previousSchedules = prefs.getDeviceSchedules()
                val previousStarts = prefs.getRoutines().filter { it.pendingStartMillis != null }
                prefs.restoreBackupSettings(settings, System.currentTimeMillis())
                previousSchedules.forEach { ScheduleManager.cancelAlarm(context, it.id) }
                previousStarts.forEach { RoutineStartScheduler.cancelAlarm(context, it.id) }
                ScheduleManager.rescheduleAll(context)
            }
        }
    }
}
