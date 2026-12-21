package com.home.edjooyyjunmarui.data

import android.content.Context
import android.content.SharedPreferences
import com.home.edjooyyjunmarui.routine.SmartRoutine
import com.home.edjooyyjunmarui.schedule.DeviceSchedule
import com.home.edjooyyjunmarui.smarthome.data.SavedDeviceOnState
import com.home.edjooyyjunmarui.ui.theme.MaruiThemeConfig
import com.home.edjooyyjunmarui.ui.theme.MaruiThemeId
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

data class BoundTempSensor(
    val deviceId: String,
    val componentId: String,
    val deviceName: String
)

data class SavedWeatherLocation(
    val name: String,
    val latitude: Double,
    val longitude: Double
)

class AppPreferences(context: Context) {
    private val prefs: SharedPreferences =
        context.applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    internal fun writeRoutineData(routines: List<SmartRoutine>, times: List<DeviceSchedule>, backup: Boolean = false) {
        val editor = prefs.edit()
        if (backup && !prefs.contains("before_routine_conversion")) {
            editor.putString("before_routine_conversion", JSONObject()
                .put(KEY_DEVICE_SCHEDULES, prefs.getString(KEY_DEVICE_SCHEDULES, "[]"))
                .put(KEY_SMART_ROUTINES, prefs.getString(KEY_SMART_ROUTINES, "[]")).toString())
        }
        val slots = JSONArray()
        getMonitorQuickDevices().forEach { slot ->
            val name = if (slot.deviceId.startsWith("routine:")) {
                routines.find { it.manual && it.id == slot.deviceId.removePrefix("routine:") }?.name ?: return@forEach
            } else slot.deviceName
            slots.put(JSONObject().put("deviceId", slot.deviceId).put("componentId", slot.componentId).put("deviceName", name))
        }
        editor.putString(KEY_MONITOR_QUICK_DEVICES, slots.toString())
        editor.putString(KEY_SMART_ROUTINES, JSONArray(routines.map { it.toJson() }).toString())
        editor.putString(KEY_DEVICE_SCHEDULES, JSONArray(times.map { it.toJson() }).toString())
        editor.putBoolean("routine_data_v2", true)
        check(editor.commit()) { "루틴을 저장하지 못했습니다." }
    }

    internal fun beginRemoteRequest(key: String): Boolean {
        val saved = JSONArray(prefs.getString("recent_request_ids", "[]") ?: "[]")
        val ids = (0 until saved.length()).map { saved.getString(it) }
        if (key in ids) return false
        return prefs.edit().putString("recent_request_ids", JSONArray(ids.takeLast(127) + key).toString()).commit()
    }

    internal fun needsRoutineConversion() = !prefs.getBoolean("routine_data_v2", false)

    internal fun exportBackupSettings(): JSONObject {
        val settings = JSONObject()
        val snapshot = prefs.all
        backupKeys.forEach { key ->
            val value = snapshot[key] ?: return@forEach
            settings.put(key, if (value is Set<*>) JSONArray(value.toList()) else value)
        }
        return settings
    }

    internal fun restoreBackupSettings(settings: JSONObject, nowMillis: Long) {
        val editor = prefs.edit().remove("routine_data_v2")
        backupKeys.forEach { key ->
            if (!settings.has(key)) {
                editor.remove(key)
                return@forEach
            }
            val value = settings.get(key)
            when (key) {
                in backupBooleanKeys -> editor.putBoolean(key, value as Boolean)
                in backupIntKeys -> editor.putInt(key, value as Int)
                KEY_TOGGLE_INTERVAL_MS -> {
                    require(value is Int || value is Long)
                    editor.putLong(key, (value as Number).toLong())
                }
                in backupSetKeys -> {
                    val items = value as JSONArray
                    editor.putStringSet(key, (0 until items.length()).map { items.get(it) as String }.toSet())
                }
                KEY_SMART_ROUTINES -> {
                    val routines = JSONArray(value as String)
                    val restored = JSONArray()
                    for (i in 0 until routines.length()) {
                        val routine = requireNotNull(SmartRoutine.fromJson(routines.getJSONObject(i)))
                        val startAt = routine.pendingStartMillis?.takeIf { it > nowMillis }
                        restored.put(routine.copy(pendingStartMillis = startAt).toJson())
                    }
                    editor.putString(key, restored.toString())
                }
                KEY_DEVICE_SCHEDULES -> {
                    val schedules = JSONArray(value as String)
                    val restored = JSONArray()
                    for (i in 0 until schedules.length()) {
                        val schedule = requireNotNull(DeviceSchedule.fromJson(schedules.getJSONObject(i)))
                        val expired = !schedule.isRepeating &&
                            (schedule.oneShotEpochMillis ?: 0L) <= nowMillis + 1000L
                        restored.put(schedule.copy(enabled = schedule.enabled && !expired).toJson())
                    }
                    editor.putString(key, restored.toString())
                }
                else -> editor.putString(key, value as String)
            }
        }
        check(editor.commit())
    }

    fun getThemeId(): MaruiThemeId =
        MaruiThemeId.fromId(prefs.getString(KEY_THEME_ID, MaruiThemeId.IOS_DARK.id))

