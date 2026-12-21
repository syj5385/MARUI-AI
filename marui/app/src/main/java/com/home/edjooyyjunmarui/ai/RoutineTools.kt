package com.home.edjooyyjunmarui.ai

import android.content.Context
import com.home.edjooyyjunmarui.data.AppPreferences
import com.home.edjooyyjunmarui.routine.*
import com.home.edjooyyjunmarui.schedule.AutoOffTimers
import com.home.edjooyyjunmarui.smarthome.data.*
import org.json.JSONArray
import org.json.JSONObject
import java.time.*
import java.util.UUID

internal class RoutineTools @JvmOverloads constructor(
    private val context: Context,
    private val prefs: AppPreferences,
    private val powerProvider: (ProviderType) -> SmartHomeProvider = {
        when (it) {
            ProviderType.SMARTTHINGS -> SmartThingsProvider()
            ProviderType.LG_THINQ -> LgThinQProvider()
        }
    },
    private val smartThings: SmartThingsProvider? = null,
    private val loadDevices: suspend () -> List<SmartHomeDevice>
) {
    private fun ok() = JSONObject().put("ok",true)
    private fun instant(ms: Long) = Instant.ofEpochMilli(ms).atZone(ZoneId.systemDefault())
    private fun id() = UUID.randomUUID().toString()

    suspend fun execute(tool: String, input: JSONObject): JSONObject {
        when (tool) {
            "list_auto_off_timers" -> {
                input.checkKeys("include_history timer_id")
                val id = if (input.has("timer_id")) input.strictText("timer_id") else null
                val timers = AutoOffTimers.list(context, input.flag("include_history", false), id)
                return ok().put("timers", JSONArray(timers))
            }
            "cancel_auto_off_timer" -> {
                input.checkKeys("timer_id")
                return ok().put("timer", AutoOffTimers.edit(context, input.strictText("timer_id"), null))
            }
            "update_auto_off_timer" -> {
                input.checkKeys("timer_id after_minutes add_minutes off_at")
                require(input.length() == 2) { "변경 방식 한 가지만 선택해 주세요." }
                val timer = AutoOffTimers.edit(context, input.strictText("timer_id")) { old ->
                    when {
                        input.has("after_minutes") -> System.currentTimeMillis() +
                            input.number("after_minutes", 1..Int.MAX_VALUE) * 60_000L
                        input.has("add_minutes") -> Math.addExact(old,
                            input.number("add_minutes", -Int.MAX_VALUE..Int.MAX_VALUE).also {
                                require(it != 0) { "변경할 분 수를 지정해 주세요." }
                            } * 60_000L)
                        else -> OffsetDateTime.parse(input.strictText("off_at")).toInstant().toEpochMilli()
                    }
                }
                return ok().put("timer", timer)
            }
        }
        val plans = RoutineStore.plans(context)
        val routineId = input.optString("routine_id")
        val selected = plans.filter { routineId.isBlank() || it.routine.id == routineId }
        fun target(): RoutinePlan {
            require(routineId.isNotBlank()) { "목록에서 routine_id를 확인해 주세요." }
            return selected.singleOrNull() ?: throw IllegalArgumentException("루틴을 다시 조회해 주세요.")
        }
        when(tool) {
            "list_routines" -> {
                val list = selected.filter {
                    when(input.optString("filter","all")) {
                        "manual" -> it.routine.manual
                        "automatic" -> it.times.isNotEmpty()
                        "all" -> true
                        else -> throw IllegalArgumentException("필터는 all, manual, automatic 중 하나입니다.")
                    }
                }
                return ok().put("routines",JSONArray(list.map { it.describe() }))
            }
            "get_routine_details" -> return ok().put("routine",target().describe())
            "list_routine_triggers" -> {
                val date = if (input.has("date")) LocalDate.parse(input.strictText("date")) else null
                val times = selected.flatMap { it.times }.filter { time ->
                    date == null || time.enabled && time.nextTime()?.let { next ->
                        if (!time.isRepeating) instant(next).toLocalDate() == date
                        else date.dayOfWeek.value in time.repeatDays && date.toString() !in time.skippedDates &&
                            date.atTime(time.hour,time.minute).atZone(ZoneId.systemDefault()).isAfter(ZonedDateTime.now())
                    } == true
                }.sortedBy { it.nextTime() ?: Long.MAX_VALUE }
                return ok().put("triggers",JSONArray(times.map { it.describeTime() }))
            }
            "get_routine_history","get_execution_details" -> {
                val events = RoutineHistory.read(context)
                if (tool == "get_execution_details") return ok().put("execution",requireNotNull(
                    events.find { it.getString("execution_id") == input.strictText("execution_id") }
                ) { "해당 실행 기록이 없습니다." })
                val date = if (input.has("date")) LocalDate.parse(input.strictText("date")) else null
                val history = events.filter {
                    (routineId.isBlank() || it.getString("routine_id") == routineId) &&
                    (date == null || instant(it.getLong("time")).toLocalDate() == date) &&
                    (!input.flag("failed_only",false) || it.getInt("failed") > 0)
                }.map { it.remove("results"); it.put("local_time",instant(it.getLong("time")).toString()) }
                return ok().put("history",JSONArray(history))
            }
            "control_device","control_devices" -> {
                val devices = loadDevices()
                if (input.has("duration_seconds")) {
                    require(tool == "control_device") { "초 단위 제어는 기기 하나만 지정해 주세요." }
                    input.checkKeys("device_id component_id device_name power duration_seconds")
                    val seconds = input.number("duration_seconds", 1..59)
                    require(input.strictText("power") == "on") { "초 단위 제어는 켜기 후 끄기 전용입니다." }
                    val action = JSONObject(input.toString()).apply { remove("duration_seconds") }.resolveAction(devices)
                    val device = devices.single { it.id == action.deviceId && it.componentId == action.componentId &&
                            it.provider == action.provider }
                    require(!prefs.isDemoMode() && !device.id.startsWith("demo-")) { "데모 기기는 실제 전원을 확인할 수 없습니다." }
                    val token = when (device.provider) {
                        ProviderType.SMARTTHINGS -> prefs.getSmartThingsToken()
                        ProviderType.LG_THINQ -> prefs.getLgThinQToken()
                    }
                    val result = timedPower(device, seconds, powerProvider(device.provider), token.orEmpty())
                    return ok().put("ok", result.getBoolean("ok")).put("attempted", true)
                        .put("results", JSONArray().put(result))
                }
                val commands = if (tool == "control_device") listOf(input) else input.items("actions")
                val actions = commands.map { it.resolveAction(devices) }
                require(actions.none { it.hasTimeCondition }) { "즉시 제어에 시간 조건을 설정할 수 없습니다." }
                val provider = smartThings ?: SmartThingsProvider()
                val results = actions.map { RoutineExecutor.executeAction(context, prefs, it, provider) }
                return ok().put("ok", results.all { it.ok }).put("attempted", true)
                    .put("results", JSONArray(results.map { it.describe() }))
            }
            "create_routine" -> {
                input.checkKeys("name manual start_delay_minutes actions triggers")
                val name = input.strictText("name")
                require(plans.none { it.routine.name.equals(name,true) }) { "같은 이름이 있습니다. 기존 루틴을 확인해 주세요." }
                val devices = loadDevices()
                val actions = input.items("actions").map { it.resolveAction(devices) }
                val triggers = if (input.has("triggers")) input.items("triggers") else emptyList()
                val manual = input.flag("manual",triggers.isEmpty())
                require(manual || triggers.isNotEmpty()) { "실행 방법을 지정해 주세요." }
                val delay = if (input.has("start_delay_minutes")) input.number("start_delay_minutes",0..1440) else 0
                require(manual || delay == 0) { "시작 지연은 직접 실행 전용입니다." }
                val r = SmartRoutine(id(),name,actions,delay,manual = manual)
                val plan = RoutinePlan(r,triggers.map { r.newTime(it) })
                return ok().put("routine",RoutineStore.save(context,null,plan)!!.describe())
            }
            "delete_routine" -> {
                input.checkKeys("routine_id")
                RoutineStore.save(context,target(),null)
                return ok().put("deleted",routineId)
            }
            "run_routine" -> {
                input.checkKeys("routine_id")
                val r = target().routine
                require(r.manual) { "직접 실행이 꺼져 있습니다." }
                val result = RoutineExecutor.runRoutine(context, prefs, r, smartThings ?: SmartThingsProvider())
                result.scheduledStartMillis?.let { return ok().put("pending_start",formatRoutineStartTime(it)) }
                return ok().put("ok",result.failCount == 0).put("attempted", true).put("results",JSONArray(result.results.map {
                    it.describe().put("device",it.deviceName)
                })).put("skipped",r.actions.size-result.results.size)
            }
            "cancel_pending_run" -> {
                val r = target().routine
                RoutineStartScheduler.cancelStart(context,r.id,requireNotNull(r.pendingStartMillis) { "대기 중인 실행이 없습니다." })
                return ok().put("cancelled",r.id)
            }
        }
        val original = target()
        var plan = original
        val edits = if (tool == "update_routine" && input.has("edits")) {
            input.checkKeys("routine_id edits")
            input.items("edits")
        } else listOf(JSONObject(input.toString()).apply { remove("routine_id"); put("tool",tool) })
        for (edit in edits) {
            val op = edit.strictText("tool")
            edit.remove("tool")
            plan = applyEdit(plan,op,edit)
        }
        if (plan.routine.name != original.routine.name) {
            require(plans.none { it.routine.name.equals(plan.routine.name,true) }) { "이미 사용 중인 이름입니다." }
        }
        val saved = RoutineStore.save(context,original,plan)!!
        return ok().put("routine",saved.describe())
    }

    private suspend fun applyEdit(plan: RoutinePlan, op: String, p: JSONObject): RoutinePlan {
        val r = plan.routine
        val actions = r.actions.toMutableList()
        val times = plan.times.toMutableList()
        fun actionIndex() = actions.indexOfFirst { it.actionId == p.strictText("action_id") }
            .also { require(it >= 0) { "동작 ID를 확인해 주세요." } }
        fun timeIndex() = times.indexOfFirst { it.id == p.strictText("trigger_id") }
            .also { require(it >= 0) { "실행 시각 ID를 확인해 주세요." } }
        when(op) {
            "update_routine" -> {
                p.checkKeys("name manual start_delay_minutes")
                return plan.copy(routine = r.copy(name = if (p.has("name")) p.strictText("name") else r.name,
                    manual = p.flag("manual",r.manual),
                    startDelayMinutes = if (p.has("start_delay_minutes")) p.number("start_delay_minutes",0..1440) else r.startDelayMinutes))
            }
            "add_routine_action" -> {
                p.checkKeys("action")
                actions.add(p.getJSONObject("action").resolveAction(loadDevices()))
            }
            "update_routine_action" -> {
                p.checkKeys("action_id changes")
                val i = actionIndex()
                actions[i] = actions[i].patch(p.getJSONObject("changes"))
            }
            "remove_routine_action" -> {
                p.checkKeys("action_id")
                actions.removeAt(actionIndex())
            }
            "reorder_routine_actions" -> {
                p.checkKeys("action_ids")
                val order = p.getJSONArray("action_ids")
                val ids = (0 until order.length()).map { order.getString(it) }
                require(ids.size == actions.size && ids.toSet() == actions.map { it.actionId }.toSet())
                actions.sortBy { ids.indexOf(it.actionId) }
            }
            "add_routine_trigger" -> {
                p.checkKeys("trigger")
                times.add(r.newTime(p.getJSONObject("trigger")))
            }
            "update_routine_trigger" -> {
                p.checkKeys("trigger_id changes")
                val i = timeIndex()
                times[i] = times[i].editTime(p.getJSONObject("changes"))
            }
            "remove_routine_trigger" -> {
                p.checkKeys("trigger_id")
                times.removeAt(timeIndex())
            }
            "skip_routine_occurrence" -> {
                p.checkKeys("trigger_id date")
                val i = timeIndex()
                val t = times[i]
                val date = LocalDate.parse(p.strictText("date"))
                require(t.enabled && t.isRepeating && date.dayOfWeek.value in t.repeatDays &&
                    date.atTime(t.hour,t.minute).atZone(ZoneId.systemDefault()).isAfter(ZonedDateTime.now())) {
                    "해당 날짜에 예정된 반복 실행이 없습니다."
                }
                times[i] = t.copy(skippedDates = t.skippedDates.filter { it >= LocalDate.now().toString() }.toSet() + date.toString())
            }
            else -> throw IllegalArgumentException("도구를 확인해 주세요.")
        }
        return RoutinePlan(r.copy(actions = actions),times)
    }
}
