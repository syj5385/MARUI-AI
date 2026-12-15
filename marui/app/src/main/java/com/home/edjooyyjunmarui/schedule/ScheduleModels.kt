package com.home.edjooyyjunmarui.schedule

import com.home.edjooyyjunmarui.smarthome.data.ProviderType
import org.json.JSONArray
import org.json.JSONObject
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import java.util.UUID
import com.home.edjooyyjunmarui.routine.SmartRoutine

data class DeviceSchedule(
    val id: String,
    val deviceId: String,
    val componentId: String = "main",
    val provider: ProviderType = ProviderType.SMARTTHINGS,
    val deviceName: String,
    val turnOn: Boolean,
    val hour: Int,
    val minute: Int,
    /** ISO day-of-week integers: 1=Mon .. 7=Sun. Empty means one-shot schedule. */
    val repeatDays: Set<Int> = emptySet(),
    val oneShotEpochMillis: Long? = null,
    val enabled: Boolean = true,
    val restoreLastState: Boolean = true,
    val modeValue: String? = null,
    val fanValue: String? = null,
    val setpointC: Int? = null,
    val levelPercent: Int? = null,
    val routineId: String? = null,
    val occurrenceId: String? = null,
    val skippedDates: Set<String> = emptySet()
) {
    val isRepeating: Boolean
        get() = repeatDays.isNotEmpty()

    val hasExplicitOptions: Boolean
        get() = !modeValue.isNullOrBlank() ||
            !fanValue.isNullOrBlank() ||
            setpointC != null ||
            levelPercent != null

    fun formatTimeKorean(): String {
        val period = if (hour < 12) "오전" else "오후"
        val h12 = when {
            hour == 0 -> 12
            hour > 12 -> hour - 12
            else -> hour
        }
        return String.format(Locale.KOREA, "%s %d:%02d", period, h12, minute)
    }

    fun formatRepeatKorean(): String {
        if (repeatDays.isEmpty()) {
            val epoch = oneShotEpochMillis ?: return "1회"
            val date = Instant.ofEpochMilli(epoch).atZone(ZoneId.systemDefault()).toLocalDate()
            val today = LocalDate.now()
            return when (date) {
                today -> "오늘 (1회)"
                today.plusDays(1) -> "내일 (1회)"
                else -> date.format(DateTimeFormatter.ofPattern("M월 d일 (E)", Locale.KOREA))
            }
        }
        if (repeatDays.size == 7) return "매일"
        if (repeatDays == setOf(1, 2, 3, 4, 5)) return "평일"
        if (repeatDays == setOf(6, 7)) return "주말"
        val names = mapOf(1 to "월", 2 to "화", 3 to "수", 4 to "목", 5 to "금", 6 to "토", 7 to "일")
        return repeatDays.sorted().mapNotNull { names[it] }.joinToString("·")
    }

    fun formatActionKorean(): String {
        if (routineId != null) return "루틴 실행"
        if (!turnOn) return "전원 끄기"
        val details = mutableListOf<String>()
        modeValue?.takeIf { it.isNotBlank() }?.let { details.add(localizeScheduleMode(it)) }
        setpointC?.let { details.add("${it}°C") }
        fanValue?.takeIf { it.isNotBlank() }?.let { details.add("바람 ${localizeScheduleFan(it)}") }
        levelPercent?.let { details.add("밝기 ${it}%") }
        return when {
            details.isNotEmpty() -> "켜기 · ${details.joinToString(" · ")}"
            restoreLastState -> "켜기 (이전 상태)"
            else -> "전원 켜기"
        }
    }

    fun toJson(): JSONObject = JSONObject().apply {
        put("id", id)
        routineId?.let { put("routineId", it) }
        occurrenceId?.let { put("occurrenceId", it) }
        put("deviceId", deviceId)
        put("componentId", componentId)
        put("provider", provider.name)
        put("deviceName", deviceName)
        put("turnOn", turnOn)
        if (skippedDates.isNotEmpty()) put("skippedDates", JSONArray(skippedDates.toList()))
        put("hour", hour)
        put("minute", minute)
        val daysArr = JSONArray()
        repeatDays.sorted().forEach { daysArr.put(it) }
        put("repeatDays", daysArr)
        if (oneShotEpochMillis != null) put("oneShotEpochMillis", oneShotEpochMillis)
        put("enabled", enabled)
        put("restoreLastState", restoreLastState)
        modeValue?.let { put("modeValue", it) }
        fanValue?.let { put("fanValue", it) }
        setpointC?.let { put("setpointC", it) }
        levelPercent?.let { put("levelPercent", it) }
    }

    companion object {
        fun forRoutine(
            routine: SmartRoutine, hour: Int, minute: Int, repeatDays: Set<Int>,
            id: String = UUID.randomUUID().toString(), enabled: Boolean = true
        ) = DeviceSchedule(
            id = id, routineId = routine.id, deviceName = routine.name,
            deviceId = "routine:${routine.id}", componentId = "__routine__",
            hour = hour, minute = minute, repeatDays = repeatDays,
            enabled = enabled, turnOn = true, restoreLastState = false
        )

        fun fromJson(obj: JSONObject): DeviceSchedule? {
            val id = obj.optString("id").takeIf { it.isNotBlank() } ?: return null
            val deviceId = obj.optString("deviceId").takeIf { it.isNotBlank() } ?: return null
            val deviceName = obj.optString("deviceName").takeIf { it.isNotBlank() } ?: return null
            val providerName = obj.optString("provider", ProviderType.SMARTTHINGS.name)
            val provider = runCatching { ProviderType.valueOf(providerName) }
                .getOrDefault(ProviderType.SMARTTHINGS)
            val days = mutableSetOf<Int>()
            val daysArr = obj.optJSONArray("repeatDays")
            if (daysArr != null) {
                for (i in 0 until daysArr.length()) {
                    val d = daysArr.optInt(i, -1)
                    if (d in 1..7) days.add(d)
                }
            }
            return DeviceSchedule(
                id = id,
                routineId = obj.optString("routineId").takeIf { it.isNotBlank() },
                occurrenceId = obj.optString("occurrenceId").takeIf { it.isNotBlank() },
                deviceId = deviceId,
                componentId = obj.optString("componentId", "main").ifBlank { "main" },
                provider = provider,
                deviceName = deviceName,
                turnOn = obj.optBoolean("turnOn", true),
                hour = obj.optInt("hour", 8).coerceIn(0, 23),
                minute = obj.optInt("minute", 0).coerceIn(0, 59),
                repeatDays = days,
                skippedDates = obj.optJSONArray("skippedDates")?.let { a ->
                    (0 until a.length()).map { a.getString(it) }.toSet()
                }.orEmpty(),
                oneShotEpochMillis = if (obj.has("oneShotEpochMillis") && !obj.isNull("oneShotEpochMillis")) {
                    obj.optLong("oneShotEpochMillis")
                } else null,
                enabled = obj.optBoolean("enabled", true),
                restoreLastState = obj.optBoolean("restoreLastState", true),
                modeValue = obj.optString("modeValue").takeIf { it.isNotBlank() },
                fanValue = obj.optString("fanValue").takeIf { it.isNotBlank() },
                setpointC = if (obj.has("setpointC") && !obj.isNull("setpointC")) obj.optInt("setpointC") else null,
                levelPercent = if (obj.has("levelPercent") && !obj.isNull("levelPercent")) obj.optInt("levelPercent") else null
            )
        }

        fun localizeScheduleMode(raw: String): String = when (raw.lowercase().trim()) {
            "cleaning" -> "청소 시작"
            "homing" -> "충전 복귀"
            "idle", "pause" -> "일시정지"
            "part" -> "부분 청소"
            "repeat" -> "반복 청소"
            "stop" -> "정지"
            "auto" -> "자동"
            "cool" -> "냉방"
            "dry" -> "제습"
            "wind", "fanonly" -> "송풍"
            "heat" -> "난방"
            "normal", "general" -> "일반"
            "ventilation", "vent" -> "환기"
            "bypass" -> "바이패스"
            "sleep" -> "취침"
            "turbo", "power" -> "터보"
            else -> raw
        }

        fun localizeScheduleFan(raw: String): String = when (raw.lowercase().trim()) {
            "1", "33", "low", "weak" -> "약"
            "2", "66", "medium", "med", "mid", "normal" -> "중"
            "3", "100", "high", "strong" -> "강"
            "4" -> "최강"
            "auto" -> "자동"
            "turbo", "max" -> "터보"
            "sleep" -> "취침"
            else -> raw
        }
    }
}