    fun setThemeId(themeId: MaruiThemeId) {
        prefs.edit().putString(KEY_THEME_ID, themeId.id).apply()
    }

    fun getCustomAccentColor(): Int? {
        if (!prefs.contains(KEY_CUSTOM_ACCENT_COLOR)) return null
        return prefs.getInt(KEY_CUSTOM_ACCENT_COLOR, 0)
    }

    fun setCustomAccentColor(color: Int?) {
        MaruiThemeConfig.customAccentColor = color
        if (color == null) {
            prefs.edit().remove(KEY_CUSTOM_ACCENT_COLOR).apply()
        } else {
            prefs.edit().putInt(KEY_CUSTOM_ACCENT_COLOR, color).apply()
        }
    }

    fun getSmartThingsToken(): String? =
        prefs.getString(KEY_SMARTTHINGS_TOKEN, null)?.takeIf { it.isNotBlank() }

    fun saveSmartThingsToken(token: String) {
        prefs.edit().putString(KEY_SMARTTHINGS_TOKEN, token.trim()).apply()
    }

    fun clearSmartThingsToken() {
        prefs.edit().remove(KEY_SMARTTHINGS_TOKEN).apply()
    }

    fun getLgThinQToken(): String? =
        prefs.getString(KEY_LG_THINQ_TOKEN, null)?.takeIf { it.isNotBlank() }

    fun saveLgThinQToken(token: String) {
        prefs.edit().putString(KEY_LG_THINQ_TOKEN, token.trim()).apply()
    }

    fun clearLgThinQToken() {
        prefs.edit().remove(KEY_LG_THINQ_TOKEN).apply()
    }

    fun getToggleIntervalMs(): Long =
        prefs.getLong(KEY_TOGGLE_INTERVAL_MS, DEFAULT_TOGGLE_INTERVAL_MS)
            .coerceIn(MIN_TOGGLE_INTERVAL_MS, MAX_TOGGLE_INTERVAL_MS)

    fun setToggleIntervalMs(intervalMs: Long) {
        val clamped = intervalMs.coerceIn(MIN_TOGGLE_INTERVAL_MS, MAX_TOGGLE_INTERVAL_MS)
        prefs.edit().putLong(KEY_TOGGLE_INTERVAL_MS, clamped).apply()
    }

    fun getFavoriteIds(): Set<String> =
        prefs.getStringSet(KEY_FAVORITE_IDS, emptySet())?.toSet() ?: emptySet()

    fun saveFavoriteIds(ids: Set<String>) {
        prefs.edit().putStringSet(KEY_FAVORITE_IDS, ids.toSet()).apply()
    }

    fun getHiddenDeviceIds(): Set<String> =
        prefs.getStringSet(KEY_HIDDEN_DEVICE_IDS, emptySet())?.toSet() ?: emptySet()

    fun saveHiddenDeviceIds(ids: Set<String>) {
        prefs.edit().putStringSet(KEY_HIDDEN_DEVICE_IDS, ids.toSet()).apply()
    }

    fun getLastDeviceOnState(deviceId: String): SavedDeviceOnState? {
        val raw = prefs.getString(KEY_LAST_DEVICE_ON_STATES, null).orEmpty()
        if (raw.isBlank()) return null
        return runCatching {
            val root = JSONObject(raw)
            val obj = root.optJSONObject(deviceId) ?: return null
            SavedDeviceOnState(
                coolingSetpoint = if (obj.has("coolingSetpoint") && !obj.isNull("coolingSetpoint")) obj.optInt("coolingSetpoint") else null,
                heatingSetpoint = if (obj.has("heatingSetpoint") && !obj.isNull("heatingSetpoint")) obj.optInt("heatingSetpoint") else null,
                modeCapabilityId = obj.optString("modeCapabilityId").takeIf { it.isNotBlank() },
                modeCommandName = obj.optString("modeCommandName").takeIf { it.isNotBlank() },
                currentMode = obj.optString("currentMode").takeIf { it.isNotBlank() },
                fanCapabilityId = obj.optString("fanCapabilityId").takeIf { it.isNotBlank() },
                fanCommandName = obj.optString("fanCommandName").takeIf { it.isNotBlank() },
                fanMode = obj.optString("fanMode").takeIf { it.isNotBlank() },
                fanArgIsInt = obj.optBoolean("fanArgIsInt", false),
                levelPercent = if (obj.has("levelPercent") && !obj.isNull("levelPercent")) obj.optInt("levelPercent") else null
            ).takeIf { it.hasRestorableState }
        }.getOrNull()
    }

    fun saveLastDeviceOnState(deviceId: String, state: SavedDeviceOnState) {
        if (!state.hasRestorableState) return
        val root = runCatching {
            val raw = prefs.getString(KEY_LAST_DEVICE_ON_STATES, null).orEmpty()
            if (raw.isNotBlank()) JSONObject(raw) else JSONObject()
        }.getOrDefault(JSONObject())

        val obj = JSONObject().apply {
            state.coolingSetpoint?.let { put("coolingSetpoint", it) }
            state.heatingSetpoint?.let { put("heatingSetpoint", it) }
            state.modeCapabilityId?.let { put("modeCapabilityId", it) }
            state.modeCommandName?.let { put("modeCommandName", it) }
            state.currentMode?.let { put("currentMode", it) }
            state.fanCapabilityId?.let { put("fanCapabilityId", it) }
            state.fanCommandName?.let { put("fanCommandName", it) }
            state.fanMode?.let { put("fanMode", it) }
            put("fanArgIsInt", state.fanArgIsInt)
            state.levelPercent?.let { put("levelPercent", it) }
        }
        root.put(deviceId, obj)
        prefs.edit().putString(KEY_LAST_DEVICE_ON_STATES, root.toString()).apply()
    }

