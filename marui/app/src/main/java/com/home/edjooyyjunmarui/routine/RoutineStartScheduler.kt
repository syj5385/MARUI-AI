package com.home.edjooyyjunmarui.routine

import android.app.AlarmManager
import android.app.PendingIntent
import android.app.job.JobInfo
import android.app.job.JobScheduler
import android.app.job.JobWorkItem
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.net.Uri
import com.home.edjooyyjunmarui.data.AppPreferences
import com.home.edjooyyjunmarui.schedule.ScheduleAlarmReceiver
import com.home.edjooyyjunmarui.schedule.ScheduleManager

internal object RoutineStartScheduler {
    const val ACTION_START_ROUTINE = "com.home.edjooyyjunmarui.ACTION_START_ROUTINE"
    private const val EXTRA_START_MILLIS = "routineStartMillis"
    private const val START_JOB_ID = 1

    @Synchronized
    fun requestStart(context: Context, routineId: String): SmartRoutine? {
        val prefs = AppPreferences(context)
        val routines = prefs.getRoutines()
        val routine = routines.firstOrNull { it.id == routineId && it.manual } ?: return null
        if (routine.startDelayMinutes == 0 || routine.pendingStartMillis != null) return routine

        val startAt = System.currentTimeMillis() + routine.startDelayMinutes * 60_000L
        val scheduled = routine.copy(pendingStartMillis = startAt)
        arm(context, scheduled.id, startAt)
        prefs.saveRoutines(routines.map { if (it.id == routineId) scheduled else it })
        return scheduled
    }

    @Synchronized
    fun cancelStart(context: Context, routineId: String, startAt: Long) {
        val prefs = AppPreferences(context)
        val routines = prefs.getRoutines()
        val routine = routines.firstOrNull { it.id == routineId && it.manual && it.pendingStartMillis == startAt } ?: return
        prefs.saveRoutines(routines.map { if (it.id == routineId) routine.copy(pendingStartMillis = null) else it })
        cancelAlarm(context, routineId)
    }

    @Synchronized
    fun restore(context: Context) {
        AppPreferences(context).getRoutines().forEach { routine ->
            routine.pendingStartMillis?.let { arm(context, routine.id, it) }
        }
    }

    @Synchronized
    fun dispatch(context: Context, intent: Intent) {
        val routineId = intent.data?.lastPathSegment ?: return
        val startAt = intent.getLongExtra(EXTRA_START_MILLIS, 0L)
        val routine = AppPreferences(context).getRoutines().firstOrNull { it.id == routineId }
        if (routine?.pendingStartMillis != startAt) return
        if (startAt > System.currentTimeMillis()) {
            arm(context, routineId, startAt)
            return
        }

        if (!enqueue(context, Intent().setData(intent.data).putExtra(EXTRA_START_MILLIS, startAt))) {
            arm(context, routineId, startAt, System.currentTimeMillis() + 60_000L)
        }
    }

    fun enqueue(context: Context, intent: Intent): Boolean {
        // Keep the alarm receiver short even when a routine has many network actions.
        val job = JobInfo.Builder(START_JOB_ID, ComponentName(context, RoutineStartJobService::class.java))
            .setOverrideDeadline(0L)
            .build()
        val work = JobWorkItem(intent)
        val scheduler = context.getSystemService(JobScheduler::class.java)
        return scheduler?.enqueue(job, work) == JobScheduler.RESULT_SUCCESS
    }

    @Synchronized
    fun takeDueRoutine(context: Context, intent: Intent): SmartRoutine? {
        val routineId = intent.data?.lastPathSegment ?: return null
        val startAt = intent.getLongExtra(EXTRA_START_MILLIS, 0L)
        val prefs = AppPreferences(context)
        val routines = prefs.getRoutines()
        val routine = routines.firstOrNull { it.id == routineId && it.manual && it.pendingStartMillis == startAt } ?: return null
        if (startAt > System.currentTimeMillis()) {
            arm(context, routineId, startAt)
            return null
        }

        val started = routine.copy(pendingStartMillis = null)
        prefs.saveRoutines(routines.map { if (it.id == routineId) started else it })
        cancelAlarm(context, routineId)
        return started
    }

    private fun arm(context: Context, routineId: String, startAt: Long, alarmAt: Long = startAt) {
        val intent = alarmIntent(context, routineId).putExtra(EXTRA_START_MILLIS, startAt)
        val pending = PendingIntent.getBroadcast(
            context, 0, intent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        ScheduleManager.setWakeupAlarm(context, alarmAt, pending)
    }

    fun cancelAlarm(context: Context, routineId: String) {
        val pending = PendingIntent.getBroadcast(
            context, 0, alarmIntent(context, routineId), PendingIntent.FLAG_NO_CREATE or PendingIntent.FLAG_IMMUTABLE
        ) ?: return
        context.getSystemService(AlarmManager::class.java)?.cancel(pending)
        pending.cancel()
    }

    private fun alarmIntent(context: Context, routineId: String): Intent =
        Intent(context, ScheduleAlarmReceiver::class.java)
            .setAction(ACTION_START_ROUTINE)
            .setData(Uri.Builder().scheme("marui").authority("routine").appendPath(routineId).build())
}
