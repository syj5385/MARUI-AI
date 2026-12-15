package com.home.edjooyyjunmarui.routine

import android.content.Context
import com.home.edjooyyjunmarui.data.AppPreferences
import com.home.edjooyyjunmarui.schedule.DeviceSchedule
import com.home.edjooyyjunmarui.schedule.ScheduleManager
import com.home.edjooyyjunmarui.smarthome.data.DeviceCategory
import com.home.edjooyyjunmarui.smarthome.data.LgThinQProvider
import com.home.edjooyyjunmarui.smarthome.data.ProviderType
import com.home.edjooyyjunmarui.smarthome.data.SmartHomeDevice
import com.home.edjooyyjunmarui.smarthome.data.SmartThingsProvider
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlin.coroutines.coroutineContext
import java.time.LocalDateTime
import java.time.ZoneId

data class RoutineActionResult(
    val deviceName: String,
    val ok: Boolean,
    val detail: String,
    val powerApplied: Boolean = ok
)

data class RoutineRunSummary(
    val routineName: String,
    val results: List<RoutineActionResult>,
    val scheduledStartMillis: Long? = null
) {
    val successCount: Int get() = results.count { it.ok }
    val failCount: Int get() = results.count { !it.ok }
}

object RoutineExecutor {

    suspend fun runRoutine(
        context: Context,
        prefs: AppPreferences,
        routine: SmartRoutine,
        smartThingsProvider: SmartThingsProvider = SmartThingsProvider(),
        lgThinQProvider: LgThinQProvider = LgThinQProvider()
    ): RoutineRunSummary {
        val savedRoutine = RoutineStartScheduler.requestStart(context, routine.id)
            ?: return RoutineRunSummary(
                routine.name, listOf(RoutineActionResult(routine.name, false, "직접 실행할 수 없는 루틴입니다."))
            )
        val scheduledAt = savedRoutine.pendingStartMillis
        if (scheduledAt != null) {
            return RoutineRunSummary(savedRoutine.name, emptyList(), scheduledStartMillis = scheduledAt)
        }
        return executeRoutine(context, prefs, savedRoutine, smartThingsProvider, lgThinQProvider)
    }

    internal suspend fun executeRoutine(
        context: Context,
        prefs: AppPreferences,
        routine: SmartRoutine,
        smartThingsProvider: SmartThingsProvider = SmartThingsProvider(),
        lgThinQProvider: LgThinQProvider = LgThinQProvider(),
        source: String = "manual"
    ): RoutineRunSummary {
        val nowHour = LocalDateTime.now().hour
        val results = mutableListOf<RoutineActionResult>()
        var executedCount = 0
        routine.actions.forEach { action ->
            coroutineContext.ensureActive()
            if (!action.matchesTime(nowHour)) {
                return@forEach
            }
            if (executedCount > 0) delay(250L)
            executedCount++
            val res = try {
                executeAction(context, prefs, action, smartThingsProvider, lgThinQProvider)
            } catch (e: Exception) {
                coroutineContext.ensureActive()
                RoutineActionResult(action.deviceName, false, e.message ?: "실행 실패")
            }
            results.add(res)
        }
        RoutineHistory.record(context, routine, source, results)
        return RoutineRunSummary(routineName = routine.name, results = results)
    }

    suspend fun executeAction(
        context: Context,
        prefs: AppPreferences,
        action: RoutineAction,
        smartThingsProvider: SmartThingsProvider = SmartThingsProvider(),
        lgThinQProvider: LgThinQProvider = LgThinQProvider()
    ): RoutineActionResult {
        val isDemo = prefs.isDemoMode() || action.deviceId.startsWith("demo-")
        val result = if (isDemo) {
            RoutineActionResult(action.deviceName, true, action.formatActionKorean())
        } else {
            when (action.provider) {
                ProviderType.LG_THINQ -> {
                    val lgToken = prefs.getLgThinQToken()
                    if (lgToken.isNullOrBlank()) {
                        RoutineActionResult(action.deviceName, false, "LG ThinQ 토큰 미설정")
                    } else {
                        val stub = SmartHomeDevice(
                            id = action.deviceId,
                            provider = ProviderType.LG_THINQ,
                            name = action.deviceName,
                            originalRoomId = null,
                            originalRoomName = null,
                            roomName = "",
                            category = DeviceCategory.OTHER,
                            supportsSwitch = true,
                            isOn = !action.turnOn,
                            componentId = action.componentId
                        )
                        runCatching {
                            lgThinQProvider.setPower(lgToken, stub, action.turnOn)
                        }.fold(
                            onSuccess = { RoutineActionResult(action.deviceName, true, action.formatActionKorean()) },
                            onFailure = { err -> RoutineActionResult(action.deviceName, false, err.message ?: "제어 실패") }
                        )
                    }
                }

                ProviderType.SMARTTHINGS -> {
                    val stToken = prefs.getSmartThingsToken()
                    if (stToken.isNullOrBlank()) {
                        RoutineActionResult(action.deviceName, false, "SmartThings 토큰 미설정")
                    } else {
                        executeSmartThingsAction(prefs, stToken, action, smartThingsProvider)
                    }
                }
            }
        }

        // If turned ON with a durationMinutes timer, register a one-shot auto-OFF schedule
        val mins = action.durationMinutes
        if (result.powerApplied && action.turnOn && mins != null && mins > 0) {
            val offTime = LocalDateTime.now().plusMinutes(mins.toLong())
            val offEpoch = offTime.atZone(ZoneId.systemDefault()).toInstant().toEpochMilli()
            val autoOffSchedule = DeviceSchedule(
                id = "routine_timer_${action.deviceId}" + if (action.componentId == "main") "" else "_${action.componentId}",
                deviceId = action.deviceId,
                componentId = action.componentId,
                provider = action.provider,
                deviceName = action.deviceName,
                turnOn = false,
                hour = offTime.hour,
                minute = offTime.minute,
                repeatDays = emptySet(),
                oneShotEpochMillis = offEpoch,
                enabled = true,
                restoreLastState = false
            )
            ScheduleManager.upsertSchedule(context, autoOffSchedule)
        }

        return result
    }

