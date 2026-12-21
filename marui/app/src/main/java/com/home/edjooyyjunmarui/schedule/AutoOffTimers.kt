package com.home.edjooyyjunmarui.schedule

import android.content.Context
import com.home.edjooyyjunmarui.data.AppPreferences
import com.home.edjooyyjunmarui.routine.RoutineAction
import com.home.edjooyyjunmarui.smarthome.data.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import org.json.JSONObject
import java.time.Instant
import java.time.ZoneId
import java.util.UUID

/** A new alarm identity on every edit makes queued broadcasts and old chat IDs harmless. */
internal object AutoOffTimers {
    const val PREFIX = "routine_timer_"
    const val ACTION = "com.home.edjooyyjunmarui.AUTO_OFF"

    private fun DeviceSchedule.isTimer() = id.startsWith(PREFIX) && routineId == null &&
        occurrenceId == null && !turnOn && !isRepeating && oneShotEpochMillis != null

    private fun local(ms: Long) = Instant.ofEpochMilli(ms).atZone(ZoneId.systemDefault()).toOffsetDateTime().toString()

    private fun DeviceSchedule.describe(status: String) = JSONObject()
        .put("timer_id", id).put("device_name", deviceName).put("device_id", deviceId)
        .put("provider", provider.name).put("component_id", componentId)
        .put("off_at", local(requireNotNull(oneShotEpochMillis))).put("status", status)

    private fun DeviceSchedule.pending() =
        describe(if (requireNotNull(oneShotEpochMillis) > System.currentTimeMillis()) "scheduled" else "overdue")

    fun list(context: Context, history: Boolean, id: String?): List<JSONObject> = synchronized(ScheduleManager) {
        val prefs = AppPreferences(context)
        val pending = prefs.getDeviceSchedules().filter { it.enabled && it.isTimer() }
            .sortedBy { it.oneShotEpochMillis }.map { it.pending() }
        val items = if (history || id != null) {
            (pending + prefs.timerHistory()).distinctBy { it.getString("timer_id") }
        } else pending
        if (id == null) items else items.filter { it.getString("timer_id") == id }
    }

    fun register(context: Context, action: RoutineAction, minutes: Int): JSONObject = synchronized(ScheduleManager) {
        require(action.turnOn && minutes > 0)
        val timer = DeviceSchedule(
            id = PREFIX + UUID.randomUUID(), deviceId = action.deviceId, componentId = action.componentId,
            provider = action.provider, deviceName = action.deviceName, turnOn = false,
            hour = 0, minute = 0, restoreLastState = false
        )
        replace(context, timer, System.currentTimeMillis() + minutes * 60_000L)
    }

    fun edit(context: Context, id: String, newTime: ((Long) -> Long)?): JSONObject = synchronized(ScheduleManager) {
        val prefs = AppPreferences(context)
        val all = prefs.getDeviceSchedules()
        val old = all.singleOrNull { it.isTimer() && it.enabled && it.id == id }
            ?: throw IllegalArgumentException("현재 대기 중인 타이머를 다시 조회해 주세요.")
        if (newTime != null) {
            replace(context, old.copy(id = PREFIX + UUID.randomUUID()), newTime(old.oneShotEpochMillis!!))
        } else {
            val record = old.describe("cancelled")
            prefs.saveTimerState(all - old, listOf(record))
            // Any late delivery must still pass the persisted ID check.
            runCatching { ScheduleManager.cancelAlarm(context, id) }
            record
        }
    }

