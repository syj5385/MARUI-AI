package com.home.edjooyyjunmarui.schedule

import org.json.JSONArray
import org.json.JSONObject
import java.time.ZonedDateTime

private val editFields = setOf("hour", "minute", "repeat_days", "after_minutes", "power",
    "mode", "fan", "setpoint", "level", "enabled")

internal fun DeviceSchedule.editedBy(request: JSONObject, now: ZonedDateTime = ZonedDateTime.now()): DeviceSchedule {
    val keys = request.keys().asSequence().toSet() - setOf("type", "tool", "schedule_id")
    require(keys.isNotEmpty() && editFields.containsAll(keys)) { "수정할 항목을 확인해 주세요. 기기 변경은 지원하지 않습니다." }

    require(routineId == null || keys.none { it in setOf("power", "mode", "fan", "setpoint", "level") }) {
        "루틴 예약의 기기 동작은 루틴에서 수정해 주세요."
    }

    fun number(key: String, range: IntRange): Int {
        val value = request.opt(key)
        require(value is Int && value in range) { "$key 값은 ${range.first}~${range.last} 정수여야 합니다." }
        return value
    }
    fun option(key: String, previous: String?): String? {
        if (key !in keys) return previous
        if (request.isNull(key)) return null
        val value = request.opt(key)
        require(value is String && value.isNotBlank() && value != "null") { "$key 값을 확인해 주세요." }
        return value.trim()
    }

    val days = if ("repeat_days" in keys) {
        val arr = request.opt("repeat_days")
        require(arr is JSONArray) { "반복 요일은 배열로 지정해 주세요." }
        (0 until arr.length()).map { index ->
            val day = arr.opt(index)
            require(day is Int && day in 1..7) { "요일은 1~7로 지정해 주세요." }
            day
        }.toSet()
    } else repeatDays
    val relative = if ("after_minutes" in keys) {
        require("hour" !in keys && "minute" !in keys && days.isEmpty()) {
            "상대 시간은 일회성 예약에만 단독으로 사용해 주세요. 반복을 해제하려면 repeat_days를 []로 지정하세요."
        }
        now.plusMinutes(number("after_minutes", 1..Int.MAX_VALUE).toLong())
    } else null
    val h = relative?.hour ?: if ("hour" in keys) number("hour", 0..23) else hour
    val m = relative?.minute ?: if ("minute" in keys) number("minute", 0..59) else minute
    val active = if ("enabled" in keys) request.opt("enabled") as? Boolean
        ?: throw IllegalArgumentException("enabled는 true 또는 false여야 합니다.") else enabled
    val epoch = when {
        days.isNotEmpty() -> null
        relative != null -> relative.toInstant().toEpochMilli()
        h != hour || m != minute || isRepeating -> null // upsert computes the next occurrence
        active && !enabled && (oneShotEpochMillis ?: 0L) <= now.toInstant().toEpochMilli() + 1000 -> null
        else -> oneShotEpochMillis
    }
    return copy(hour = h, minute = m, repeatDays = days, oneShotEpochMillis = epoch, enabled = active,
        turnOn = if ("power" !in keys) turnOn else when (request.opt("power")) {
            "on" -> true
            "off" -> false
            else -> throw IllegalArgumentException("power는 on 또는 off여야 합니다.")
        },
        modeValue = option("mode", modeValue), fanValue = option("fan", fanValue),
        setpointC = if ("setpoint" !in keys) setpointC else if (request.isNull("setpoint")) null else number("setpoint", 5..40),
        levelPercent = if ("level" !in keys) levelPercent else if (request.isNull("level")) null else number("level", 1..100))
}