    fun getDeviceSchedules(): List<DeviceSchedule> {
        val raw = prefs.getString(KEY_DEVICE_SCHEDULES, null).orEmpty()
        if (raw.isBlank()) return emptyList()
        return runCatching {
            val arr = org.json.JSONArray(raw)
            val list = mutableListOf<DeviceSchedule>()
            for (i in 0 until arr.length()) {
                val obj = arr.optJSONObject(i) ?: continue
                DeviceSchedule.fromJson(obj)?.let { list.add(it) }
            }
            list.sortedWith(compareBy<DeviceSchedule> { !it.enabled }.thenBy { it.hour }.thenBy { it.minute })
        }.getOrDefault(emptyList())
    }

    internal fun timerHistory(): List<JSONObject> {
        val entries = JSONArray(prefs.getString("auto_off_history", "[]") ?: "[]")
        return (0 until entries.length()).map { entries.getJSONObject(it) }
    }

    internal fun saveTimerState(schedules: List<DeviceSchedule>, records: List<JSONObject>) {
        val ids = records.map { it.getString("timer_id") }.toSet()
        val history = records + timerHistory().filterNot { it.getString("timer_id") in ids }
        val before = prefs.getString(KEY_DEVICE_SCHEDULES, "[]")
        val oldHistory = prefs.getString("auto_off_history", "[]")
        check(JSONArray(before ?: "[]").length() == getDeviceSchedules().size) {
            "기존 예약을 모두 읽지 못했습니다. 저장을 중단합니다."
        }
        if (!prefs.edit().putString(KEY_DEVICE_SCHEDULES, JSONArray(schedules.map { it.toJson() }).toString())
                .putString("auto_off_history", JSONArray(history.take(100)).toString()).commit()) {
            // Android updates the in-memory map even when the disk write fails.
            prefs.edit().putString(KEY_DEVICE_SCHEDULES, before).putString("auto_off_history", oldHistory).commit()
            error("타이머를 저장하지 못했습니다.")
        }
    }

    fun saveDeviceSchedules(schedules: List<DeviceSchedule>) {
        val arr = org.json.JSONArray()
        schedules.forEach { arr.put(it.toJson()) }
        prefs.edit().putString(KEY_DEVICE_SCHEDULES, arr.toString()).apply()
    }

    fun getDeviceOrderByTab(): Map<String, List<String>> {
        val raw = prefs.getString(KEY_DEVICE_ORDER_BY_TAB, null).orEmpty()
        if (raw.isBlank()) return emptyMap()
        return runCatching {
            val root = JSONObject(raw)
            val result = mutableMapOf<String, List<String>>()
            val keys = root.keys()
            while (keys.hasNext()) {
                val tab = keys.next()
                val arr = root.optJSONArray(tab) ?: continue
                val ids = mutableListOf<String>()
                for (i in 0 until arr.length()) {
                    val id = arr.optString(i)
                    if (id.isNotBlank()) ids.add(id)
                }
                result[tab] = ids
            }
            result
        }.getOrDefault(emptyMap())
    }

    fun saveDeviceOrderForTab(tabName: String, orderedIds: List<String>) {
        val root = runCatching {
            val raw = prefs.getString(KEY_DEVICE_ORDER_BY_TAB, null).orEmpty()
            if (raw.isNotBlank()) JSONObject(raw) else JSONObject()
        }.getOrDefault(JSONObject())

        val arr = org.json.JSONArray()
        orderedIds.forEach { arr.put(it) }
        root.put(tabName, arr)
        prefs.edit().putString(KEY_DEVICE_ORDER_BY_TAB, root.toString()).apply()
    }

    fun getRoutines(): List<SmartRoutine> {
        val raw = prefs.getString(KEY_SMART_ROUTINES, null).orEmpty()
        if (raw.isBlank()) return emptyList()
        return runCatching {
            val arr = org.json.JSONArray(raw)
            val list = mutableListOf<SmartRoutine>()
            for (i in 0 until arr.length()) {
                arr.optJSONObject(i)?.let { SmartRoutine.fromJson(it) }?.let { list.add(it) }
            }
            list
        }.getOrDefault(emptyList())
    }

    fun observeSchedules(onChanged: () -> Unit) = observeKey(KEY_DEVICE_SCHEDULES, onChanged)

    fun observeRoutines(onChanged: () -> Unit) = observeKey(KEY_SMART_ROUTINES, onChanged)

    private fun observeKey(observedKey: String, onChanged: () -> Unit): () -> Unit {
        val listener = SharedPreferences.OnSharedPreferenceChangeListener { _, key ->
            if (key == observedKey) onChanged()
        }
        prefs.registerOnSharedPreferenceChangeListener(listener)
        return { prefs.unregisterOnSharedPreferenceChangeListener(listener) }
    }

