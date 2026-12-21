package com.home.edjooyyjunmarui.ai

import android.content.Context
import com.home.edjooyyjunmarui.data.AppPreferences
import com.home.edjooyyjunmarui.smarthome.data.ProviderType
import com.home.edjooyyjunmarui.smarthome.data.SmartHomeDevice
import com.home.edjooyyjunmarui.smarthome.data.SmartHomeRepository
import com.home.edjooyyjunmarui.smarthome.data.SmartThingsProvider
import kotlinx.coroutines.ensureActive
import kotlin.coroutines.coroutineContext
import org.json.JSONArray
import org.json.JSONObject
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.util.Locale

class AssistantToolExecutor(
    private val context: Context,
    private val prefs: AppPreferences,
    private val smartThingsProvider: SmartThingsProvider = SmartThingsProvider(),
    private val repository: SmartHomeRepository = SmartHomeRepository(prefs, smartThingsProvider)
) {
    private var cachedDevices: List<SmartHomeDevice>? = null
    private var cachedDevicesAtMs: Long = 0L

    fun buildCurrentTimeContext(): String {
        val now = LocalDateTime.now()
        val fmt = DateTimeFormatter.ofPattern("yyyy-MM-dd (E) HH:mm", Locale.KOREA)
        return "[현재 시각: ${now.format(fmt)}]"
    }

    fun buildSystemToolInstructions(): String = routineInstructions.let { base ->
        val custom = prefs.getAssistantCustomPrompt().trim()
        if (custom.isNotBlank()) {
            "$base\n\n[사용자 지정 기본 지침]\n$custom"
        } else {
            base
        }
    }

    internal suspend fun completeToolCalls(
        firstReply: String,
        send: suspend (String) -> String,
        beforeTool: (String) -> Unit = {},
        afterTool: () -> Unit = {}
    ): String {
        var reply = firstReply
        val completed = mutableMapOf<String,String>()
        repeat(20) {
            val call = parseToolCall(reply) ?: return reply
            coroutineContext.ensureActive()
            val key = canonical(call)
            val tool = call.optString("tool")
            val read = tool.startsWith("get_") || tool.startsWith("list_")
            beforeTool(if (read) "마루이 홈 조회 중…" else "마루이 홈 요청 처리 중…")
            val result = try {
                if (!read && key in completed) completed.getValue(key)
                else execute(call).also {
                    if (!read) {
                        val response = JSONObject(it)
                        if (response.optBoolean("ok") || response.optBoolean("attempted")) completed[key] = it
                    }
                }
            } catch (e: Exception) {
                coroutineContext.ensureActive()
                JSONObject().put("ok",false).put("error",e.message ?: "도구 요청을 확인해 주세요.").toString()
            } finally {
                afterTool()
            }
            reply = send("[TOOL_RESULT] $result")
        }
        return "도구 호출 한도에 도달했습니다. 실행 결과를 확인해 주세요."
    }

    private fun canonical(value: Any): String = when (value) {
        is JSONObject -> value.keys().asSequence().toList().sorted().joinToString(",", "{", "}") {
            JSONObject.quote(it) + ":" + canonical(value.get(it))
        }
        is JSONArray -> (0 until value.length()).joinToString(",", "[", "]") { canonical(value.get(it)) }
        is String -> JSONObject.quote(value)
        else -> value.toString()
    }

    internal fun parseToolCall(reply: String): JSONObject? {
        val body = reply.trim().removePrefix("```json").removePrefix("```").removeSuffix("```").trim()
        if (!body.startsWith("{") || !body.endsWith("}")) return null
        return runCatching { JSONObject(body) }.getOrNull()?.takeIf { it.optString("type") == "tool_call" }
    }

    private suspend fun devices(refresh: Boolean = false): List<SmartHomeDevice> {
        val isDemo = prefs.isDemoMode()
        val hasAnyToken = !prefs.getSmartThingsToken().isNullOrBlank() || !prefs.getLgThinQToken().isNullOrBlank()
        require(isDemo || hasAnyToken) { "스마트홈 토큰을 먼저 설정해 주세요." }
        val nowMs = System.currentTimeMillis()
        val useCache = !refresh &&
            cachedDevices != null &&
            (nowMs - cachedDevicesAtMs) < 30_000L

        if (useCache) return cachedDevices!!
        val fetched = if (isDemo && !hasAnyToken) repository.demoDevices() else repository.fetchAllDevices()
        cachedDevices = fetched
        cachedDevicesAtMs = nowMs
        return fetched
    }

    internal suspend fun execute(call: JSONObject): String {
        val tool = call.strictText("tool")
        val input = JSONObject(call.toString()).apply { remove("type"); remove("tool") }
        if (tool != "list_devices" && tool != "get_device_details") {
            val result = RoutineTools(context, prefs, smartThings = smartThingsProvider) { devices() }.execute(tool,input)
            if (tool in listOf("control_device","control_devices","run_routine")) cachedDevices = null
            return result.toString()
        }
        val devices = devices(true)
        val isDemo = prefs.isDemoMode()
        return when (tool) {
            "list_devices" -> {
                val arr = JSONArray()
                devices.forEach { d ->
                    arr.put(JSONObject().apply {
                        put("name", d.name)
                        put("device_id", d.id)
                        put("component_id", d.componentId)
                        put("room", d.roomName)
                        put("controllable", d.supportsSwitch)
                        put("power", if (d.isOn) "on" else "off")
                        d.statusDetail?.let { put("status", it) }
                    })
                }
                JSONObject().apply {
                    put("ok", true)
                    put("devices", arr)
                }.toString()
            }

            else -> {
                val name = input.strictText("device_name")
                val matched = devices.singleOrNull { it.name == name || it.roomName + " " + it.name == name }
                    ?: throw IllegalArgumentException("기기 이름과 방을 확인해 주세요.")
                val stToken = prefs.getSmartThingsToken()
                if (matched.provider != ProviderType.SMARTTHINGS || (!isDemo && stToken.isNullOrBlank())) {
                    return JSONObject().apply {
                        put("ok", true)
                        put("device_name", matched.name)
                        put("room", matched.roomName)
                        put("power", if (matched.isOn) "on" else "off")
                        matched.statusDetail?.let { put("status", it) }
                    }.toString()
                }

                runCatching {
                    val st = if (isDemo || matched.id.startsWith("demo-")) {
                        SmartThingsProvider.demoControlState(matched.id, matched.name)
                    } else {
                        smartThingsProvider.fetchDeviceControlState(stToken!!, matched.id, matched.componentId, matched.name)
                    }
                    JSONObject().apply {
                        put("ok", true)
                        put("device_name", st.deviceName)
                        put("power", if (st.isOn) "on" else "off")
                        st.temperatureC?.let { put("temperature_c", it) }
                        st.humidityPercent?.let { put("humidity_percent", it) }
                        st.dustText?.let { put("dust", it) }
                        st.coolingSetpoint?.let { put("cooling_setpoint", it) }
                        st.heatingSetpoint?.let { put("heating_setpoint", it) }
                        st.currentMode?.let { put("mode", it) }
                        if (st.supportedModes.isNotEmpty()) put("supported_modes", JSONArray(st.supportedModes))
                        st.fanMode?.let { put("fan", it) }
                        if (st.supportedFanModes.isNotEmpty()) put("supported_fans", JSONArray(st.supportedFanModes))
                        st.levelPercent?.let { put("level_percent", it) }
                    }.toString()
                }.getOrElse { err ->
                    JSONObject().apply {
                        put("ok", false)
                        put("error", err.message ?: "기기 상세 상태를 불러오지 못했습니다.")
                    }.toString()
                }
            }

        }
    }
}