    private suspend fun executeSmartThingsAction(
        prefs: AppPreferences,
        token: String,
        action: RoutineAction,
        stProvider: SmartThingsProvider
    ): RoutineActionResult {
        if (!action.turnOn) {
            // Save current ON state before turning off
            val curState = runCatching {
                stProvider.fetchDeviceControlState(token, action.deviceId, action.componentId, action.deviceName)
            }.getOrNull()
            if (curState != null && curState.isOn) {
                prefs.saveLastDeviceOnState(action.deviceId, curState.toSavedOnState())
            }
            if (curState?.modeCapabilityId == "robotCleanerMovement") {
                return runCatching {
                    stProvider.sendDeviceCommand(
                        token, action.deviceId, action.componentId,
                        "robotCleanerMovement", "setRobotCleanerMovement", listOf("homing")
                    )
                }.fold(
                    onSuccess = { RoutineActionResult(action.deviceName, true, "충전 복귀") },
                    onFailure = { err -> RoutineActionResult(action.deviceName, false, err.message ?: "충전 복귀 실패") }
                )
            }
            return runCatching {
                stProvider.sendDeviceCommand(token, action.deviceId, action.componentId, "switch", "off")
            }.fold(
                onSuccess = { RoutineActionResult(action.deviceName, true, "끄기 완료") },
                onFailure = { err -> RoutineActionResult(action.deviceName, false, err.message ?: "끄기 실패") }
            )
        }

        // Turn ON first (or start cleaning for Samsung robot vacuum without switch)
        val powerRes = runCatching {
            stProvider.sendDeviceCommand(token, action.deviceId, action.componentId, "switch", "on")
        }
        if (powerRes.isFailure) {
            val robotStartRes = runCatching {
                val robotCmd = when (action.modeValue?.lowercase()?.trim()) {
                    "homing", "복귀", "충전" -> "homing"
                    "idle", "pause", "일시정지", "정지" -> "idle"
                    else -> "cleaning"
                }
                stProvider.sendDeviceCommand(
                    token, action.deviceId, action.componentId,
                    "robotCleanerMovement", "setRobotCleanerMovement", listOf(robotCmd)
                )
            }
            if (robotStartRes.isFailure) {
                return RoutineActionResult(action.deviceName, false, powerRes.exceptionOrNull()?.message ?: "켜기 실패")
            }
        }

        if (action.hasExplicitOptions) {
            val ctrlState = runCatching {
                stProvider.fetchDeviceControlState(token, action.deviceId, action.componentId, action.deviceName)
            }.getOrNull()

            delay(350L)

            val appliedParts = mutableListOf<String>()
            var updatedState = ctrlState

            if (!action.modeValue.isNullOrBlank() &&
                ctrlState?.modeCapabilityId != null &&
                ctrlState.modeCommandName != null
            ) {
                val mappedMode = normalizeModeValue(action.modeValue, ctrlState.supportedModes)
                runCatching {
                    stProvider.sendDeviceCommand(
                        token = token,
                        deviceId = action.deviceId,
                        componentId = action.componentId,
                        capability = ctrlState.modeCapabilityId,
                        command = ctrlState.modeCommandName,
                        arguments = listOf(mappedMode)
                    )
                }.onSuccess {
                    appliedParts.add(mappedMode)
                    updatedState = updatedState?.copy(currentMode = mappedMode)
                }
            }

            if (action.setpointC != null && ctrlState != null) {
                val (cap, cmd) = when {
                    ctrlState.supportsCoolingSetpoint -> "thermostatCoolingSetpoint" to "setCoolingSetpoint"
                    ctrlState.supportsHeatingSetpoint -> "thermostatHeatingSetpoint" to "setHeatingSetpoint"
                    else -> null to null
                }
                if (cap != null && cmd != null) {
                    val clamped = if (ctrlState.supportsCoolingSetpoint) {
                        action.setpointC.coerceIn(ctrlState.coolingMin, ctrlState.coolingMax)
                    } else {
                        action.setpointC.coerceIn(ctrlState.heatingMin, ctrlState.heatingMax)
                    }
                    runCatching {
                        stProvider.sendDeviceCommand(
                            token = token,
                            deviceId = action.deviceId,
                            componentId = action.componentId,
                            capability = cap,
                            command = cmd,
                            arguments = listOf(clamped)
                        )
                    }.onSuccess {
                        appliedParts.add("${clamped}°C")
                        updatedState = if (ctrlState.supportsCoolingSetpoint) {
                            updatedState?.copy(coolingSetpoint = clamped)
                        } else {
                            updatedState?.copy(heatingSetpoint = clamped)
                        }
                    }
                }
            }

            if (!action.fanValue.isNullOrBlank() &&
                ctrlState?.fanCapabilityId != null &&
                ctrlState.fanCommandName != null
            ) {
                val mappedFan: Any = if (ctrlState.fanCapabilityId == "robotCleanerTurboMode") {
                    when (action.fanValue.lowercase().trim()) {
                        "조용히", "저소음", "약", "silence", "low" -> "silence"
                        "터보", "강력", "강", "turbo", "high", "on" -> "on"
                        else -> "off"
                    }
                } else {
                    resolveFanArgument(action.fanValue, ctrlState.fanArgIsInt)
                }
                runCatching {
                    stProvider.sendDeviceCommand(
                        token = token,
                        deviceId = action.deviceId,
                        componentId = action.componentId,
                        capability = ctrlState.fanCapabilityId,
                        command = ctrlState.fanCommandName,
                        arguments = listOf(mappedFan)
                    )
                }.onSuccess {
                    appliedParts.add("바람 $mappedFan")
                    updatedState = updatedState?.copy(fanMode = mappedFan.toString())
                }
            }

            if (action.levelPercent != null && action.levelPercent in 1..100) {
                runCatching {
                    stProvider.sendDeviceCommand(
                        token = token,
                        deviceId = action.deviceId,
                        componentId = action.componentId,
                        capability = "switchLevel",
                        command = "setLevel",
                        arguments = listOf(action.levelPercent)
                    )
                }.onSuccess {
                    appliedParts.add("밝기 ${action.levelPercent}%")
                    updatedState = updatedState?.copy(levelPercent = action.levelPercent)
                }
            }

            updatedState?.let {
                prefs.saveLastDeviceOnState(action.deviceId, it.toSavedOnState())
            }
            val requested = listOfNotNull(action.modeValue, action.setpointC, action.fanValue, action.levelPercent).size
            if (appliedParts.size < requested) {
                return RoutineActionResult(action.deviceName, false, "전원 켜짐 · 세부 명령 일부 실패 (" + appliedParts.size + "/" + requested + ")", powerApplied = true)
            }
            return RoutineActionResult(action.deviceName, true, appliedParts.joinToString())
        } else if (action.restoreLastState) {
            val saved = prefs.getLastDeviceOnState(action.deviceId)
            if (saved != null) {
                stProvider.restoreSavedOnState(token, action.deviceId, action.componentId, saved)
            }
        }

        return RoutineActionResult(action.deviceName, true, action.formatActionKorean())
    }