    fun saveRoutines(routines: List<SmartRoutine>) {
        val arr = org.json.JSONArray()
        routines.forEach { arr.put(it.toJson()) }
        prefs.edit().putString(KEY_SMART_ROUTINES, arr.toString()).apply()
    }

    fun getCustomRoomOverrides(): Map<String, String> {
        val raw = prefs.getString(KEY_CUSTOM_ROOM_OVERRIDES, null).orEmpty()
        if (raw.isBlank()) return emptyMap()
        return runCatching {
            val obj = JSONObject(raw)
            val result = mutableMapOf<String, String>()
            val keys = obj.keys()
            while (keys.hasNext()) {
                val k = keys.next()
                val v = obj.optString(k)
                if (k.isNotBlank() && v.isNotBlank()) {
                    result[k] = v
                }
            }
            result
        }.getOrDefault(emptyMap())
    }

    fun saveCustomRoomOverrides(overrides: Map<String, String>) {
        val obj = JSONObject()
        overrides.forEach { (k, v) ->
            if (k.isNotBlank() && v.isNotBlank()) {
                obj.put(k, v)
            }
        }
        prefs.edit().putString(KEY_CUSTOM_ROOM_OVERRIDES, obj.toString()).apply()
    }

    fun getCustomRoomNames(): Set<String> =
        prefs.getStringSet(KEY_CUSTOM_ROOM_NAMES, emptySet())?.toSet() ?: emptySet()

    fun addCustomRoomName(name: String) {
        val trimmed = name.trim()
        if (trimmed.isBlank()) return
        val updated = getCustomRoomNames() + trimmed
        prefs.edit().putStringSet(KEY_CUSTOM_ROOM_NAMES, updated).apply()
    }

    fun isDemoMode(): Boolean = prefs.getBoolean(KEY_DEMO_MODE, false)

    fun setDemoMode(enabled: Boolean) {
        prefs.edit().putBoolean(KEY_DEMO_MODE, enabled).apply()
    }

    fun isMicListening(): Boolean = prefs.getBoolean(KEY_MIC_LISTENING, true)

    fun setMicListening(listening: Boolean) {
        prefs.edit().putBoolean(KEY_MIC_LISTENING, listening).apply()
    }

    fun getRoomTempSensors(): Map<String, BoundTempSensor> {
        val raw = prefs.getString(KEY_ROOM_TEMP_SENSORS, null).orEmpty()
        if (raw.isBlank()) return emptyMap()
        return runCatching {
            val root = JSONObject(raw)
            val result = mutableMapOf<String, BoundTempSensor>()
            val keys = root.keys()
            while (keys.hasNext()) {
                val roomKey = keys.next()
                val item = root.optJSONObject(roomKey) ?: continue
                val deviceId = item.optString("deviceId")
                val componentId = item.optString("componentId", "main")
                val deviceName = item.optString("deviceName")
                if (deviceId.isNotBlank() && deviceName.isNotBlank()) {
                    result[roomKey] = BoundTempSensor(deviceId, componentId, deviceName)
                }
            }
            result
        }.getOrDefault(emptyMap())
    }

    fun setRoomTempSensor(roomKey: String, sensor: BoundTempSensor?) {
        val current = getRoomTempSensors().toMutableMap()
        if (sensor == null) {
            current.remove(roomKey)
        } else {
            current[roomKey] = sensor
        }
        val root = JSONObject()
        current.forEach { (k, v) ->
            val obj = JSONObject().apply {
                put("deviceId", v.deviceId)
                put("componentId", v.componentId)
                put("deviceName", v.deviceName)
            }
            root.put(k, obj)
        }
        prefs.edit().putString(KEY_ROOM_TEMP_SENSORS, root.toString()).apply()
    }

    fun getHumiditySensor(): BoundTempSensor? {
        val raw = prefs.getString(KEY_HUMIDITY_SENSOR, null).orEmpty()
        if (raw.isBlank()) return null
        return runCatching {
            val item = JSONObject(raw)
            val deviceId = item.optString("deviceId")
            val componentId = item.optString("componentId", "main")
            val deviceName = item.optString("deviceName")
            if (deviceId.isNotBlank() && deviceName.isNotBlank()) {
                BoundTempSensor(deviceId, componentId, deviceName)
            } else null
        }.getOrNull()
    }

    fun setHumiditySensor(sensor: BoundTempSensor?) {
        if (sensor == null) {
            prefs.edit().remove(KEY_HUMIDITY_SENSOR).apply()
            return
        }
        val obj = JSONObject().apply {
            put("deviceId", sensor.deviceId)
            put("componentId", sensor.componentId)
            put("deviceName", sensor.deviceName)
        }
        prefs.edit().putString(KEY_HUMIDITY_SENSOR, obj.toString()).apply()
    }

