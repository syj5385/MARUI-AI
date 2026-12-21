package com.home.edjooyyjunmarui.ai

import android.content.Context
import com.home.edjooyyjunmarui.data.AppPreferences
import com.home.edjooyyjunmarui.routine.*
import com.home.edjooyyjunmarui.schedule.*
import com.home.edjooyyjunmarui.smarthome.data.*
import kotlinx.coroutines.*
import okhttp3.*
import okhttp3.ResponseBody.Companion.toResponseBody
import org.json.JSONObject
import java.time.OffsetDateTime

private class TestSwitch(val reports: List<Boolean?>, val lost: Boolean = false) : SmartHomeProvider {
    override val providerType = ProviderType.SMARTTHINGS
    var writes = 0
    var reads = 0
    override suspend fun fetchDevices(token: String) = error("No discovery")
    override suspend fun setPower(token: String, device: SmartHomeDevice, turnOn: Boolean) {
        check(token == "fixture" && !turnOn && device.componentId == "second" && device.id == "cube")
        writes++
        if (lost) error("response lost")
    }
    override suspend fun fetchDeviceStatus(token: String, device: SmartHomeDevice): DeviceStatusSnapshot {
        check(device.componentId == "second" && device.id == "cube")
        val value = reports.getOrNull(reads++)
        return DeviceStatusSnapshot(value == true, reportedPower = value)
    }
}

