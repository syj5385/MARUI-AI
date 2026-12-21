package com.home.edjooyyjunmarui.schedule

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import com.home.edjooyyjunmarui.data.AppPreferences
import com.home.edjooyyjunmarui.routine.RoutineStartScheduler
import com.home.edjooyyjunmarui.routine.SmartRoutine
import java.util.UUID
import java.time.Instant
import java.time.LocalDate
import java.time.LocalTime
import java.time.ZoneId
import java.time.ZonedDateTime

object ScheduleManager {

    const val ACTION_RUN_SCHEDULE = "com.home.edjooyyjunmarui.ACTION_RUN_SCHEDULE"
    const val EXTRA_SCHEDULE_ID = "extra_schedule_id"

    internal const val EXTRA_OCCURRENCE = "routineOccurrence"

    internal fun DeviceSchedule.freshOccurrence() =
        if (routineId == null) this else copy(occurrenceId = UUID.randomUUID().toString())

    fun listSchedules(context: Context): List<DeviceSchedule> =
        AppPreferences(context.applicationContext).getDeviceSchedules()

    @Synchronized
    fun upsertSchedule(context: Context, schedule: DeviceSchedule): DeviceSchedule {
        val appCtx = context.applicationContext
        val prefs = AppPreferences(appCtx)
        val normalized = (if (!schedule.isRepeating && schedule.oneShotEpochMillis == null) {
            val triggerAt = computeNextTriggerMillis(schedule)
            schedule.copy(oneShotEpochMillis = triggerAt)
        } else {
            schedule
        }).freshOccurrence()

        val current = prefs.getDeviceSchedules().filterNot { it.id == normalized.id }.toMutableList()
        current.add(normalized)
        prefs.saveDeviceSchedules(current)

        if (normalized.enabled) {
            scheduleAlarm(appCtx, normalized)
        } else {
            cancelAlarm(appCtx, normalized.id)
        }
        return normalized
    }

    @Synchronized
    fun deleteSchedule(context: Context, scheduleId: String): Boolean {
        val appCtx = context.applicationContext
        val prefs = AppPreferences(appCtx)
        val current = prefs.getDeviceSchedules()
        val updated = current.filterNot { it.id == scheduleId }
        if (updated.size == current.size) return false
        prefs.saveDeviceSchedules(updated)
        cancelAlarm(appCtx, scheduleId)
        return true
    }

    @Synchronized
    fun setScheduleEnabled(context: Context, scheduleId: String, enabled: Boolean): DeviceSchedule? {
        val appCtx = context.applicationContext
        val prefs = AppPreferences(appCtx)
        val current = prefs.getDeviceSchedules().toMutableList()
        val idx = current.indexOfFirst { it.id == scheduleId }
        if (idx < 0) return null

        var target = current[idx].copy(enabled = enabled)
        if (enabled && !target.isRepeating) {
            val now = System.currentTimeMillis()
            val curEpoch = target.oneShotEpochMillis
            if (curEpoch == null || curEpoch <= now + 1000L) {
                target = target.copy(oneShotEpochMillis = computeNextTriggerMillis(target.copy(oneShotEpochMillis = null), now))
            }
        }
        target = target.freshOccurrence()
        current[idx] = target
        prefs.saveDeviceSchedules(current)

        if (enabled) {
            scheduleAlarm(appCtx, target)
        } else {
            cancelAlarm(appCtx, target.id)
        }
        return target
    }

    @Synchronized
    internal fun retryOccurrence(context: Context, id: String, intent: Intent) {
        val token = intent.getStringExtra(EXTRA_OCCURRENCE) ?: return
        if (listSchedules(context).any { it.id == id && it.enabled && it.occurrenceId == token }) {
            setWakeupAlarm(context, System.currentTimeMillis() + 60_000L, buildPendingIntent(context, id, token))
        }
    }

    // Consume each occurrence once, including when Android redelivers queued work.
    @Synchronized
    internal fun takeScheduledRoutine(context: Context, intent: Intent): SmartRoutine? {
        val id = intent.getStringExtra(EXTRA_SCHEDULE_ID) ?: return null
        val occurrence = intent.getStringExtra(EXTRA_OCCURRENCE) ?: return null
        val schedule = listSchedules(context).firstOrNull {
            it.id == id && it.enabled && it.routineId != null && it.occurrenceId == occurrence
        } ?: return null
        val routine = AppPreferences(context).getRoutines().firstOrNull { it.id == schedule.routineId }
        if (routine == null) deleteSchedule(context, id)
        else if (schedule.isRepeating) upsertSchedule(context, schedule)
        else setScheduleEnabled(context, id, false)
        return routine
    }