    fun getDustSensor(): BoundTempSensor? {
        val raw = prefs.getString(KEY_DUST_SENSOR, null).orEmpty()
        if (raw.isBlank()) return null
        return runCatching {
            val item = JSONObject(raw)
            val deviceId = item.optString("deviceId")
            val componentId = item.optString("componentId", "main")
            val deviceName = item.optString("deviceName")
            if (deviceId.isNotBlank() && deviceName.isNotBlank()) {
                BoundTempSensor(deviceId, componentId, deviceName)
            } else null
        }.getOrNull()
    }

    fun setDustSensor(sensor: BoundTempSensor?) {
        if (sensor == null) {
            prefs.edit().remove(KEY_DUST_SENSOR).apply()
            return
        }
        val obj = JSONObject().apply {
            put("deviceId", sensor.deviceId)
            put("componentId", sensor.componentId)
            put("deviceName", sensor.deviceName)
        }
        prefs.edit().putString(KEY_DUST_SENSOR, obj.toString()).apply()
    }

    fun getMonitorRefreshIntervalSec(): Int =
        prefs.getInt(KEY_MONITOR_REFRESH_INTERVAL_SEC, DEFAULT_MONITOR_REFRESH_INTERVAL_SEC)
            .coerceAtLeast(0)

    fun setMonitorRefreshIntervalSec(seconds: Int) {
        prefs.edit().putInt(KEY_MONITOR_REFRESH_INTERVAL_SEC, seconds.coerceAtLeast(0)).apply()
    }

    fun getMonitorQuickDevices(): List<BoundTempSensor> {
        val raw = prefs.getString(KEY_MONITOR_QUICK_DEVICES, null).orEmpty()
        if (raw.isBlank()) return emptyList()
        return runCatching {
            val arr = org.json.JSONArray(raw)
            val result = mutableListOf<BoundTempSensor>()
            for (i in 0 until arr.length().coerceAtMost(MAX_MONITOR_QUICK_DEVICES)) {
                val obj = arr.optJSONObject(i) ?: continue
                val id = obj.optString("deviceId")
                val comp = obj.optString("componentId", "main")
                val name = obj.optString("deviceName")
                if (id.isNotBlank() && name.isNotBlank()) {
                    result.add(BoundTempSensor(id, comp, name))
                }
            }
            result
        }.getOrDefault(emptyList())
    }

    fun setMonitorQuickDevices(devices: List<BoundTempSensor>) {
        val arr = org.json.JSONArray()
        devices.take(MAX_MONITOR_QUICK_DEVICES).forEach { d ->
            arr.put(JSONObject().apply {
                put("deviceId", d.deviceId)
                put("componentId", d.componentId)
                put("deviceName", d.deviceName)
            })
        }
        prefs.edit().putString(KEY_MONITOR_QUICK_DEVICES, arr.toString()).apply()
    }

    fun getWidgetControlDevices(): Map<String, BoundTempSensor> {
        val raw = prefs.getString(KEY_WIDGET_CONTROL_DEVICES, null).orEmpty()
        if (raw.isBlank()) return emptyMap()
        return runCatching {
            val root = JSONObject(raw)
            val result = mutableMapOf<String, BoundTempSensor>()
            val keys = root.keys()
            while (keys.hasNext()) {
                val widgetKey = keys.next()
                val item = root.optJSONObject(widgetKey) ?: continue
                val deviceId = item.optString("deviceId")
                val componentId = item.optString("componentId", "main")
                val deviceName = item.optString("deviceName")
                if (deviceId.isNotBlank() && deviceName.isNotBlank()) {
                    result[widgetKey] = BoundTempSensor(deviceId, componentId, deviceName)
                }
            }
            result
        }.getOrDefault(emptyMap())
    }

    fun getWidgetControlDevice(widgetKey: String): BoundTempSensor? =
        getWidgetControlDevices()[widgetKey]

    fun setWidgetControlDevice(widgetKey: String, device: BoundTempSensor?) {
        val current = getWidgetControlDevices().toMutableMap()
        if (device == null) {
            current.remove(widgetKey)
        } else {
            current[widgetKey] = device
        }
        val root = JSONObject()
        current.forEach { (k, v) ->
            val obj = JSONObject().apply {
                put("deviceId", v.deviceId)
                put("componentId", v.componentId)
                put("deviceName", v.deviceName)
            }
            root.put(k, obj)
        }
        prefs.edit().putString(KEY_WIDGET_CONTROL_DEVICES, root.toString()).apply()
    }

    // --- Shared AI Gateway & Assistant Settings ---

    fun getAiGatewayUrl(): String =
        prefs.getString(KEY_AI_GATEWAY_URL, DEFAULT_AI_GATEWAY_URL)
            ?.trim()
            ?.trimEnd('/')
            ?.takeIf { it.isNotBlank() }
            ?: DEFAULT_AI_GATEWAY_URL

    fun setAiGatewayUrl(url: String) {
        val cleaned = url.trim().trimEnd('/')
        if (cleaned.isNotBlank()) {
            prefs.edit().putString(KEY_AI_GATEWAY_URL, cleaned).apply()
        }
    }

    fun getAiGatewayKey(): String? =
        prefs.getString(KEY_AI_GATEWAY_KEY, null)?.takeIf { it.isNotBlank() }

    fun saveAiGatewayKey(key: String) {
        prefs.edit().putString(KEY_AI_GATEWAY_KEY, key.trim()).apply()
    }

