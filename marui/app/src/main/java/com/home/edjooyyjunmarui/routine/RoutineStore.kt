package com.home.edjooyyjunmarui.routine

import android.content.Context
import com.home.edjooyyjunmarui.data.AppPreferences
import com.home.edjooyyjunmarui.schedule.DeviceSchedule
import com.home.edjooyyjunmarui.schedule.ScheduleManager
import java.util.UUID

internal data class RoutinePlan(val routine: SmartRoutine, val times: List<DeviceSchedule>)

internal object RoutineStore {
    // Always acquire locks in the same order as backup restoration.
    private fun <T> locked(block: () -> T) = synchronized(ScheduleManager) {
        synchronized(RoutineStartScheduler) { block() }
    }

    fun plans(context: Context) = locked {
        val prefs = AppPreferences(context)
        val times = prefs.getDeviceSchedules().groupBy { it.routineId }
        prefs.getRoutines().map { RoutinePlan(it, times[it.id].orEmpty()) }
    }

    fun migrate(context: Context): Boolean = locked {
        val prefs = AppPreferences(context)
        if (!prefs.needsRoutineConversion()) return@locked false
        val settings = prefs.exportBackupSettings()
        val routines = prefs.getRoutines().toMutableList()
        val old = prefs.getDeviceSchedules()
        // Don't overwrite a partially readable legacy collection.
        val times = try {
            val raw = org.json.JSONArray(settings.optString("smart_routines", "[]"))
            require(raw.length() == routines.size && routines.distinctBy { it.id }.size == routines.size)
            routines.forEachIndexed { index, routine ->
                require(raw.getJSONObject(index).getJSONArray("actions").length() == routine.actions.size)
            }
            require(org.json.JSONArray(settings.optString("device_schedules", "[]")).length() == old.size)
            require(old.distinctBy { it.id }.size == old.size)
            old.map { convert(it, routines) }
        } catch (error: Exception) {
            android.util.Log.e("Marui", "Routine conversion skipped. Existing data retained.",error)
            return@locked false
        }
        prefs.writeRoutineData(routines, times, backup = true)
        true
    }

    internal fun convert(old: DeviceSchedule, routines: MutableList<SmartRoutine>): DeviceSchedule {
        if (old.routineId != null) return old.copy(occurrenceId = UUID.randomUUID().toString())
        if (old.id.startsWith("routine_timer_")) return old
        val id = "legacy-" + old.id
        val action = RoutineAction(old.deviceId, old.componentId, old.provider, old.deviceName,
            old.turnOn, old.restoreLastState, old.modeValue, old.fanValue, old.setpointC, old.levelPercent)
        val routine = SmartRoutine(id, old.deviceName + " · " + old.formatTimeKorean() +
            (if (old.turnOn) " 켜기" else " 끄기"), listOf(action), manual = false)
        require(routines.none { it.id == id })
        routines.add(routine)
        return DeviceSchedule.forRoutine(routine, old.hour, old.minute, old.repeatDays, old.id, old.enabled)
            .copy(oneShotEpochMillis = old.oneShotEpochMillis, occurrenceId = UUID.randomUUID().toString())
    }

    fun save(context: Context, previous: RoutinePlan?, next: RoutinePlan?): RoutinePlan? = locked {
        val prefs = AppPreferences(context)
        require(!prefs.needsRoutineConversion()) { "이전 데이터 변환을 확인해 주세요." }
        val id = (next ?: requireNotNull(previous)).routine.id
        require(previous == null || previous.routine.id == id)
        val current = plans(context).firstOrNull { it.routine.id == id }
        require(previous == current) { "설정이 변경됐습니다. 다시 열어 주세요." }
        val others = prefs.getDeviceSchedules().filterNot { it.routineId == id }
        val routines = prefs.getRoutines().filterNot { it.id == id }.toMutableList()
        val before = previous?.times.orEmpty().associateBy { it.id }
        val routine = next?.routine?.let { it.copy(pendingStartMillis = if (it.manual) it.pendingStartMillis else null) }
        if (routine != null) {
            require(routine.name.isNotBlank() && routine.actions.isNotEmpty()) { "이름과 동작이 필요합니다." }
            require(routine.actions.distinctBy { it.actionId }.size == routine.actions.size)
            require(routine.startDelayMinutes in 0..1440)
            val index = prefs.getRoutines().indexOfFirst { it.id == id }
            if (index < 0) routines.add(routine) else routines.add(index, routine)
        }
        val times = next?.times.orEmpty().map { time ->
            require(others.none { it.id == time.id })
            val r = requireNotNull(routine)
            val old = before[time.id]
            val updated = time.copy(routineId = id, deviceId = "routine:" + id, deviceName = r.name)
            if (time == old) updated else {
                require(time.hour in 0..23 && time.minute in 0..59 && time.repeatDays.all { it in 1..7 })
                val epoch = if (time.isRepeating) null else time.oneShotEpochMillis ?: ScheduleManager.computeNextTriggerMillis(time)
                require(time.isRepeating || !time.enabled || (epoch ?: 0) > System.currentTimeMillis()) { "미래 시각을 선택해 주세요." }
                updated.copy(oneShotEpochMillis = epoch, occurrenceId = UUID.randomUUID().toString())
            }
        }
        require(times.distinctBy { it.id }.size == times.size)
        for ((i,t) in times.withIndex()) {
            if (!t.enabled || !t.isRepeating) continue
            require(times.take(i).none { other ->
                other.enabled && other.hour == t.hour && other.minute == t.minute &&
                    other.repeatDays.any { it in t.repeatDays } &&
                    (before[other.id] != other || before[t.id] != t)
            }) { "같은 요일과 시각에 이미 실행됩니다." }
        }
        prefs.writeRoutineData(routines, others + times)
        if (routine?.manual != true) RoutineStartScheduler.cancelAlarm(context, id)
        before.keys.filter { key -> times.none { it.id == key } }.forEach { ScheduleManager.cancelAlarm(context, it) }
        times.filter { before[it.id]?.occurrenceId != it.occurrenceId }.forEach {
            if (it.enabled) ScheduleManager.scheduleAlarm(context, it) else ScheduleManager.cancelAlarm(context, it.id)
        }
        routine?.let { RoutinePlan(it, times) }
    }
}
