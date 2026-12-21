package com.home.edjooyyjunmarui.schedule

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import com.home.edjooyyjunmarui.data.AppPreferences
import com.home.edjooyyjunmarui.routine.RoutineStartScheduler
import com.home.edjooyyjunmarui.smarthome.data.DeviceCategory
import com.home.edjooyyjunmarui.smarthome.data.LgThinQProvider
import com.home.edjooyyjunmarui.smarthome.data.ProviderType
import com.home.edjooyyjunmarui.smarthome.data.SmartHomeDevice
import com.home.edjooyyjunmarui.smarthome.data.SmartThingsProvider
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

class ScheduleAlarmReceiver : BroadcastReceiver() {

    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action == RoutineStartScheduler.ACTION_START_ROUTINE) {
            RoutineStartScheduler.dispatch(context.applicationContext, intent)
            return
        }
        if (intent.action != ScheduleManager.ACTION_RUN_SCHEDULE) return
        val scheduleId = intent.getStringExtra(ScheduleManager.EXTRA_SCHEDULE_ID) ?: return
        val appCtx = context.applicationContext
        if (intent.hasExtra(ScheduleManager.EXTRA_OCCURRENCE)) {
            val work = Intent(ScheduleManager.ACTION_RUN_SCHEDULE).putExtras(intent)
            if (!RoutineStartScheduler.enqueue(appCtx, work)) {
                ScheduleManager.retryOccurrence(appCtx, scheduleId, intent)
            }
            return
        }
        val timer = scheduleId.startsWith(AutoOffTimers.PREFIX)
        if (timer) {
            val work = Intent(AutoOffTimers.ACTION).putExtra(ScheduleManager.EXTRA_SCHEDULE_ID, scheduleId)
            if (runCatching { RoutineStartScheduler.enqueue(appCtx, work) }.getOrDefault(false)) return
        }
        val pendingResult = goAsync()

        CoroutineScope(Dispatchers.IO).launch {
            try {
                if (timer) AutoOffTimers.execute(appCtx, scheduleId)
                else executeSchedule(appCtx, scheduleId)
            } catch (error: Exception) {
                android.util.Log.e("ScheduleAlarmReceiver", "Schedule execution failed", error)
            } finally {
                pendingResult.finish()
            }
        }
    }

    private suspend fun executeSchedule(context: Context, scheduleId: String) {
        val prefs = AppPreferences(context)
        val all = prefs.getDeviceSchedules()
        val schedule = all.firstOrNull { it.id == scheduleId } ?: return
        if (!schedule.enabled || schedule.routineId != null) return

        val isDemo = prefs.isDemoMode() || schedule.deviceId.startsWith("demo-")
        if (!isDemo) {
            when (schedule.provider) {
                ProviderType.LG_THINQ -> {
                    val lgToken = prefs.getLgThinQToken()
                    if (!lgToken.isNullOrBlank()) {
                        val lgProvider = LgThinQProvider()
                        val stub = SmartHomeDevice(
                            id = schedule.deviceId,
                            provider = ProviderType.LG_THINQ,
                            name = schedule.deviceName,
                            originalRoomId = null,
                            originalRoomName = null,
                            roomName = "",
                            category = DeviceCategory.OTHER,
                            supportsSwitch = true,
                            isOn = !schedule.turnOn,
                            componentId = schedule.componentId
                        )
                        runCatching { lgProvider.setPower(lgToken, stub, schedule.turnOn) }
                    }
                }
                ProviderType.SMARTTHINGS -> {
                    val stToken = prefs.getSmartThingsToken()
                    if (!stToken.isNullOrBlank()) {
                        executeSmartThingsSchedule(prefs, stToken, schedule)
                    }
                }
            }
        }

        // Re-arm next occurrence if repeating, or disable if one-shot
        if (schedule.isRepeating) {
            ScheduleManager.scheduleAlarm(context, schedule, System.currentTimeMillis() + 2000L)
        } else {
            ScheduleManager.setScheduleEnabled(context, schedule.id, false)
        }
    }

    private suspend fun executeSmartThingsSchedule(
        prefs: AppPreferences,
        token: String,
        schedule: DeviceSchedule
    ) {
        val stProvider = SmartThingsProvider()

        // Before turning OFF, capture current ON state for future restoration
        if (!schedule.turnOn) {
            runCatching {
                stProvider.fetchDeviceControlState(
                    token = token,
                    deviceId = schedule.deviceId,
                    componentId = schedule.componentId,
                    fallbackName = schedule.deviceName
                )
            }.onSuccess { curState ->
                if (curState.isOn) {
                    prefs.saveLastDeviceOnState(schedule.deviceId, curState.toSavedOnState())
                }
            }
            runCatching {
                stProvider.sendDeviceCommand(
                    token = token,
                    deviceId = schedule.deviceId,
                    componentId = schedule.componentId,
                    capability = "switch",
                    command = "off"
                )
            }
            return
        }

        // Turning ON
        runCatching {
            stProvider.sendDeviceCommand(
                token = token,
                deviceId = schedule.deviceId,
                componentId = schedule.componentId,
                capability = "switch",
                command = "on"
            )
        }.onFailure { return }

        if (schedule.hasExplicitOptions) {
            val ctrlState = runCatching {
                stProvider.fetchDeviceControlState(
                    token = token,
                    deviceId = schedule.deviceId,
                    componentId = schedule.componentId,
                    fallbackName = schedule.deviceName
                )
            }.getOrNull()

            delay(350L)

            if (!schedule.modeValue.isNullOrBlank() &&
                ctrlState?.modeCapabilityId != null &&
                ctrlState.modeCommandName != null
            ) {
                runCatching {
                    stProvider.sendDeviceCommand(
                        token = token,
                        deviceId = schedule.deviceId,
                        componentId = schedule.componentId,
                        capability = ctrlState.modeCapabilityId,
                        command = ctrlState.modeCommandName,
                        arguments = listOf(schedule.modeValue)
                    )
                }
            }

            if (schedule.setpointC != null && ctrlState != null) {
                val (cap, cmd) = when {
                    ctrlState.supportsCoolingSetpoint -> "thermostatCoolingSetpoint" to "setCoolingSetpoint"
                    ctrlState.supportsHeatingSetpoint -> "thermostatHeatingSetpoint" to "setHeatingSetpoint"
                    else -> null to null
                }
                if (cap != null && cmd != null) {
                    runCatching {
                        stProvider.sendDeviceCommand(
                            token = token,
                            deviceId = schedule.deviceId,
                            componentId = schedule.componentId,
                            capability = cap,
                            command = cmd,
                            arguments = listOf(schedule.setpointC)
                        )
                    }
                }
            }

            if (!schedule.fanValue.isNullOrBlank() &&
                ctrlState?.fanCapabilityId != null &&
                ctrlState.fanCommandName != null
            ) {
                val mappedFan = resolveFanArgument(schedule.fanValue, ctrlState.fanArgIsInt)
                runCatching {
                    stProvider.sendDeviceCommand(
                        token = token,
                        deviceId = schedule.deviceId,
                        componentId = schedule.componentId,
                        capability = ctrlState.fanCapabilityId,
                        command = ctrlState.fanCommandName,
                        arguments = listOf(mappedFan)
                    )
                }
            }

            if (schedule.levelPercent != null && schedule.levelPercent in 1..100) {
                runCatching {
                    stProvider.sendDeviceCommand(
                        token = token,
                        deviceId = schedule.deviceId,
                        componentId = schedule.componentId,
                        capability = "switchLevel",
                        command = "setLevel",
                        arguments = listOf(schedule.levelPercent)
                    )
                }
            }
        } else if (schedule.restoreLastState) {
            val saved = prefs.getLastDeviceOnState(schedule.deviceId)
            if (saved != null) {
                stProvider.restoreSavedOnState(
                    token = token,
                    deviceId = schedule.deviceId,
                    componentId = schedule.componentId,
                    saved = saved
                )
            }
        }
    }

    private fun resolveFanArgument(raw: String, argIsInt: Boolean): Any {
        if (!argIsInt) {
            return when (raw.lowercase().trim()) {
                "1", "약" -> "low"
                "2", "중" -> "medium"
                "3", "강" -> "high"
                "4", "최강", "터보" -> "turbo"
                "자동" -> "auto"
                else -> raw
            }
        }
        return when (raw.lowercase().trim()) {
            "low", "약", "1" -> 1
            "medium", "med", "mid", "중", "2" -> 2
            "high", "strong", "강", "3" -> 3
            "turbo", "max", "최강", "터보", "4" -> 4
            else -> raw.toIntOrNull() ?: 1
        }
    }
}