    fun clearAiGatewayKey() {
        prefs.edit().remove(KEY_AI_GATEWAY_KEY).apply()
    }

    fun getAiSessionId(channel: String): String? =
        prefs.getString("${KEY_AI_SESSION_PREFIX}$channel", null)?.takeIf { it.isNotBlank() }

    fun setAiSessionId(channel: String, sessionId: String?) {
        val key = "${KEY_AI_SESSION_PREFIX}$channel"
        if (sessionId.isNullOrBlank()) {
            prefs.edit().remove(key).apply()
        } else {
            prefs.edit().putString(key, sessionId.trim()).apply()
        }
    }

    fun getAssistantBackend(): String =
        prefs.getString(KEY_ASSISTANT_BACKEND, "antigravity")
            ?.takeIf { it.isNotBlank() }
            ?: "antigravity"

    fun setAssistantBackend(backend: String) {
        prefs.edit().putString(KEY_ASSISTANT_BACKEND, backend.trim()).apply()
    }

    fun getAssistantModel(): String? =
        prefs.getString(KEY_ASSISTANT_MODEL, null)?.takeIf { it.isNotBlank() }

    fun setAssistantModel(model: String?) {
        if (model.isNullOrBlank()) {
            prefs.edit().remove(KEY_ASSISTANT_MODEL).apply()
        } else {
            prefs.edit().putString(KEY_ASSISTANT_MODEL, model.trim()).apply()
        }
    }

    fun getAssistantReasoningEffort(): String? =
        prefs.getString(KEY_ASSISTANT_REASONING_EFFORT, null)?.takeIf { it.isNotBlank() }

    fun setAssistantReasoningEffort(effort: String?) {
        if (effort.isNullOrBlank()) {
            prefs.edit().remove(KEY_ASSISTANT_REASONING_EFFORT).apply()
        } else {
            prefs.edit().putString(KEY_ASSISTANT_REASONING_EFFORT, effort.trim()).apply()
        }
    }

    fun getServiceModelSettings(): ServiceModelSettings =
        if (prefs.contains(KEY_SERVICE_BACKEND)) {
            ServiceModelSettings(
                prefs.getString(KEY_SERVICE_BACKEND, null) ?: getAssistantBackend(),
                prefs.getString(KEY_SERVICE_MODEL, null),
                prefs.getString(KEY_SERVICE_EFFORT, null)
            )
        } else {
            ServiceModelSettings(getAssistantBackend(), getAssistantModel(), getAssistantReasoningEffort())
        }

    fun setServiceModelSettings(settings: ServiceModelSettings) {
        prefs.edit()
            .putString(KEY_SERVICE_BACKEND, settings.backend)
            .putString(KEY_SERVICE_MODEL, settings.model)
            .putString(KEY_SERVICE_EFFORT, settings.effort)
            .apply()
    }

    fun getServiceConnection(): MaruiServiceConnection? {
        val connectionId = prefs.getString(KEY_SERVICE_CONNECTION_ID, null) ?: return null
        val sessionId = prefs.getString(KEY_SERVICE_SESSION_ID, null) ?: return null
        val backend = prefs.getString(KEY_SERVICE_ACTIVE_BACKEND, null) ?: return null
        val model = prefs.getString(KEY_SERVICE_ACTIVE_MODEL, null)
        val effort = prefs.getString(KEY_SERVICE_ACTIVE_EFFORT, null)
        return MaruiServiceConnection(connectionId, sessionId, ServiceModelSettings(backend, model, effort))
    }

    fun setServiceConnection(connection: MaruiServiceConnection) {
        prefs.edit()
            .putString(KEY_SERVICE_CONNECTION_ID, connection.connectionId)
            .putString(KEY_SERVICE_SESSION_ID, connection.sessionId)
            .putString(KEY_SERVICE_ACTIVE_BACKEND, connection.settings.backend)
            .putString(KEY_SERVICE_ACTIVE_MODEL, connection.settings.model)
            .putString(KEY_SERVICE_ACTIVE_EFFORT, connection.settings.effort)
            .apply()
    }

    fun getServiceToken(): String? = prefs.getString(KEY_SERVICE_TOKEN, null)

    fun getOrCreateServiceToken(): String {
        getServiceToken()?.let { return it }
        val token = (UUID.randomUUID().toString() + UUID.randomUUID().toString()).replace("-", "")
        check(prefs.edit().putString(KEY_SERVICE_TOKEN, token).commit()) { "서비스 연결 정보를 저장하지 못했습니다." }
        return token
    }

    fun clearServiceConnection() {
        prefs.edit()
            .remove(KEY_SERVICE_TOKEN)
            .remove(KEY_SERVICE_CONNECTION_ID)
            .remove(KEY_SERVICE_SESSION_ID)
            .remove(KEY_SERVICE_ACTIVE_BACKEND)
            .remove(KEY_SERVICE_ACTIVE_MODEL)
            .remove(KEY_SERVICE_ACTIVE_EFFORT)
            .apply()
    }

    fun isAssistantTtsEnabled(): Boolean =
        prefs.getBoolean(KEY_ASSISTANT_TTS_ENABLED, true)

