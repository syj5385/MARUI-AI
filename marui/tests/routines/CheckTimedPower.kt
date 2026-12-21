package com.home.edjooyyjunmarui.ai

import com.home.edjooyyjunmarui.smarthome.data.*
import kotlinx.coroutines.*
import com.home.edjooyyjunmarui.data.AppPreferences
import org.json.JSONObject
import android.content.Context
import kotlin.system.measureTimeMillis

private val light = SmartHomeDevice("fixture", ProviderType.SMARTTHINGS, "식탁 조명",
    null, null, "식탁", DeviceCategory.LIGHT, true, false, componentId = "second")

private class Fixture(
    val reports: List<Boolean?> = listOf(false),
    val loseResponse: Boolean? = null
) : SmartHomeProvider {
    override val providerType = light.provider
    val writes = mutableListOf<Boolean>()
    var reads = 0
    override suspend fun fetchDevices(token: String) = listOf(light)
    override suspend fun fetchDeviceStatus(token: String, device: SmartHomeDevice): DeviceStatusSnapshot {
        check(device == light)
        val state = reports.getOrNull(reads++)
        return DeviceStatusSnapshot(state == true, reportedPower = state)
    }
    override suspend fun setPower(token: String, device: SmartHomeDevice, turnOn: Boolean) {
        check(token == "test" && device == light)
        currentCoroutineContext().ensureActive()
        writes.add(turnOn)
        if (turnOn == loseResponse) error("unconfirmed")
    }
}

fun main() = runBlocking {
    val retry = Fixture(listOf(true, false))
    val ctx = Context::class.java.getDeclaredConstructor().newInstance()
    val prefs = AppPreferences(ctx).apply { saveSmartThingsToken("test") }
    val tools = RoutineTools(ctx, prefs, { retry }) { listOf(light) }
    val input = JSONObject().put("device_name", light.name).put("power", "on").put("duration_seconds", 5)
    for (bad in listOf(JSONObject(input.toString()).put("power", "off").toString(),
            JSONObject(input.toString()).put("duration_minutes", 2).toString(),
            JSONObject(input.toString()).put("duration_seconds", 1.5).toString())) {
        check(runCatching { tools.execute("control_device", JSONObject(bad)) }.isFailure)
    }
    check(retry.writes.isEmpty())
    val ms = measureTimeMillis {
        val response = tools.execute("control_device", input)
        check(response.getBoolean("attempted"))
        val result = response.getJSONArray("results").getJSONObject(0)
        check(result.getBoolean("ok") && result.getString("observed_power") == "off")
    }
    check(ms >= 5000 && retry.reads == 2 && retry.writes == listOf(true, false))
    val cancelled = Fixture()
    val job = launch(start = CoroutineStart.UNDISPATCHED) { timedPower(light, 59, cancelled, "test") }
    job.cancelAndJoin()
    check(cancelled.writes == listOf(true, false))
    val invalid = Fixture()
    for (n in listOf(0,60)) check(runCatching { timedPower(light, n, invalid, "test") }.isFailure)
    check(runCatching { timedPower(light.copy(category = DeviceCategory.ROBOT_VACUUM), 2, invalid, "test") }.isFailure)
    check(invalid.writes.isEmpty())
    listOf(Fixture(listOf(null)), Fixture(listOf(true,true,true)), Fixture(loseResponse=true),
        Fixture(loseResponse=false)).map { fixture -> async {
        val result = timedPower(light, 1, fixture, "test")
        check(!result.getBoolean("ok") && result.getBoolean("attempted"))
        if (fixture.loseResponse == null) check(result.getString("observed_power") != "off")
        check(fixture.writes == listOf(true, false))
    } }.awaitAll()
    println("timed power passed, 5s case with delayed readback: $ms ms")
}
