package com.home.edjooyyjunmarui.routine

import com.home.edjooyyjunmarui.schedule.AutoOffTimers
import com.home.edjooyyjunmarui.schedule.ScheduleManager
import android.app.job.JobParameters
import android.app.job.JobService
import android.util.Log
import com.home.edjooyyjunmarui.data.AppPreferences
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class RoutineStartJobService : JobService() {
    private var execution: Job? = null

    override fun onStartJob(params: JobParameters): Boolean {
        execution = CoroutineScope(Dispatchers.Main).launch {
            val context = applicationContext
            val prefs = AppPreferences(context)
            while (true) {
                val work = params.dequeueWork() ?: break
                try {
                    withContext(Dispatchers.IO) {
                        if (work.intent.action == AutoOffTimers.ACTION) {
                            val id = work.intent.getStringExtra(ScheduleManager.EXTRA_SCHEDULE_ID) ?: return@withContext
                            AutoOffTimers.execute(context, id)
                            return@withContext
                        }
                        val routine = if (work.intent.action == ScheduleManager.ACTION_RUN_SCHEDULE) {
                            ScheduleManager.takeScheduledRoutine(context, work.intent)
                        } else {
                            RoutineStartScheduler.takeDueRoutine(context, work.intent)
                        } ?: return@withContext
                        RoutineExecutor.executeRoutine(context, prefs, routine, source =
                            if (work.intent.action == ScheduleManager.ACTION_RUN_SCHEDULE) "automatic" else "manual_delay")
                    }
                } catch (cancelled: CancellationException) {
                    throw cancelled
                } catch (error: Exception) {
                    Log.e("RoutineStartJobService", "Delayed routine failed", error)
                }
                ensureActive()
                params.completeWork(work)
            }
        }
        return true
    }

    override fun onStopJob(params: JobParameters): Boolean {
        execution?.cancel()
        return true
    }

    override fun onDestroy() {
        execution?.cancel()
        super.onDestroy()
    }
}