    fun setAssistantTtsEnabled(enabled: Boolean) {
        prefs.edit().putBoolean(KEY_ASSISTANT_TTS_ENABLED, enabled).apply()
    }

    fun getAssistantTtsVoice(): String {
        val saved = prefs.getString(KEY_ASSISTANT_TTS_VOICE, DEFAULT_TTS_VOICE)
            ?.takeIf { it.isNotBlank() }
        return if (saved == "ko-KR-SunHiNeural" || saved == "ko-KR-InJoonNeural") saved else DEFAULT_TTS_VOICE
    }

    fun setAssistantTtsVoice(voice: String) {
        prefs.edit().putString(KEY_ASSISTANT_TTS_VOICE, voice.trim()).apply()
    }

    fun getAssistantTtsRate(): String =
        prefs.getString(KEY_ASSISTANT_TTS_RATE, DEFAULT_TTS_RATE)
            ?.takeIf { it.isNotBlank() }
            ?: DEFAULT_TTS_RATE

    fun setAssistantTtsRate(rate: String) {
        prefs.edit().putString(KEY_ASSISTANT_TTS_RATE, rate.trim()).apply()
    }

    fun getAssistantMode(): String =
        prefs.getString(KEY_ASSISTANT_MODE, ASSISTANT_MODE_VOICE)
            ?.takeIf { it == ASSISTANT_MODE_VOICE || it == ASSISTANT_MODE_TEXT }
            ?: ASSISTANT_MODE_VOICE

    fun setAssistantMode(mode: String) {
        prefs.edit().putString(KEY_ASSISTANT_MODE, mode).apply()
    }

    fun getAssistantCustomPrompt(): String =
        prefs.getString(KEY_ASSISTANT_CUSTOM_PROMPT, "").orEmpty()

    fun setAssistantCustomPrompt(prompt: String) {
        prefs.edit().putString(KEY_ASSISTANT_CUSTOM_PROMPT, prompt.trim()).apply()
    }

    fun getStandbyTimeoutSec(): Int =
        prefs.getInt(KEY_STANDBY_TIMEOUT_SEC, DEFAULT_STANDBY_TIMEOUT_SEC).coerceAtLeast(0)

    fun setStandbyTimeoutSec(seconds: Int) {
        prefs.edit().putInt(KEY_STANDBY_TIMEOUT_SEC, seconds.coerceAtLeast(0)).apply()
    }

    fun getCustomWeatherLocation(): SavedWeatherLocation? {
        val raw = prefs.getString(KEY_CUSTOM_WEATHER_LOCATION, null).orEmpty()
        if (raw.isBlank()) return null
        return runCatching {
            val obj = JSONObject(raw)
            val name = obj.optString("name")
            val lat = obj.optDouble("lat", Double.NaN)
            val lon = obj.optDouble("lon", Double.NaN)
            if (name.isNotBlank() && !lat.isNaN() && !lon.isNaN()) {
                SavedWeatherLocation(name, lat, lon)
            } else null
        }.getOrNull()
    }

    fun setCustomWeatherLocation(location: SavedWeatherLocation?) {
        if (location == null) {
            prefs.edit().remove(KEY_CUSTOM_WEATHER_LOCATION).apply()
            return
        }
        val obj = JSONObject().apply {
            put("name", location.name)
            put("lat", location.latitude)
            put("lon", location.longitude)
        }
        prefs.edit().putString(KEY_CUSTOM_WEATHER_LOCATION, obj.toString()).apply()
    }