    private fun normalizeModeValue(raw: String, supported: List<String>): String {
        val lower = raw.lowercase().trim()
        val mapped = when (lower) {
            "청소", "청소시작", "청소 시작", "cleaning" -> "cleaning"
            "복귀", "충전", "충전복귀", "충전 복귀", "homing" -> "homing"
            "일시정지", "정지", "멈춤", "idle", "pause" -> "idle"
            "자동", "auto" -> "auto"
            "냉방", "시원하게", "cool" -> "cool"
            "제습", "dry" -> "dry"
            "송풍", "바람", "wind", "fanonly" -> "wind"
            "난방", "따뜻하게", "heat" -> "heat"
            "취침", "sleep" -> "sleep"
            "외출", "eco", "away" -> "away"
            else -> raw
        }
        return supported.firstOrNull { it.equals(mapped, ignoreCase = true) } ?: mapped
    }

    private fun resolveFanArgument(raw: String, argIsInt: Boolean): Any {
        if (!argIsInt) {
            return when (raw.lowercase().trim()) {
                "1", "약", "약풍", "low" -> "low"
                "2", "중", "중풍", "medium", "med" -> "medium"
                "3", "강", "강풍", "high" -> "high"
                "4", "최강", "터보", "turbo", "max" -> "turbo"
                "자동", "auto" -> "auto"
                "취침", "sleep" -> "sleep"
                else -> raw
            }
        }
        return when (raw.lowercase().trim()) {
            "low", "약", "약풍", "1" -> 1
            "medium", "med", "mid", "중", "중풍", "2" -> 2
            "high", "strong", "강", "강풍", "3" -> 3
            "turbo", "max", "최강", "터보", "4" -> 4
            else -> raw.toIntOrNull() ?: 1
        }
    }
}