    @Synchronized
    fun rescheduleAll(context: Context) {
        val appCtx = context.applicationContext
        val prefs = AppPreferences(appCtx)
        val now = System.currentTimeMillis()
        com.home.edjooyyjunmarui.routine.RoutineStore.migrate(appCtx)
        RoutineStartScheduler.restore(appCtx)
        val list = prefs.getDeviceSchedules()
        list.forEach { item ->
            if (item.enabled) {
                if (!item.isRepeating && item.oneShotEpochMillis != null && item.oneShotEpochMillis <= now) {
                    cancelAlarm(appCtx, item.id)
                } else {
                    scheduleAlarm(appCtx, item, now)
                }
            } else {
                cancelAlarm(appCtx, item.id)
            }
        }
    }

    fun scheduleAlarm(context: Context, schedule: DeviceSchedule, nowMillis: Long = System.currentTimeMillis()) {
        val triggerAt = computeNextTriggerMillis(schedule, nowMillis) ?: return
        setWakeupAlarm(context, triggerAt, buildPendingIntent(context, schedule.id, schedule.occurrenceId))
    }

    internal fun armTimer(context: Context, timer: DeviceSchedule): Boolean =
        setWakeupAlarm(context, requireNotNull(timer.oneShotEpochMillis), buildPendingIntent(context, timer.id))

    internal fun setWakeupAlarm(context: Context, triggerAt: Long, pi: PendingIntent): Boolean {
        val alarmManager = checkNotNull(context.getSystemService(AlarmManager::class.java))
        try {
            if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S || alarmManager.canScheduleExactAlarms()) {
                alarmManager.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, triggerAt, pi)
                return true
            }
        } catch (_: SecurityException) {
            // Exact alarm access may change between the check and the call.
        }
        alarmManager.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, triggerAt, pi)
        return false
    }

    fun cancelAlarm(context: Context, scheduleId: String) {
        val alarmManager = context.getSystemService(Context.ALARM_SERVICE) as? AlarmManager ?: return
        val pi = buildPendingIntent(context, scheduleId)
        alarmManager.cancel(pi)
        pi.cancel()
    }

    fun computeNextTriggerMillis(schedule: DeviceSchedule, nowMillis: Long = System.currentTimeMillis()): Long? {
        val zone = ZoneId.systemDefault()
        val nowZdt = Instant.ofEpochMilli(nowMillis).atZone(zone)
        val targetTime = LocalTime.of(schedule.hour.coerceIn(0, 23), schedule.minute.coerceIn(0, 59))

        if (!schedule.isRepeating) {
            val preset = schedule.oneShotEpochMillis
            if (preset != null) return preset.takeIf { it > nowMillis }
            var candidate = ZonedDateTime.of(nowZdt.toLocalDate(), targetTime, zone)
            if (!candidate.isAfter(nowZdt.plusSeconds(1))) {
                candidate = candidate.plusDays(1)
            }
            return candidate.toInstant().toEpochMilli()
        }

        val today = nowZdt.toLocalDate()
        for (offset in 0L..(8L + 7L * schedule.skippedDates.size)) {
            val date: LocalDate = today.plusDays(offset)
            if (date.dayOfWeek.value in schedule.repeatDays && date.toString() !in schedule.skippedDates) {
                val candidate = ZonedDateTime.of(date, targetTime, zone)
                if (candidate.isAfter(nowZdt.plusSeconds(1))) {
                    return candidate.toInstant().toEpochMilli()
                }
            }
        }
        return null
    }

    private fun buildPendingIntent(context: Context, scheduleId: String, occurrence: String? = null): PendingIntent {
        val intent = Intent(context, ScheduleAlarmReceiver::class.java).apply {
            action = ACTION_RUN_SCHEDULE
            data = Uri.parse("marui://schedule/$scheduleId")
            putExtra(EXTRA_SCHEDULE_ID, scheduleId)
            occurrence?.let { putExtra(EXTRA_OCCURRENCE, it) }
        }
        val requestCode = scheduleId.hashCode()
        return PendingIntent.getBroadcast(
            context,
            requestCode,
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
    }
}