    companion object {
        private const val PREFS_NAME = "marui_prefs"
        private const val KEY_THEME_ID = "theme_id"
        private const val KEY_CUSTOM_ACCENT_COLOR = "custom_accent_color"
        private const val KEY_SMARTTHINGS_TOKEN = "smartthings_token"
        private const val KEY_LG_THINQ_TOKEN = "lg_thinq_token"
        private const val KEY_TOGGLE_INTERVAL_MS = "toggle_interval_ms"
        private const val KEY_FAVORITE_IDS = "favorite_device_ids"
        private const val KEY_HIDDEN_DEVICE_IDS = "hidden_device_ids"
        private const val KEY_LAST_DEVICE_ON_STATES = "last_device_on_states"
        private const val KEY_DEVICE_SCHEDULES = "device_schedules"
        private const val KEY_DEVICE_ORDER_BY_TAB = "device_order_by_tab"
        private const val KEY_SMART_ROUTINES = "smart_routines"
        private const val KEY_CUSTOM_ROOM_OVERRIDES = "custom_room_overrides"
        private const val KEY_CUSTOM_ROOM_NAMES = "custom_room_names"
        private const val KEY_DEMO_MODE = "demo_mode"
        private const val KEY_MIC_LISTENING = "mic_listening"
        private const val KEY_ROOM_TEMP_SENSORS = "room_temp_sensors"
        private const val KEY_HUMIDITY_SENSOR = "humidity_sensor"
        private const val KEY_DUST_SENSOR = "dust_sensor"
        private const val KEY_MONITOR_REFRESH_INTERVAL_SEC = "monitor_refresh_interval_sec"
        private const val KEY_MONITOR_QUICK_DEVICES = "monitor_quick_devices"
        private const val KEY_WIDGET_CONTROL_DEVICES = "widget_control_devices"
        private const val KEY_AI_GATEWAY_URL = "ai_gateway_url"
        private const val KEY_AI_GATEWAY_KEY = "ai_gateway_key"
        private const val KEY_AI_SESSION_PREFIX = "ai_session_"
        private const val KEY_ASSISTANT_BACKEND = "assistant_backend"
        private const val KEY_ASSISTANT_MODEL = "assistant_model"
        private const val KEY_ASSISTANT_REASONING_EFFORT = "assistant_reasoning_effort"
        private const val KEY_ASSISTANT_TTS_ENABLED = "assistant_tts_enabled"
        private const val KEY_ASSISTANT_TTS_VOICE = "assistant_tts_voice"
        private const val KEY_ASSISTANT_TTS_RATE = "assistant_tts_rate"
        private const val KEY_ASSISTANT_MODE = "assistant_mode"
        private const val KEY_SERVICE_BACKEND = "service_backend"
        private const val KEY_SERVICE_MODEL = "service_model"
        private const val KEY_SERVICE_EFFORT = "service_reasoning_effort"
        private const val KEY_SERVICE_TOKEN = "service_token"
        private const val KEY_SERVICE_CONNECTION_ID = "service_connection_id"
        private const val KEY_SERVICE_SESSION_ID = "service_session_id"
        private const val KEY_SERVICE_ACTIVE_BACKEND = "service_active_backend"
        private const val KEY_SERVICE_ACTIVE_MODEL = "service_active_model"
        private const val KEY_SERVICE_ACTIVE_EFFORT = "service_active_reasoning_effort"
        private const val KEY_ASSISTANT_CUSTOM_PROMPT = "assistant_custom_prompt"
        private const val KEY_STANDBY_TIMEOUT_SEC = "standby_timeout_sec"
        private const val KEY_CUSTOM_WEATHER_LOCATION = "custom_weather_location"

        const val DEFAULT_AI_GATEWAY_URL = "https://58.232.206.129:5447"
        const val DEFAULT_TTS_VOICE = "ko-KR-SunHiNeural"
        const val DEFAULT_TTS_RATE = "+0%"
        const val ASSISTANT_MODE_VOICE = "voice"
        const val ASSISTANT_MODE_TEXT = "text"
        const val DEFAULT_STANDBY_TIMEOUT_SEC = 60 // 1분
        const val AI_CHANNEL_ASSISTANT = "assistant"
        const val AI_CHANNEL_MONITOR = "monitor"
        const val AI_CHANNEL_SMARTHOME = "smarthome"

        private val backupBooleanKeys = setOf(KEY_DEMO_MODE, KEY_MIC_LISTENING, KEY_ASSISTANT_TTS_ENABLED)
        private val backupIntKeys = setOf(
            KEY_CUSTOM_ACCENT_COLOR, KEY_MONITOR_REFRESH_INTERVAL_SEC, KEY_STANDBY_TIMEOUT_SEC
        )
        private val backupSetKeys = setOf(KEY_FAVORITE_IDS, KEY_HIDDEN_DEVICE_IDS, KEY_CUSTOM_ROOM_NAMES)
        private val backupKeys = backupBooleanKeys + backupIntKeys + backupSetKeys + setOf(
            KEY_THEME_ID, KEY_TOGGLE_INTERVAL_MS, KEY_LAST_DEVICE_ON_STATES, KEY_DEVICE_SCHEDULES,
            KEY_DEVICE_ORDER_BY_TAB, KEY_SMART_ROUTINES, KEY_CUSTOM_ROOM_OVERRIDES, KEY_ROOM_TEMP_SENSORS,
            KEY_HUMIDITY_SENSOR, KEY_DUST_SENSOR, KEY_MONITOR_QUICK_DEVICES, KEY_WIDGET_CONTROL_DEVICES,
            KEY_AI_GATEWAY_URL, KEY_ASSISTANT_BACKEND, KEY_ASSISTANT_MODEL, KEY_ASSISTANT_REASONING_EFFORT,
            KEY_SERVICE_BACKEND, KEY_SERVICE_MODEL, KEY_SERVICE_EFFORT,
            KEY_ASSISTANT_TTS_VOICE, KEY_ASSISTANT_TTS_RATE, KEY_ASSISTANT_MODE, KEY_ASSISTANT_CUSTOM_PROMPT,
            KEY_CUSTOM_WEATHER_LOCATION, "$KEY_AI_SESSION_PREFIX$AI_CHANNEL_ASSISTANT",
            "$KEY_AI_SESSION_PREFIX$AI_CHANNEL_MONITOR", "$KEY_AI_SESSION_PREFIX$AI_CHANNEL_SMARTHOME"
        )

        const val DEFAULT_MONITOR_REFRESH_INTERVAL_SEC = 300 // 5분
        const val MAX_MONITOR_QUICK_DEVICES = 3

        const val MIN_TOGGLE_INTERVAL_MS = 500L
        const val MAX_TOGGLE_INTERVAL_MS = 3000L
        const val STEP_TOGGLE_INTERVAL_MS = 500L
        const val DEFAULT_TOGGLE_INTERVAL_MS = 1000L
    }
}