    private fun replace(context: Context, next: DeviceSchedule, at: Long): JSONObject {
        val prefs = AppPreferences(context)
        val all = prefs.getDeviceSchedules()
        val previous = all.filter { it.isTimer() && it.provider == next.provider &&
            it.deviceId == next.deviceId && it.componentId == next.componentId }
        val time = Instant.ofEpochMilli(at).atZone(ZoneId.systemDefault())
        val timer = next.copy(hour = time.hour, minute = time.minute, oneShotEpochMillis = at)
        val active = previous.filter { it.enabled }
        val changes = active.map { it.describe("replaced").put("replacement_id", timer.id) }
        require(at > System.currentTimeMillis()) { "미래 시각을 지정해 주세요." }
        // Arm first. The old alarm stays valid if Android refuses the replacement.
        val exact = try {
            ScheduleManager.armTimer(context, timer)
        } catch (error: Exception) {
            throw IllegalStateException("Android 알람을 설정하지 못했습니다. 기존 타이머를 조회해 주세요.", error)
        }
        try {
            prefs.saveTimerState(all - previous.toSet() + timer, changes)
            check(prefs.getDeviceSchedules().any { it == timer })
        } catch (error: Exception) {
            runCatching { ScheduleManager.cancelAlarm(context, timer.id) }
            throw IllegalStateException("타이머 저장을 확인하지 못했습니다. 예약을 조회해 주세요.", error)
        }
        previous.forEach { runCatching { ScheduleManager.cancelAlarm(context, it.id) } }
        return timer.pending().put("exact_alarm", exact).apply {
            if (active.isNotEmpty()) put("replaced_ids", org.json.JSONArray(active.map { it.id }))
        }
    }

    private fun claim(context: Context, id: String): DeviceSchedule? = synchronized(ScheduleManager) {
        val prefs = AppPreferences(context)
        val all = prefs.getDeviceSchedules()
        val timer = all.singleOrNull { it.id == id && it.enabled && it.isTimer() } ?: return null
        if (timer.oneShotEpochMillis!! > System.currentTimeMillis()) {
            ScheduleManager.scheduleAlarm(context, timer)
            return null
        }
        // Persist before I/O. A killed job must never replay an uncertain OFF.
        prefs.saveTimerState(all - timer, listOf(timer.describe("unconfirmed")))
        timer
    }

    suspend fun execute(context: Context, id: String, providerFor: (ProviderType) -> SmartHomeProvider = {
        when (it) {
            ProviderType.SMARTTHINGS -> SmartThingsProvider()
            ProviderType.LG_THINQ -> LgThinQProvider()
        }
    }) {
        currentCoroutineContext().ensureActive()
        val timer = claim(context, id) ?: return
        val prefs = AppPreferences(context)
        val record = timer.describe("unconfirmed").put("observed_power", "unknown").put("attempted", false)
        try {
            val token = when (timer.provider) {
                ProviderType.LG_THINQ -> prefs.getLgThinQToken()
                ProviderType.SMARTTHINGS -> prefs.getSmartThingsToken()
            }
            if (prefs.isDemoMode() || timer.deviceId.startsWith("demo-")) {
                record.put("status", "skipped").put("reason", "demo")
                return
            }
            if (token.isNullOrBlank()) {
                record.put("status", "skipped").put("reason", "missing_connection")
                return
            }
            val provider = providerFor(timer.provider)
            check(provider.providerType == timer.provider)
            val device = SmartHomeDevice(timer.deviceId, timer.provider, timer.deviceName, null, null,
                "", DeviceCategory.OTHER, true, true, componentId = timer.componentId)
            if (provider is SmartThingsProvider) {
                runCatching {
                    val state = provider.fetchDeviceControlState(token, device.id, device.componentId, device.name)
                    if (state.isOn) prefs.saveLastDeviceOnState(device.id, state.toSavedOnState())
                }
            }
            currentCoroutineContext().ensureActive()
            record.put("attempted", true)
            val accepted = try {
                provider.setPower(token, device, false)
                true
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (_: Exception) {
                false
            }
            record.put("off_accepted", accepted)
            val power = provider.observeAfterOff(token, device)
            record.put("observed_power", power)
            record.put("status", when (power) {
                "off" -> "off_confirmed"
                "on" -> "still_on"
                else -> "unconfirmed"
            })
        } finally {
            synchronized(ScheduleManager) {
                prefs.saveTimerState(prefs.getDeviceSchedules(), listOf(record.put("checked_at", local(System.currentTimeMillis()))))
            }
        }
    }
}
