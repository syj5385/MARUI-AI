package com.home.edjooyyjunmarui

import android.app.Application
import com.home.edjooyyjunmarui.routine.RoutineStore
import com.home.edjooyyjunmarui.schedule.ScheduleManager

class MaruiApplication : Application() {
    override fun onCreate() {
        super.onCreate()
        if (RoutineStore.migrate(this)) ScheduleManager.rescheduleAll(this)
    }
}
