package com.home.edjooyyjunmarui.routine

import android.app.AlertDialog
import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

internal object RoutineHistory {
    private fun prefs(context: Context) = context.getSharedPreferences("routine_history", Context.MODE_PRIVATE)

    fun read(context: Context): List<JSONObject> {
        val array = JSONArray(prefs(context).getString("entries", "[]") ?: "[]")
        return (0 until array.length()).map { array.getJSONObject(it) }
    }

    @Synchronized
    fun record(context: Context, routine: SmartRoutine, source: String, results: List<RoutineActionResult>) {
        val entry = JSONObject().put("execution_id", UUID.randomUUID().toString())
            .put("routine_id", routine.id).put("name",routine.name).put("source",source)
            .put("time",System.currentTimeMillis()).put("failed",results.count { !it.ok })
            .put("skipped",routine.actions.size - results.size)
            .put("results", JSONArray(results.map {
                JSONObject().put("device_name",it.deviceName).put("ok",it.ok).put("detail",it.detail)
            }))
        prefs(context).edit().putString("entries", JSONArray(listOf(entry) + read(context).take(99)).toString()).apply()
    }

    fun show(context: Context) {
        val entries = read(context)
        val labels = entries.map {
            formatRoutineStartTime(it.getLong("time")) + " · " + it.getString("name") +
                " · 실패 " + it.getInt("failed") + " · 제외 " + it.getInt("skipped")
        }
        val dialog = AlertDialog.Builder(context).setTitle("최근 실행 기록").setNegativeButton("닫기", null)
        if (entries.isEmpty()) dialog.setMessage("실행 기록이 없습니다.")
        else dialog.setItems(labels.toTypedArray()) { _, index ->
            val results = entries[index].getJSONArray("results")
            val message = (0 until results.length()).joinToString("\n") {
                val result = results.getJSONObject(it)
                result.getString("device_name") + (if (result.getBoolean("ok")) " · 전송 성공 · " else " · 실패 · ") + result.getString("detail")
            }
            AlertDialog.Builder(context).setTitle(labels[index]).setMessage(message.ifEmpty { "시간 조건으로 모두 제외" })
                .setPositiveButton("확인",null).show()
        }
        dialog.show()
    }
}