fun main() = runBlocking {
    val ctx = Context::class.java.getDeclaredConstructor().newInstance()
    val prefs = AppPreferences(ctx).apply { saveSmartThingsToken("fixture"); setAssistantCustomPrompt("개인 문구") }
    val action = RoutineAction("cube", "second", ProviderType.SMARTTHINGS, "거실 큐브", true, durationMinutes = 4)
    val provider = SmartThingsProvider()
    val tools = AssistantToolExecutor(ctx, prefs, provider)
    val prompt = tools.buildSystemToolInstructions()
    check(prompt.contains("개인 문구") && prompt.contains("list_auto_off_timers") &&
        prompt.contains("update_auto_off_timer") && prompt.contains("cancel_auto_off_timer"))
    suspend fun call(name: String, id: String? = null, extra: String = "{}"): JSONObject =
        JSONObject(tools.execute(JSONObject(extra).put("tool", name).put("timer_id", id)))
    val list = "list_auto_off_timers"
    val update = "update_auto_off_timer"
    val cancel = "cancel_auto_off_timer"
    val alarm = Class.forName("android.app.AlarmManager")
    fun flag(key: String, on: Boolean) = alarm.getField(key).setBoolean(null, on)
    var ons = 0
    val mock = OkHttpClient.Builder().addInterceptor { chain ->
        val request = chain.request()
        if (request.method == "GET") {
            val json = if (request.url.encodedPath.endsWith("/devices"))
                """{"items":[{"deviceId":"cube","label":"거실 큐브","components":[{"id":"second","capabilities":[{"id":"switch"}]}]}]}"""
            else """{"components":{"second":{"switch":{"switch":{"value":"off"}}}}}"""
            return@addInterceptor Response.Builder().request(request).protocol(Protocol.HTTP_1_1)
                .code(200).message("OK").body(json.toResponseBody()).build()
        }
        val buf = okio.Buffer()
        request.body!!.writeTo(buf)
        val command = JSONObject(buf.readUtf8()).getJSONArray("commands").getJSONObject(0)
        check(request.method == "POST" && request.url.encodedPath.endsWith("/cube/commands"))
        check(command.getString("component") == "second" && command.getString("command") == "on")
        ons++
        Response.Builder().request(request).protocol(Protocol.HTTP_1_1).code(200).message("OK")
            .body("{}".toResponseBody()).build()
    }.build()
    provider.javaClass.getDeclaredField("client").apply { isAccessible = true }.set(provider, mock)
    val start = System.currentTimeMillis()
    val request = """{"type":"tool_call","tool":"control_devices","actions":[{"device_id":"cube","component_id":"second","power":"on","duration_minutes":4}]}"""
    val replies = mutableListOf<String>()
    tools.completeToolCalls(request, send = {
        replies.add(it.removePrefix("[TOOL_RESULT] "))
        if (replies.size == 1) request else "완료"
    })
    check(replies.size == 2 && replies.first() == replies.last())
    val result = JSONObject(replies.first()).getJSONArray("results").getJSONObject(0)
    val timer = result.getJSONObject("timer")
    check(result.getBoolean("ok") && timer.getString("status") == "scheduled" && ons == 1)
    val original = timer.getString("timer_id")
    val at = OffsetDateTime.parse(timer.getString("off_at"))
    check(at.toInstant().toEpochMilli() in start+240000..System.currentTimeMillis()+240000)
    check(call(list).getJSONArray("timers").getJSONObject(0).getString("timer_id") == original)
    check(call("list_routine_triggers").getJSONArray("triggers").length() == 0)
    ScheduleManager.rescheduleAll(ctx)
    check(AutoOffTimers.list(ctx, false, null).size == 1)
    flag("fail", true)
    val failed = JSONObject(tools.execute(JSONObject(request))).getJSONArray("results").getJSONObject(0)
    check(!failed.getBoolean("ok") && failed.getBoolean("power_applied") &&
        failed.getJSONObject("timer").getString("status") == "registration_unconfirmed")
    flag("fail", false)
    check(prefs.getDeviceSchedules().single().id == original)
    for (bad in listOf("{after_minutes:0}","{add_minutes:-6}","{after_minutes:1.5}",
        "{after_minutes:2,add_minutes:1}","{power:'on'}","{off_at:'2000-01-01T01:00:00+09:00'}")) {
        check(runCatching { call(update, original, bad) }.isFailure)
    }
    flag("inexact", true)
    val changed = call(update, original, "{add_minutes:3}").getJSONObject("timer")
    flag("inexact", false)
    check(!changed.getBoolean("exact_alarm") && OffsetDateTime.parse(changed.getString("off_at")) == at.plusMinutes(3))
    val second = changed.getString("timer_id")
    check(original != second && runCatching { call(cancel, original) }.isFailure)
    val third = call(update, second, "{after_minutes:1}").getJSONObject("timer").getString("timer_id")
    val fourth = call(update, third, "{off_at:'$at'}").getJSONObject("timer").getString("timer_id")
    val untouched = AutoOffTimers.register(ctx, action.copy(componentId="main"), 2).getString("timer_id")
    val cancelled = call(cancel, fourth).getJSONObject("timer")
    check(cancelled.getString("status") == "cancelled" && prefs.getDeviceSchedules().single().id == untouched)
    val probe = TestSwitch(listOf(false))
    for (id in listOf(original, second, third, fourth, untouched)) AutoOffTimers.execute(ctx, id) { probe }
    check(probe.writes == 0)
    call(cancel, untouched)
    val legacy = DeviceSchedule("routine_timer_cube_second", "cube","second",ProviderType.SMARTTHINGS,
        "거실 큐브",false,1,2,oneShotEpochMillis=System.currentTimeMillis()+60000)
    prefs.saveDeviceSchedules(listOf(legacy))
    check(call(list).getJSONArray("timers").getJSONObject(0).getString("timer_id") == legacy.id)
    suspend fun due(stub: TestSwitch): JSONObject {
        val id = AutoOffTimers.register(ctx, action, 4).getString("timer_id")
        prefs.saveDeviceSchedules(listOf(prefs.getDeviceSchedules().single().copy(oneShotEpochMillis=1)))
        check(call(list, id).getJSONArray("timers").getJSONObject(0).getString("status") == "overdue")
        coroutineScope {
            repeat(2) { launch { AutoOffTimers.execute(ctx, id) { stub } } }
        }
        check(prefs.getDeviceSchedules().isEmpty())
        return call(list,id).getJSONArray("timers").getJSONObject(0)
    }
    val delayed = TestSwitch(listOf(true,false))
    check(due(delayed).getString("status") == "off_confirmed" && delayed.reads == 2 && delayed.writes == 1)
    val lost = TestSwitch(listOf(false),true)
    val uncertain = due(lost)
    check(!uncertain.getBoolean("off_accepted") && uncertain.getString("observed_power") == "off" && lost.writes == 1)
    check(due(TestSwitch(listOf(true,true,true))).getString("status") == "still_on")
    check(due(TestSwitch(emptyList())).getString("observed_power") == "unknown")
    prefs.clearSmartThingsToken()
    check(due(probe).getString("reason") == "missing_connection" && probe.writes == 0)
    check(call(list).getJSONArray("timers").length() == 0)
    check(call(list, extra="{include_history:true}").getJSONArray("timers").length() >= 10)
    val reply = tools.completeToolCalls("""{"type":"tool_call","tool":"list_auto_off_timers","include_history":true}""",
        send = { check(it.startsWith("[TOOL_RESULT]") && it.contains("off_confirmed")); "조회 완료" })
    check(reply == "조회 완료")
    println("PASS auto-off registration, history, editing, cancellation, stale and duplicate alarms, readback")
}
