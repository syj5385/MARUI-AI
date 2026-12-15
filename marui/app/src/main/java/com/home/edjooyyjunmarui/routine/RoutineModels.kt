package com.home.edjooyyjunmarui.routine

import com.home.edjooyyjunmarui.schedule.DeviceSchedule
import com.home.edjooyyjunmarui.smarthome.data.ProviderType
import org.json.JSONArray
import org.json.JSONObject
import java.time.Instant
import java.time.LocalTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

data class RoutineAction(
    val deviceId: String,
    val componentId: String = "main",
    val provider: ProviderType = ProviderType.SMARTTHINGS,
    val deviceName: String,
    val turnOn: Boolean,
    val restoreLastState: Boolean = true,
    val modeValue: String? = null,
    val fanValue: String? = null,
    val setpointC: Int? = null,
    val levelPercent: Int? = null,
    /** Optional auto-off timer in minutes when turning ON (e.g. 30 = turn off after 30 min). */
    val durationMinutes: Int? = null,
    /** Optional active hour window (0..23). Supports overnight wrap-around (e.g. 18..6 = 6PM~6AM). */
    val conditionStartHour: Int? = null,
    val conditionEndHour: Int? = null,
    val actionId: String = java.util.UUID.randomUUID().toString()
) {
    val hasExplicitOptions: Boolean
        get() = !modeValue.isNullOrBlank() ||
            !fanValue.isNullOrBlank() ||
            setpointC != null ||
            levelPercent != null

    val hasTimeCondition: Boolean
        get() = conditionStartHour != null && conditionEndHour != null && conditionStartHour != conditionEndHour

    fun matchesTime(nowHour: Int = LocalTime.now().hour): Boolean {
        val start = conditionStartHour ?: return true
        val end = conditionEndHour ?: return true
        if (start == end) return true
        return if (start < end) {
            nowHour in start until end
        } else {
            nowHour >= start || nowHour < end
        }
    }

    fun formatConditionKorean(): String? {
        if (!hasTimeCondition) return null
        return String.format(Locale.KOREA, "%02d~%02d시", conditionStartHour, conditionEndHour)
    }

    fun formatActionKorean(): String {
        val condSuffix = formatConditionKorean()?.let { " [$it]" } ?: ""
        if (!turnOn) return "끄기$condSuffix"
        val details = mutableListOf<String>()
        modeValue?.takeIf { it.isNotBlank() }?.let { details.add(DeviceSchedule.localizeScheduleMode(it)) }
        setpointC?.let { details.add("${it}°C") }
        fanValue?.takeIf { it.isNotBlank() }?.let { details.add("바람 ${DeviceSchedule.localizeScheduleFan(it)}") }
        levelPercent?.let { details.add("밝기 ${it}%") }
        durationMinutes?.takeIf { it > 0 }?.let { mins ->
            val durText = if (mins >= 60 && mins % 60 == 0) "${mins / 60}시간" else "${mins}분"
            details.add("${durText} 동안")
        }
        val base = when {
            details.isNotEmpty() -> "켜기 · ${details.joinToString(" · ")}"
            restoreLastState -> "켜기 (이전 상태)"
            else -> "켜기"
        }
        return "$base$condSuffix"
    }

    fun toJson(): JSONObject = JSONObject().apply {
        put("actionId", actionId)
        put("deviceId", deviceId)
        put("componentId", componentId)
        put("provider", provider.name)
        put("deviceName", deviceName)
        put("turnOn", turnOn)
        put("restoreLastState", restoreLastState)
        modeValue?.let { put("modeValue", it) }
        fanValue?.let { put("fanValue", it) }
        setpointC?.let { put("setpointC", it) }
        levelPercent?.let { put("levelPercent", it) }
        durationMinutes?.takeIf { it > 0 }?.let { put("durationMinutes", it) }
        if (hasTimeCondition) {
            put("conditionStartHour", conditionStartHour)
            put("conditionEndHour", conditionEndHour)
        }
    }

    companion object {
        fun fromJson(obj: JSONObject): RoutineAction? {
            val deviceId = obj.optString("deviceId").takeIf { it.isNotBlank() } ?: return null
            val deviceName = obj.optString("deviceName").takeIf { it.isNotBlank() } ?: return null
            val provider = runCatching {
                ProviderType.valueOf(obj.optString("provider", ProviderType.SMARTTHINGS.name))
            }.getOrDefault(ProviderType.SMARTTHINGS)
            return RoutineAction(
                actionId = obj.optString("actionId").ifBlank { java.util.UUID.randomUUID().toString() },
                deviceId = deviceId,
                componentId = obj.optString("componentId", "main").ifBlank { "main" },
                provider = provider,
                deviceName = deviceName,
                turnOn = obj.optBoolean("turnOn", true),
                restoreLastState = obj.optBoolean("restoreLastState", true),
                modeValue = obj.optString("modeValue").takeIf { it.isNotBlank() },
                fanValue = obj.optString("fanValue").takeIf { it.isNotBlank() },
                setpointC = if (obj.has("setpointC") && !obj.isNull("setpointC")) obj.optInt("setpointC") else null,
                levelPercent = if (obj.has("levelPercent") && !obj.isNull("levelPercent")) obj.optInt("levelPercent") else null,
                durationMinutes = if (obj.has("durationMinutes") && !obj.isNull("durationMinutes")) {
                    obj.optInt("durationMinutes", -1).takeIf { it > 0 }
                } else null,
                conditionStartHour = if (obj.has("conditionStartHour") && !obj.isNull("conditionStartHour")) {
                    obj.optInt("conditionStartHour", -1).takeIf { it in 0..23 }
                } else null,
                conditionEndHour = if (obj.has("conditionEndHour") && !obj.isNull("conditionEndHour")) {
                    obj.optInt("conditionEndHour", -1).takeIf { it in 0..23 }
                } else null
            )
        }
    }
}

