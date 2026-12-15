package com.home.edjooyyjunmarui.ai

import com.home.edjooyyjunmarui.routine.*
import com.home.edjooyyjunmarui.schedule.*
import com.home.edjooyyjunmarui.smarthome.data.*
import org.json.JSONArray
import org.json.JSONObject
import java.time.*

internal fun JSONObject.strictText(key: String): String =
    (opt(key) as? String)?.trim()?.takeIf { it.isNotEmpty() } ?: throw IllegalArgumentException("$key 값이 필요합니다.")

internal fun JSONObject.flag(key: String, fallback: Boolean): Boolean =
    if (!has(key)) fallback else opt(key) as? Boolean ?: throw IllegalArgumentException("$key 값은 true 또는 false입니다.")

internal fun JSONObject.items(key: String): List<JSONObject> {
    val array = getJSONArray(key)
    require(array.length() > 0) { "$key 항목이 비어 있습니다." }
    return (0 until array.length()).map { array.getJSONObject(it) }
}

internal fun JSONObject.checkKeys(allowed: String) {
    val extra = keys().asSequence().toSet() - allowed.split(" ").toSet()
    require(extra.isEmpty()) { "지원하지 않는 항목: " + extra.joinToString() }
}

internal fun JSONObject.number(key: String, range: IntRange): Int {
    val value = opt(key)
    require(value is Int && value in range) { "$key 값은 ${range.first}~${range.last} 정수여야 합니다." }
    return value
}

internal fun RoutineAction.patch(p: JSONObject): RoutineAction {
    p.checkKeys("power mode fan setpoint level duration_minutes condition_start_hour condition_end_hour")
    fun option(key: String, current: String?) =
        if (!p.has(key)) current else if (p.isNull(key)) null else p.strictText(key)
    fun number(key: String, range: IntRange, current: Int?) =
        if (!p.has(key)) current else if (p.isNull(key)) null else p.number(key, range)
    val on = if (!p.has("power")) turnOn else when(p.strictText("power")) {
        "on" -> true
        "off" -> false
        else -> throw IllegalArgumentException("power는 on 또는 off입니다.")
    }
    val start = number("condition_start_hour", 0..23, conditionStartHour)
    val end = number("condition_end_hour", 0..23, conditionEndHour)
    require((start == null) == (end == null)) { "시간 조건의 시작과 끝을 함께 지정해 주세요." }
    val updated = copy(turnOn = on, modeValue = option("mode", modeValue), fanValue = option("fan", fanValue),
        setpointC = number("setpoint",5..40,setpointC), levelPercent = number("level",1..100,levelPercent),
        durationMinutes = number("duration_minutes",1..Int.MAX_VALUE,durationMinutes),
        conditionStartHour = start, conditionEndHour = end)
    if (!on) {
        require(listOf("mode","fan","setpoint","level","duration_minutes").all { p.isNull(it) }) { "끄기 동작에 켜기 옵션을 지정할 수 없습니다." }
        return updated.copy(modeValue = null, fanValue = null, setpointC = null, levelPercent = null, durationMinutes = null)
    }
    require(provider != ProviderType.LG_THINQ || !updated.hasExplicitOptions) { "이 기기는 전원 제어만 지원합니다." }
    return updated
}

internal fun JSONObject.resolveAction(devices: List<SmartHomeDevice>): RoutineAction {
    fun norm(text: String) = text.filterNot { it.isWhitespace() }.lowercase()
    val match = if (has("device_id")) {
        devices.filter { it.id == strictText("device_id") && (!has("component_id") || it.componentId == strictText("component_id")) }
    } else {
        val name = norm(strictText("device_name"))
        devices.filter { norm(it.name) == name || norm(it.roomName + it.name) == name }
    }
    val d = match.singleOrNull() ?: throw IllegalArgumentException("기기를 특정할 수 없습니다. 목록에서 기기와 구성 요소를 확인해 주세요.")
    require(d.supportsSwitch) { d.name + " 기기는 제어할 수 없습니다." }
    val fields = JSONObject(toString())
    listOf("device_id","component_id","device_name").forEach { fields.remove(it) }
    require(fields.has("power") || listOf("mode","fan","level","setpoint","duration_minutes").any { !fields.isNull(it) }) { "제어할 동작을 지정해 주세요." }
    return RoutineAction(d.id,d.componentId,d.provider,d.name,true).patch(fields)
}

internal fun DeviceSchedule.editTime(input: JSONObject, now: ZonedDateTime = ZonedDateTime.now()): DeviceSchedule {
    input.checkKeys("date hour minute after_minutes repeat_days enabled")
    val patch = JSONObject(input.toString())
    patch.remove("date")
    val changed = if (patch.length() > 0) editedBy(patch, now) else this
    val date = when {
        input.has("date") -> {
            require(!changed.isRepeating && !input.has("after_minutes")) { "날짜는 일회성 시각에만 지정하세요." }
            LocalDate.parse(input.strictText("date"))
        }
        !changed.isRepeating && !input.has("after_minutes") && oneShotEpochMillis != null &&
            oneShotEpochMillis > now.toInstant().toEpochMilli() && (input.has("hour") || input.has("minute")) ->
            Instant.ofEpochMilli(oneShotEpochMillis).atZone(now.zone).toLocalDate()
        else -> null
    }
    val epoch = date?.atTime(changed.hour,changed.minute)?.atZone(now.zone)?.toInstant()?.toEpochMilli()
    if (epoch != null) require(epoch > now.toInstant().toEpochMilli()) { "이미 지난 실행 시각입니다." }
    return changed.copy(oneShotEpochMillis = epoch ?: changed.oneShotEpochMillis,
        skippedDates = if (changed.repeatDays == repeatDays) skippedDates else emptySet())
}

internal fun SmartRoutine.newTime(input: JSONObject): DeviceSchedule {
    require(input.has("hour") || input.has("after_minutes")) { "시각 또는 몇 분 뒤인지 지정해 주세요." }
    return DeviceSchedule.forRoutine(this,0,0,emptySet()).editTime(input)
}

internal fun RoutinePlan.describe() = JSONObject().apply {
    put("routine_id",routine.id)
    put("name",routine.name)
    put("manual",routine.manual)
    put("start_delay_minutes",routine.startDelayMinutes)
    routine.pendingStartMillis?.let { put("pending_start",formatRoutineStartTime(it)) }
    put("actions",JSONArray(routine.actions.map {
        it.toJson().put("action_id",it.actionId).put("summary",it.formatActionKorean())
    }))
    put("triggers",JSONArray(times.map { it.describeTime() }))
}

internal fun DeviceSchedule.describeTime() = JSONObject().apply {
    put("trigger_id",id)
    put("routine_id",routineId)
    put("name",deviceName)
    put("enabled",enabled)
    put("repeat",formatRepeatKorean())
    put("time",formatTimeKorean())
    put("repeat_days",JSONArray(repeatDays.sorted()))
    put("skipped_dates",JSONArray(skippedDates.sorted()))
    nextTime()?.let { put("next_run", Instant.ofEpochMilli(it).atZone(ZoneId.systemDefault()).toString()) }
}