data class SmartRoutine(
    val id: String,
    val name: String,
    val actions: List<RoutineAction>,
    val startDelayMinutes: Int = 0,
    val pendingStartMillis: Long? = null,
    val manual: Boolean = true
) {
    fun summaryKorean(): String {
        if (actions.isEmpty()) return "동작 없음"
        val first = "${actions.first().deviceName} ${actions.first().formatActionKorean()}"
        return if (actions.size == 1) first else "$first 외 ${actions.size - 1}개"
    }

    fun startDelayLabel(): String = if (startDelayMinutes == 0) "즉시 시작" else "${startDelayMinutes}분 뒤 시작"

    fun toJson(): JSONObject = JSONObject().apply {
        put("id", id)
        put("manual", manual)
        put("startDelayMinutes", startDelayMinutes)
        pendingStartMillis?.let { put("pendingStartMillis", it) }
        put("name", name)
        val arr = JSONArray()
        actions.forEach { arr.put(it.toJson()) }
        put("actions", arr)
    }

    companion object {
        const val MAX_START_DELAY_MINUTES = 1440

        fun fromJson(obj: JSONObject): SmartRoutine? {
            val id = obj.optString("id").takeIf { it.isNotBlank() } ?: return null
            val name = obj.optString("name").takeIf { it.isNotBlank() } ?: return null
            val arr = obj.optJSONArray("actions") ?: JSONArray()
            val list = mutableListOf<RoutineAction>()
            for (i in 0 until arr.length()) {
                arr.optJSONObject(i)?.let { RoutineAction.fromJson(it) }?.let { list.add(it) }
            }
            return SmartRoutine(
                id = id,
                name = name,
                manual = obj.optBoolean("manual", true),
                actions = list,
                startDelayMinutes = obj.optInt("startDelayMinutes").coerceIn(0, MAX_START_DELAY_MINUTES),
                pendingStartMillis = obj.optLong("pendingStartMillis").takeIf { it > 0 }
            )
        }
    }
}

internal fun formatRoutineStartTime(startMillis: Long): String =
    DateTimeFormatter.ofPattern("M월 d일 HH:mm", Locale.KOREA)
        .withZone(ZoneId.systemDefault())
        .format(Instant.ofEpochMilli(startMillis))
