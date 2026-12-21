package com.home.edjooyyjunmarui.smarthome.data

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.TimeUnit

class SmartThingsProvider : SmartHomeProvider {

    override val providerType: ProviderType = ProviderType.SMARTTHINGS

    private val client = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(20, TimeUnit.SECONDS)
        .writeTimeout(15, TimeUnit.SECONDS)
        .build()

    private val jsonMediaType = "application/json; charset=utf-8".toMediaType()

    override suspend fun fetchDevices(token: String): List<SmartHomeDevice> = withContext(Dispatchers.IO) {
        val rawBody = executeGet(token, "$BASE_URL/devices")
        val root = JSONObject(rawBody)
        val items = root.optJSONArray("items") ?: JSONArray()

        data class RawDevice(
            val id: String,
            val name: String,
            val locationId: String?,
            val roomId: String?,
            val componentId: String,
            val supportsSwitch: Boolean,
            val category: DeviceCategory
        )

        val rawDevices = mutableListOf<RawDevice>()
        val locationIds = mutableSetOf<String>()

        for (i in 0 until items.length()) {
            val obj = items.optJSONObject(i) ?: continue
            val deviceId = obj.optString("deviceId").takeIf { it.isNotBlank() } ?: continue
            val label = obj.optString("label").takeIf { it.isNotBlank() }
                ?: obj.optString("name").takeIf { it.isNotBlank() }
                ?: "이름 없는 기기"
            val locationId = obj.optString("locationId").takeIf { it.isNotBlank() }
            val roomId = obj.optString("roomId").takeIf { it.isNotBlank() }
            val ocfType = obj.optJSONObject("ocf")?.optString("ocfDeviceType")?.lowercase().orEmpty()

            val components = obj.optJSONArray("components") ?: JSONArray()
            var chosenComponent = "main"
            val capabilities = mutableSetOf<String>()
            val categories = mutableSetOf<String>()

            for (c in 0 until components.length()) {
                val comp = components.optJSONObject(c) ?: continue
                val compId = comp.optString("id", "main")
                val compCaps = comp.optJSONArray("capabilities") ?: JSONArray()
                val compCats = comp.optJSONArray("categories") ?: JSONArray()

                var hasSwitchHere = false
                for (k in 0 until compCaps.length()) {
                    val capId = compCaps.optJSONObject(k)?.optString("id") ?: continue
                    if (compId == "main") {
                        capabilities.add(capId)
                    }
                    if (capId == "switch") {
                        hasSwitchHere = true
                    }
                }
                if (compId == "main" || (!capabilities.contains("switch") && hasSwitchHere)) {
                    if (compId != "main") {
                        chosenComponent = compId
                        for (k in 0 until compCaps.length()) {
                            compCaps.optJSONObject(k)?.optString("id")?.let { capabilities.add(it) }
                        }
                    }
                    for (catIdx in 0 until compCats.length()) {
                        compCats.optJSONObject(catIdx)?.optString("name")?.lowercase()
                            ?.let { categories.add(it) }
                    }
                }
            }

            if (locationId != null) locationIds.add(locationId)

            val category = inferCategory(label, categories, ocfType, capabilities)
            val isRobotCleaner = category == DeviceCategory.ROBOT_VACUUM ||
                capabilities.contains("robotCleanerMovement") ||
                capabilities.contains("robotCleanerCleaningMode")
            rawDevices.add(
                RawDevice(
                    id = deviceId,
                    name = label,
                    locationId = locationId,
                    roomId = roomId,
                    componentId = chosenComponent,
                    supportsSwitch = capabilities.contains("switch") || isRobotCleaner,
                    category = category
                )
            )
        }

        // Fetch room names per location in parallel
        val roomMap = mutableMapOf<String, String>()
        coroutineScope {
            locationIds.map { locId ->
                async {
                    runCatching {
                        val roomsJson = JSONObject(executeGet(token, "$BASE_URL/locations/$locId/rooms"))
                        val roomItems = roomsJson.optJSONArray("items") ?: JSONArray()
                        val localMap = mutableMapOf<String, String>()
                        for (r in 0 until roomItems.length()) {
                            val rObj = roomItems.optJSONObject(r) ?: continue
                            val rId = rObj.optString("roomId")
                            val rName = rObj.optString("name")
                            if (rId.isNotBlank() && rName.isNotBlank()) {
                                localMap[rId] = rName
                            }
                        }
                        localMap
                    }.getOrDefault(emptyMap())
                }
            }.awaitAll().forEach { roomMap.putAll(it) }
        }

        // Fetch device statuses in parallel with bounded concurrency
        val semaphore = Semaphore(8)
        coroutineScope {
            rawDevices.map { raw ->
                async {
                    semaphore.withPermit {
                        val snapshot = runCatching {
                            queryDeviceStatusInternal(token, raw.id, raw.componentId, raw.supportsSwitch)
                        }.getOrDefault(DeviceStatusSnapshot(isOn = false, statusDetail = null))

                        val resolvedRoom = raw.roomId?.let { roomMap[it] }?.takeIf { it.isNotBlank() }
                        SmartHomeDevice(
                            id = raw.id,
                            provider = ProviderType.SMARTTHINGS,
                            name = raw.name,
                            originalRoomId = raw.roomId,
                            originalRoomName = resolvedRoom,
                            roomName = resolvedRoom ?: ROOM_OTHERS,
                            category = raw.category,
                            supportsSwitch = raw.supportsSwitch,
                            isOn = snapshot.isOn,
                            statusDetail = snapshot.statusDetail,
                            componentId = raw.componentId
                        )
                    }
                }
            }.awaitAll()
        }.sortedWith(
            compareBy<SmartHomeDevice> { it.roomName == ROOM_OTHERS }
                .thenBy { it.roomName }
                .thenBy { it.name }
        )
    }

    override suspend fun fetchDeviceStatus(
        token: String,
        device: SmartHomeDevice
    ): DeviceStatusSnapshot = withContext(Dispatchers.IO) {
        queryDeviceStatusInternal(token, device.id, device.componentId, device.supportsSwitch)
    }

    private fun queryDeviceStatusInternal(
        token: String,
        deviceId: String,
        componentId: String,
        supportsSwitch: Boolean
    ): DeviceStatusSnapshot {
        val body = executeGet(token, "$BASE_URL/devices/$deviceId/status")
        val root = JSONObject(body)
        val comp = root.optJSONObject("components")?.optJSONObject(componentId)
            ?: root.optJSONObject("components")?.optJSONObject("main")
            ?: return DeviceStatusSnapshot(isOn = false, statusDetail = null)

        val switchVal = comp.optJSONObject("switch")
            ?.optJSONObject("switch")
            ?.optString("value")
        val robotMovement = comp.optJSONObject("robotCleanerMovement")
            ?.optJSONObject("robotCleanerMovement")
            ?.takeIf { !it.isNull("value") }
            ?.optString("value")
            ?.lowercase()
        val isOn = if (!robotMovement.isNullOrBlank()) {
            robotMovement in setOf("cleaning", "after", "point", "reserve")
        } else {
            switchVal.equals("on", ignoreCase = true)
        }

        val batteryObj = comp.optJSONObject("battery")?.optJSONObject("battery")
        val batteryVal = if (batteryObj != null && !batteryObj.isNull("value")) {
            "${batteryObj.optInt("value").coerceIn(0, 100)}%"
        } else null

        val tempObj = comp.optJSONObject("temperatureMeasurement")?.optJSONObject("temperature")
        val tempVal = if (tempObj != null && !tempObj.isNull("value")) {
            "${tempObj.optDouble("value")}°C"
        } else null

        val humidityObj = comp.optJSONObject("relativeHumidityMeasurement")?.optJSONObject("humidity")
        val humidityVal = if (humidityObj != null && !humidityObj.isNull("value")) {
            "${humidityObj.optInt("value")}%"
        } else null

        val levelObj = comp.optJSONObject("switchLevel")?.optJSONObject("level")
        val levelVal = if (levelObj != null && !levelObj.isNull("value")) {
            levelObj.optInt("value").coerceIn(0, 100)
        } else null

        val fanSpeedObj = comp.optJSONObject("fanSpeed")?.optJSONObject("fanSpeed")
        val fanSpeedVal = if (fanSpeedObj != null && !fanSpeedObj.isNull("value")) {
            fanSpeedObj.optInt("value", -1).takeIf { it > 0 }
        } else null
        val fanSpeedLabel = when (fanSpeedVal) {
            1 -> "약"
            2 -> "중"
            3 -> "강"
            4 -> "최강"
            else -> fanSpeedVal?.let { "${it}단" }
        }

        val robotStatusLabel = when (robotMovement) {
            "cleaning", "after", "point", "reserve" -> "청소 중"
            "homing" -> "충전 복귀 중"
            "charging" -> "충전 중"
            "idle", "pause" -> "대기 중"
            "poweroff" -> "꺼짐"
            else -> null
        }

        val detail = when {
            robotStatusLabel != null && batteryVal != null -> "$robotStatusLabel · $batteryVal"
            robotStatusLabel != null -> robotStatusLabel
            !supportsSwitch && tempVal != null && humidityVal != null -> "$tempVal · $humidityVal"
            !supportsSwitch && tempVal != null -> tempVal
            !supportsSwitch && humidityVal != null -> "습도 $humidityVal"
            !supportsSwitch -> "상태 모니터링"
            isOn && fanSpeedLabel != null -> "켜짐 · $fanSpeedLabel"
            isOn && levelVal != null -> "켜짐 · $levelVal%"
            isOn -> "켜짐"
            else -> "꺼짐"
        }

        val reported = when {
            root.optJSONObject("components")?.optJSONObject(componentId) == null -> null
            switchVal.equals("on", true) -> true
            switchVal.equals("off", true) -> false
            else -> null
        }
        return DeviceStatusSnapshot(isOn = isOn, statusDetail = detail, reportedPower = reported)
    }

    override suspend fun setPower(
        token: String,
        device: SmartHomeDevice,
        turnOn: Boolean
    ) {
        withContext(Dispatchers.IO) {
            if (device.category == DeviceCategory.ROBOT_VACUUM) {
                val robotCmd = JSONObject().apply {
                    put("component", device.componentId)
                    put("capability", "robotCleanerMovement")
                    put("command", "setRobotCleanerMovement")
                    put("arguments", JSONArray().put(if (turnOn) "cleaning" else "homing"))
                }
                val robotPayload = JSONObject().apply {
                    put("commands", JSONArray().put(robotCmd))
                }
                val sent = runCatching {
                    executePost(token, "$BASE_URL/devices/${device.id}/commands", robotPayload.toString())
                }.isSuccess
                if (sent) return@withContext
            }

            val commandObj = JSONObject().apply {
                put("component", device.componentId)
                put("capability", "switch")
                put("command", if (turnOn) "on" else "off")
            }
            val payload = JSONObject().apply {
                put("commands", JSONArray().put(commandObj))
            }
            executePost(token, "$BASE_URL/devices/${device.id}/commands", payload.toString())
        }
    }

    private fun inferCategory(
        label: String,
        categories: Set<String>,
        ocfType: String,
        capabilities: Set<String>
    ): DeviceCategory {
        val lower = label.lowercase()
        val allCats = categories.joinToString(" ") + " " + ocfType

        return when {
            allCats.contains("airconditioner") || lower.contains("에어컨") || lower.contains("냉방") ->
                DeviceCategory.AIR_CONDITIONER
            allCats.contains("airpurifier") || lower.contains("공기청정") || lower.contains("공청") ->
                DeviceCategory.AIR_PURIFIER
            allCats.contains("fan") || allCats.contains("ventilat") || capabilities.contains("fanSpeed") ||
                listOf("환기", "전열", "선풍기", "실링팬", "erv", "ventilat").any { lower.contains(it) } ->
                DeviceCategory.VENTILATION
            allCats.contains("dehumidifier") || lower.contains("제습") ->
                DeviceCategory.DEHUMIDIFIER
            allCats.contains("robotcleaner") || allCats.contains("vacuum") ||
                capabilities.contains("robotCleanerMovement") || capabilities.contains("robotCleanerCleaningMode") ||
                lower.contains("로봇청소") || lower.contains("청소기") || lower.contains("제트봇") ->
                DeviceCategory.ROBOT_VACUUM
            allCats.contains("television") || allCats.contains("tv") || lower.contains("tv") || lower.contains("티비") ->
                DeviceCategory.TV
            allCats.contains("smartplug") || allCats.contains("outlet") || lower.contains("플러그") || lower.contains("콘센트") ->
                DeviceCategory.PLUG
            allCats.contains("light") || capabilities.contains("switchLevel") || capabilities.contains("colorControl") ||
                listOf("조명", "전등", "등", "무드등", "스탠드", "펜던트", "간접", "실링", "led", "light", "lamp", "bulb")
                    .any { lower.contains(it) } ->
                DeviceCategory.LIGHT
            allCats.contains("switch") || lower.contains("스위치") ->
                DeviceCategory.SWITCH
            !capabilities.contains("switch") || allCats.contains("sensor") || lower.contains("센서") || lower.contains("온습도") ->
                DeviceCategory.SENSOR
            else -> DeviceCategory.OTHER
        }
    }

    private fun executeGet(token: String, url: String): String {
        val request = Request.Builder()
            .url(url)
            .header("Authorization", "Bearer $token")
            .header("Accept", "application/json")
            .get()
            .build()

        client.newCall(request).execute().use { response ->
            val body = response.body?.string().orEmpty()
            if (!response.isSuccessful) {
                throw SmartHomeApiException(
                    ProviderType.SMARTTHINGS,
                    response.code,
                    parseErrorMessage(response.code, body)
                )
            }
            return body
        }
    }

    private fun executePost(token: String, url: String, jsonBody: String): String {
        val request = Request.Builder()
            .url(url)
            .header("Authorization", "Bearer $token")
            .header("Accept", "application/json")
            .post(jsonBody.toRequestBody(jsonMediaType))
            .build()

        client.newCall(request).execute().use { response ->
            val body = response.body?.string().orEmpty()
            if (!response.isSuccessful) {
                throw SmartHomeApiException(
                    ProviderType.SMARTTHINGS,
                    response.code,
                    parseErrorMessage(response.code, body)
                )
            }
            return body
        }
    }

    private fun parseErrorMessage(code: Int, body: String): String = when (code) {
        401 -> "토큰이 유효하지 않거나 만료되었습니다. 설정에서 토큰을 다시 입력해주세요."
        403 -> "접근 권한이 부족합니다. Devices, Locations 권한을 확인해주세요."
        429 -> "요청이 너무 많습니다. 설정에서 제어 인터벌을 늘려보세요."
        else -> {
            val parsed = runCatching {
                JSONObject(body).optJSONObject("error")?.optString("message")
            }.getOrNull()
            if (!parsed.isNullOrBlank()) "SmartThings 오류 ($code): $parsed"
            else "SmartThings 서버 통신 오류 ($code)"
        }
    }

    suspend fun fetchTemperatureDevices(token: String): List<TemperatureDeviceInfo> = withContext(Dispatchers.IO) {
        val rawBody = executeGet(token, "$BASE_URL/devices")
        val root = JSONObject(rawBody)
        val items = root.optJSONArray("items") ?: JSONArray()

        data class TempCandidate(
            val deviceId: String,
            val componentId: String,
            val name: String,
            val locationId: String?,
            val roomId: String?
        )

        val candidates = mutableListOf<TempCandidate>()
        val locationIds = mutableSetOf<String>()

        for (i in 0 until items.length()) {
            val obj = items.optJSONObject(i) ?: continue
            val deviceId = obj.optString("deviceId").takeIf { it.isNotBlank() } ?: continue
            val label = obj.optString("label").takeIf { it.isNotBlank() }
                ?: obj.optString("name").takeIf { it.isNotBlank() }
                ?: "이름 없는 기기"
            val locationId = obj.optString("locationId").takeIf { it.isNotBlank() }
            val roomId = obj.optString("roomId").takeIf { it.isNotBlank() }

            val components = obj.optJSONArray("components") ?: JSONArray()
            var tempComponentId: String? = null
            for (c in 0 until components.length()) {
                val comp = components.optJSONObject(c) ?: continue
                val compId = comp.optString("id", "main")
                val compCaps = comp.optJSONArray("capabilities") ?: JSONArray()
                for (k in 0 until compCaps.length()) {
                    if (compCaps.optJSONObject(k)?.optString("id") == "temperatureMeasurement") {
                        tempComponentId = compId
                        break
                    }
                }
                if (tempComponentId != null) break
            }

            if (tempComponentId != null) {
                if (locationId != null) locationIds.add(locationId)
                candidates.add(TempCandidate(deviceId, tempComponentId, label, locationId, roomId))
            }
        }

        val roomMap = mutableMapOf<String, String>()
        coroutineScope {
            locationIds.map { locId ->
                async {
                    runCatching {
                        val roomsJson = JSONObject(executeGet(token, "$BASE_URL/locations/$locId/rooms"))
                        val roomItems = roomsJson.optJSONArray("items") ?: JSONArray()
                        val localMap = mutableMapOf<String, String>()
                        for (r in 0 until roomItems.length()) {
                            val rObj = roomItems.optJSONObject(r) ?: continue
                            val rId = rObj.optString("roomId")
                            val rName = rObj.optString("name")
                            if (rId.isNotBlank() && rName.isNotBlank()) {
                                localMap[rId] = rName
                            }
                        }
                        localMap
                    }.getOrDefault(emptyMap())
                }
            }.awaitAll().forEach { roomMap.putAll(it) }
        }

        val semaphore = Semaphore(8)
        coroutineScope {
            candidates.map { c ->
                async {
                    semaphore.withPermit {
                        val tempC = runCatching {
                            queryDeviceTemperatureInternal(token, c.deviceId, c.componentId)
                        }.getOrNull()
                        TemperatureDeviceInfo(
                            deviceId = c.deviceId,
                            componentId = c.componentId,
                            name = c.name,
                            roomName = c.roomId?.let { roomMap[it] } ?: ROOM_OTHERS,
                            currentTemperatureC = tempC
                        )
                    }
                }
            }.awaitAll()
        }.sortedWith(compareBy<TemperatureDeviceInfo> { it.roomName == ROOM_OTHERS }.thenBy { it.roomName }.thenBy { it.name })
    }

    suspend fun fetchDeviceTemperature(
        token: String,
        deviceId: String,
        componentId: String
    ): Double? = withContext(Dispatchers.IO) {
        queryDeviceTemperatureInternal(token, deviceId, componentId)
    }

    private fun queryDeviceTemperatureInternal(
        token: String,
        deviceId: String,
        componentId: String
    ): Double? {
        val body = executeGet(token, "$BASE_URL/devices/$deviceId/status")
        val root = JSONObject(body)
        val comp = root.optJSONObject("components")?.optJSONObject(componentId)
            ?: root.optJSONObject("components")?.optJSONObject("main")
            ?: return null
        val tempObj = comp.optJSONObject("temperatureMeasurement")?.optJSONObject("temperature")
            ?: return null
        if (tempObj.isNull("value")) return null
        val rawVal = tempObj.optDouble("value", Double.NaN)
        if (rawVal.isNaN()) return null
        val unit = tempObj.optString("unit", "C").uppercase()
        return if (unit == "F") (rawVal - 32.0) * 5.0 / 9.0 else rawVal
    }

    suspend fun fetchHumidityDevices(token: String): List<HumidityDeviceInfo> = withContext(Dispatchers.IO) {
        val rawBody = executeGet(token, "$BASE_URL/devices")
        val root = JSONObject(rawBody)
        val items = root.optJSONArray("items") ?: JSONArray()

        data class HumidityCandidate(
            val deviceId: String,
            val componentId: String,
            val name: String,
            val locationId: String?,
            val roomId: String?
        )

        val candidates = mutableListOf<HumidityCandidate>()
        val locationIds = mutableSetOf<String>()

        for (i in 0 until items.length()) {
            val obj = items.optJSONObject(i) ?: continue
            val deviceId = obj.optString("deviceId").takeIf { it.isNotBlank() } ?: continue
            val label = obj.optString("label").takeIf { it.isNotBlank() }
                ?: obj.optString("name").takeIf { it.isNotBlank() }
                ?: "이름 없는 기기"
            val locationId = obj.optString("locationId").takeIf { it.isNotBlank() }
            val roomId = obj.optString("roomId").takeIf { it.isNotBlank() }

            val components = obj.optJSONArray("components") ?: JSONArray()
            var humidityComponentId: String? = null
            for (c in 0 until components.length()) {
                val comp = components.optJSONObject(c) ?: continue
                val compId = comp.optString("id", "main")
                val compCaps = comp.optJSONArray("capabilities") ?: JSONArray()
                for (k in 0 until compCaps.length()) {
                    if (compCaps.optJSONObject(k)?.optString("id") == "relativeHumidityMeasurement") {
                        humidityComponentId = compId
                        break
                    }
                }
                if (humidityComponentId != null) break
            }

            if (humidityComponentId != null) {
                if (locationId != null) locationIds.add(locationId)
                candidates.add(HumidityCandidate(deviceId, humidityComponentId, label, locationId, roomId))
            }
        }

        val roomMap = mutableMapOf<String, String>()
        coroutineScope {
            locationIds.map { locId ->
                async {
                    runCatching {
                        val roomsJson = JSONObject(executeGet(token, "$BASE_URL/locations/$locId/rooms"))
                        val roomItems = roomsJson.optJSONArray("items") ?: JSONArray()
                        val localMap = mutableMapOf<String, String>()
                        for (r in 0 until roomItems.length()) {
                            val rObj = roomItems.optJSONObject(r) ?: continue
                            val rId = rObj.optString("roomId")
                            val rName = rObj.optString("name")
                            if (rId.isNotBlank() && rName.isNotBlank()) {
                                localMap[rId] = rName
                            }
                        }
                        localMap
                    }.getOrDefault(emptyMap())
                }
            }.awaitAll().forEach { roomMap.putAll(it) }
        }

        val semaphore = Semaphore(8)
        coroutineScope {
            candidates.map { c ->
                async {
                    semaphore.withPermit {
                        val humidity = runCatching {
                            queryDeviceHumidityInternal(token, c.deviceId, c.componentId)
                        }.getOrNull()
                        HumidityDeviceInfo(
                            deviceId = c.deviceId,
                            componentId = c.componentId,
                            name = c.name,
                            roomName = c.roomId?.let { roomMap[it] } ?: ROOM_OTHERS,
                            currentHumidityPercent = humidity
                        )
                    }
                }
            }.awaitAll()
        }.sortedWith(compareBy<HumidityDeviceInfo> { it.roomName == ROOM_OTHERS }.thenBy { it.roomName }.thenBy { it.name })
    }

    suspend fun fetchDeviceHumidity(
        token: String,
        deviceId: String,
        componentId: String
    ): Int? = withContext(Dispatchers.IO) {
        queryDeviceHumidityInternal(token, deviceId, componentId)
    }

    private fun queryDeviceHumidityInternal(
        token: String,
        deviceId: String,
        componentId: String
    ): Int? {
        val body = executeGet(token, "$BASE_URL/devices/$deviceId/status")
        val root = JSONObject(body)
        val comp = root.optJSONObject("components")?.optJSONObject(componentId)
            ?: root.optJSONObject("components")?.optJSONObject("main")
            ?: return null
        val humObj = comp.optJSONObject("relativeHumidityMeasurement")?.optJSONObject("humidity")
            ?: return null
        if (humObj.isNull("value")) return null
        return humObj.optInt("value").coerceIn(0, 100)
    }

    suspend fun fetchDustDevices(token: String): List<DustDeviceInfo> = withContext(Dispatchers.IO) {
        val rawBody = executeGet(token, "$BASE_URL/devices")
        val root = JSONObject(rawBody)
        val items = root.optJSONArray("items") ?: JSONArray()

        data class DustCandidate(
            val deviceId: String,
            val componentId: String,
            val name: String,
            val locationId: String?,
            val roomId: String?
        )

        val dustCapabilities = setOf("dustSensor", "fineDustSensor", "veryFineDustSensor")
        val candidates = mutableListOf<DustCandidate>()
        val locationIds = mutableSetOf<String>()

        for (i in 0 until items.length()) {
            val obj = items.optJSONObject(i) ?: continue
            val deviceId = obj.optString("deviceId").takeIf { it.isNotBlank() } ?: continue
            val label = obj.optString("label").takeIf { it.isNotBlank() }
                ?: obj.optString("name").takeIf { it.isNotBlank() }
                ?: "이름 없는 기기"
            val locationId = obj.optString("locationId").takeIf { it.isNotBlank() }
            val roomId = obj.optString("roomId").takeIf { it.isNotBlank() }

            val components = obj.optJSONArray("components") ?: JSONArray()
            var dustComponentId: String? = null
            for (c in 0 until components.length()) {
                val comp = components.optJSONObject(c) ?: continue
                val compId = comp.optString("id", "main")
                val compCaps = comp.optJSONArray("capabilities") ?: JSONArray()
                for (k in 0 until compCaps.length()) {
                    val capId = compCaps.optJSONObject(k)?.optString("id")
                    if (capId in dustCapabilities) {
                        dustComponentId = compId
                        break
                    }
                }
                if (dustComponentId != null) break
            }

            if (dustComponentId != null) {
                if (locationId != null) locationIds.add(locationId)
                candidates.add(DustCandidate(deviceId, dustComponentId, label, locationId, roomId))
            }
        }

        val roomMap = mutableMapOf<String, String>()
        coroutineScope {
            locationIds.map { locId ->
                async {
                    runCatching {
                        val roomsJson = JSONObject(executeGet(token, "$BASE_URL/locations/$locId/rooms"))
                        val roomItems = roomsJson.optJSONArray("items") ?: JSONArray()
                        val localMap = mutableMapOf<String, String>()
                        for (r in 0 until roomItems.length()) {
                            val rObj = roomItems.optJSONObject(r) ?: continue
                            val rId = rObj.optString("roomId")
                            val rName = rObj.optString("name")
                            if (rId.isNotBlank() && rName.isNotBlank()) {
                                localMap[rId] = rName
                            }
                        }
                        localMap
                    }.getOrDefault(emptyMap())
                }
            }.awaitAll().forEach { roomMap.putAll(it) }
        }

        val semaphore = Semaphore(8)
        coroutineScope {
            candidates.map { c ->
                async {
                    semaphore.withPermit {
                        val dustText = runCatching {
                            queryDeviceDustInternal(token, c.deviceId, c.componentId)
                        }.getOrNull()
                        DustDeviceInfo(
                            deviceId = c.deviceId,
                            componentId = c.componentId,
                            name = c.name,
                            roomName = c.roomId?.let { roomMap[it] } ?: ROOM_OTHERS,
                            currentDustText = dustText
                        )
                    }
                }
            }.awaitAll()
        }.sortedWith(compareBy<DustDeviceInfo> { it.roomName == ROOM_OTHERS }.thenBy { it.roomName }.thenBy { it.name })
    }

    suspend fun fetchDeviceDust(
        token: String,
        deviceId: String,
        componentId: String
    ): String? = withContext(Dispatchers.IO) {
        queryDeviceDustInternal(token, deviceId, componentId)
    }

    private fun queryDeviceDustInternal(
        token: String,
        deviceId: String,
        componentId: String
    ): String? {
        val body = executeGet(token, "$BASE_URL/devices/$deviceId/status")
        val root = JSONObject(body)
        val comp = root.optJSONObject("components")?.optJSONObject(componentId)
            ?: root.optJSONObject("components")?.optJSONObject("main")
            ?: return null

        // Prefer PM2.5 (fineDustLevel), then PM10 (dustLevel), then PM1.0 (veryFineDustLevel)
        val fineObj = comp.optJSONObject("fineDustSensor")?.optJSONObject("fineDustLevel")
            ?: comp.optJSONObject("dustSensor")?.optJSONObject("fineDustLevel")
        if (fineObj != null && !fineObj.isNull("value")) {
            val pm25 = fineObj.optInt("value", -1)
            if (pm25 >= 0) {
                val grade = when {
                    pm25 <= 15 -> "좋음"
                    pm25 <= 35 -> "보통"
                    pm25 <= 75 -> "나쁨"
                    else -> "매우나쁨"
                }
                return "$grade ($pm25)"
            }
        }

        val dustObj = comp.optJSONObject("dustSensor")?.optJSONObject("dustLevel")
        if (dustObj != null && !dustObj.isNull("value")) {
            val pm10 = dustObj.optInt("value", -1)
            if (pm10 >= 0) {
                val grade = when {
                    pm10 <= 30 -> "좋음"
                    pm10 <= 80 -> "보통"
                    pm10 <= 150 -> "나쁨"
                    else -> "매우나쁨"
                }
                return "$grade ($pm10)"
            }
        }

        val veryFineObj = comp.optJSONObject("veryFineDustSensor")?.optJSONObject("veryFineDustLevel")
        if (veryFineObj != null && !veryFineObj.isNull("value")) {
            val pm1 = veryFineObj.optInt("value", -1)
            if (pm1 >= 0) {
                val grade = when {
                    pm1 <= 15 -> "좋음"
                    pm1 <= 35 -> "보통"
                    pm1 <= 75 -> "나쁨"
                    else -> "매우나쁨"
                }
                return "$grade ($pm1)"
            }
        }

        return null
    }

    suspend fun fetchControllableDevicesPartitioned(
        token: String,
        requiredCapabilities: Set<String>
    ): Pair<List<SmartHomeDevice>, List<SmartHomeDevice>> = withContext(Dispatchers.IO) {
        val rawBody = executeGet(token, "$BASE_URL/devices")
        val root = JSONObject(rawBody)
        val items = root.optJSONArray("items") ?: JSONArray()

        // Use the exact same capability-matching rule as source device pickers
        val matchedIds = mutableSetOf<String>()
        for (i in 0 until items.length()) {
            val obj = items.optJSONObject(i) ?: continue
            val deviceId = obj.optString("deviceId").takeIf { it.isNotBlank() } ?: continue
            val components = obj.optJSONArray("components") ?: JSONArray()
            var hasRequired = false
            for (c in 0 until components.length()) {
                val comp = components.optJSONObject(c) ?: continue
                val caps = comp.optJSONArray("capabilities") ?: JSONArray()
                for (k in 0 until caps.length()) {
                    val capId = caps.optJSONObject(k)?.optString("id") ?: continue
                    if (capId in requiredCapabilities) {
                        hasRequired = true
                        break
                    }
                }
                if (hasRequired) break
            }
            if (hasRequired) {
                matchedIds.add(deviceId)
            }
        }

        val allDevices = fetchDevices(token)
        val matched = allDevices.filter { it.id in matchedIds }
        val allControllable = allDevices.filter { it.supportsSwitch || it.id in matchedIds }
        Pair(matched, allControllable)
    }

    suspend fun fetchControllableDevices(token: String): List<SmartHomeDevice> {
        return fetchDevices(token).filter { it.supportsSwitch }
    }

    suspend fun fetchDeviceControlState(
        token: String,
        deviceId: String,
        componentId: String,
        fallbackName: String
    ): DeviceControlState = withContext(Dispatchers.IO) {
        val deviceBody = executeGet(token, "$BASE_URL/devices/$deviceId")
        val statusBody = executeGet(token, "$BASE_URL/devices/$deviceId/status")

        val devRoot = JSONObject(deviceBody)
        val deviceName = devRoot.optString("label").takeIf { it.isNotBlank() }
            ?: devRoot.optString("name").takeIf { it.isNotBlank() }
            ?: fallbackName

        val capabilities = mutableSetOf<String>()
        val components = devRoot.optJSONArray("components") ?: JSONArray()
        for (c in 0 until components.length()) {
            val comp = components.optJSONObject(c) ?: continue
            val compId = comp.optString("id", "main")
            if (compId == componentId || (componentId == "main" && c == 0)) {
                val caps = comp.optJSONArray("capabilities") ?: JSONArray()
                for (k in 0 until caps.length()) {
                    caps.optJSONObject(k)?.optString("id")?.let { capabilities.add(it) }
                }
            }
        }

        val statusRoot = JSONObject(statusBody)
        val compStatus = statusRoot.optJSONObject("components")?.optJSONObject(componentId)
            ?: statusRoot.optJSONObject("components")?.optJSONObject("main")
            ?: JSONObject()

        val supportsSwitch = "switch" in capabilities
        val isOn = compStatus.optJSONObject("switch")
            ?.optJSONObject("switch")
            ?.optString("value")
            .equals("on", ignoreCase = true)

        val supportsCooling = "thermostatCoolingSetpoint" in capabilities
        val coolingSetpoint = compStatus.optJSONObject("thermostatCoolingSetpoint")
            ?.optJSONObject("coolingSetpoint")
            ?.takeIf { !it.isNull("value") }
            ?.optDouble("value", Double.NaN)
            ?.takeIf { !it.isNaN() }
            ?.toInt()

        val supportsHeating = "thermostatHeatingSetpoint" in capabilities
        val heatingSetpoint = compStatus.optJSONObject("thermostatHeatingSetpoint")
            ?.optJSONObject("heatingSetpoint")
            ?.takeIf { !it.isNull("value") }
            ?.optDouble("value", Double.NaN)
            ?.takeIf { !it.isNaN() }
            ?.toInt()

        // Operating mode: airConditionerMode, thermostatMode, robotCleanerMovement, robotCleanerCleaningMode, or mode
        val (modeCapId, modeCmdName, currentMode, supportedModes) = when {
            "robotCleanerMovement" in capabilities -> {
                val obj = compStatus.optJSONObject("robotCleanerMovement")
                val cur = obj?.optJSONObject("robotCleanerMovement")
                    ?.takeIf { !it.isNull("value") }
                    ?.optString("value")
                    ?.takeIf { it.isNotBlank() }
                Quad("robotCleanerMovement", "setRobotCleanerMovement", cur, listOf("cleaning", "idle", "homing"))
            }
            "robotCleanerCleaningMode" in capabilities -> {
                val obj = compStatus.optJSONObject("robotCleanerCleaningMode")
                val cur = obj?.optJSONObject("robotCleanerCleaningMode")
                    ?.takeIf { !it.isNull("value") }
                    ?.optString("value")
                    ?.takeIf { it.isNotBlank() }
                Quad("robotCleanerCleaningMode", "setRobotCleanerCleaningMode", cur, listOf("auto", "part", "repeat", "stop"))
            }
            "airConditionerMode" in capabilities -> {
                val obj = compStatus.optJSONObject("airConditionerMode")
                val cur = obj?.optJSONObject("airConditionerMode")
                    ?.takeIf { !it.isNull("value") }
                    ?.optString("value")
                    ?.takeIf { it.isNotBlank() }
                val list = parseStringArray(obj?.optJSONObject("supportedAcModes")?.optJSONArray("value"))
                    .ifEmpty { listOf("auto", "cool", "dry", "wind") }
                Quad("airConditionerMode", "setAirConditionerMode", cur, list)
            }
            "thermostatMode" in capabilities -> {
                val obj = compStatus.optJSONObject("thermostatMode")
                val cur = obj?.optJSONObject("thermostatMode")
                    ?.takeIf { !it.isNull("value") }
                    ?.optString("value")
                    ?.takeIf { it.isNotBlank() }
                val list = parseStringArray(obj?.optJSONObject("supportedThermostatModes")?.optJSONArray("value"))
                    .ifEmpty { listOf("heat", "off") }
                Quad("thermostatMode", "setThermostatMode", cur, list)
            }
            "mode" in capabilities -> {
                val obj = compStatus.optJSONObject("mode")
                val cur = obj?.optJSONObject("mode")
                    ?.takeIf { !it.isNull("value") }
                    ?.optString("value")
                    ?.takeIf { it.isNotBlank() }
                val list = parseStringArray(obj?.optJSONObject("supportedModes")?.optJSONArray("value"))
                if (list.isNotEmpty()) Quad("mode", "setMode", cur, list)
                else Quad<String?, String?, String?, List<String>>(null, null, null, emptyList())
            }
            else -> Quad<String?, String?, String?, List<String>>(null, null, null, emptyList())
        }

        // Fan mode / speed: airConditionerFanMode, airPurifierFanMode, fanSpeed (ventilation/fans), thermostatFanMode, or switchLevel on fans
        val lowerDeviceName = deviceName.lowercase()
        val isFanLikeName = listOf("환기", "선풍기", "실링팬", "에어", "팬", "fan", "ventilat", "erv")
            .any { lowerDeviceName.contains(it) }

        var fanArgIsInt = false
        val (fanCapId, fanCmdName, fanMode, supportedFanModes) = when {
            "robotCleanerTurboMode" in capabilities -> {
                val obj = compStatus.optJSONObject("robotCleanerTurboMode")
                val cur = obj?.optJSONObject("robotCleanerTurboMode")
                    ?.takeIf { !it.isNull("value") }
                    ?.optString("value")
                Quad("robotCleanerTurboMode", "setRobotCleanerTurboMode", cur, listOf("silence", "off", "on"))
            }
            "airConditionerFanMode" in capabilities -> {
                val obj = compStatus.optJSONObject("airConditionerFanMode")
                val cur = obj?.optJSONObject("fanMode")?.takeIf { !it.isNull("value") }?.optString("value")
                val list = parseStringArray(obj?.optJSONObject("supportedAcFanModes")?.optJSONArray("value"))
                    .ifEmpty { listOf("auto", "low", "medium", "high", "turbo") }
                Quad("airConditionerFanMode", "setFanMode", cur, list)
            }
            "airPurifierFanMode" in capabilities -> {
                val obj = compStatus.optJSONObject("airPurifierFanMode")
                val cur = obj?.optJSONObject("airPurifierFanMode")?.takeIf { !it.isNull("value") }?.optString("value")
                val list = parseStringArray(obj?.optJSONObject("supportedAirPurifierFanModes")?.optJSONArray("value"))
                    .ifEmpty { listOf("auto", "low", "medium", "high", "sleep") }
                Quad("airPurifierFanMode", "setAirPurifierFanMode", cur, list)
            }
            "fanSpeed" in capabilities -> {
                fanArgIsInt = true
                val obj = compStatus.optJSONObject("fanSpeed")
                val curInt = obj?.optJSONObject("fanSpeed")
                    ?.takeIf { !it.isNull("value") }
                    ?.optInt("value", -1)
                    ?.takeIf { it >= 0 }
                val supportedFromApi = parseStringArray(obj?.optJSONObject("supportedFanSpeeds")?.optJSONArray("value"))
                val list = supportedFromApi.ifEmpty {
                    when {
                        curInt != null && curInt >= 4 ->
                            if (supportsSwitch) listOf("1", "2", "3", "4") else listOf("0", "1", "2", "3", "4")
                        !supportsSwitch -> listOf("0", "1", "2", "3")
                        else -> listOf("1", "2", "3")
                    }
                }
                Quad("fanSpeed", "setFanSpeed", curInt?.toString(), list)
            }
            "thermostatFanMode" in capabilities -> {
                val obj = compStatus.optJSONObject("thermostatFanMode")
                val cur = obj?.optJSONObject("thermostatFanMode")?.takeIf { !it.isNull("value") }?.optString("value")
                val list = parseStringArray(obj?.optJSONObject("supportedThermostatFanModes")?.optJSONArray("value"))
                    .ifEmpty { listOf("auto", "on", "circulate") }
                Quad("thermostatFanMode", "setThermostatFanMode", cur, list)
            }
            "switchLevel" in capabilities && isFanLikeName -> {
                fanArgIsInt = true
                val obj = compStatus.optJSONObject("switchLevel")
                val curLevel = obj?.optJSONObject("level")
                    ?.takeIf { !it.isNull("value") }
                    ?.optInt("value", -1)
                    ?.takeIf { it in 0..100 }
                val mappedCur = when {
                    curLevel == null || curLevel == 0 -> null
                    curLevel <= 40 -> "33"
                    curLevel <= 75 -> "66"
                    else -> "100"
                }
                Quad("switchLevel", "setLevel", mappedCur, listOf("33", "66", "100"))
            }
            else -> Quad<String?, String?, String?, List<String>>(null, null, null, emptyList())
        }

        val levelPercent = if ("switchLevel" in capabilities && fanCapId != "switchLevel") {
            compStatus.optJSONObject("switchLevel")
                ?.optJSONObject("level")
                ?.takeIf { !it.isNull("value") }
                ?.optInt("value", -1)
                ?.takeIf { it in 1..100 }
        } else null

        // Readings
        val tempObj = compStatus.optJSONObject("temperatureMeasurement")?.optJSONObject("temperature")
        val tempC = if (tempObj != null && !tempObj.isNull("value")) {
            val raw = tempObj.optDouble("value", Double.NaN)
            if (raw.isNaN()) null
            else if (tempObj.optString("unit", "C").equals("F", true)) (raw - 32.0) * 5.0 / 9.0 else raw
        } else null

        val humObj = compStatus.optJSONObject("relativeHumidityMeasurement")?.optJSONObject("humidity")
        val humidity = if (humObj != null && !humObj.isNull("value")) humObj.optInt("value").coerceIn(0, 100) else null

        val dustText = parseDustFromComponent(compStatus)

        val batObj = compStatus.optJSONObject("battery")?.optJSONObject("battery")
        val battery = if (batObj != null && !batObj.isNull("value")) batObj.optInt("value").coerceIn(0, 100) else null

        DeviceControlState(
            deviceId = deviceId,
            componentId = componentId,
            deviceName = deviceName,
            supportsSwitch = supportsSwitch,
            isOn = isOn,
            supportsCoolingSetpoint = supportsCooling,
            coolingSetpoint = coolingSetpoint,
            supportsHeatingSetpoint = supportsHeating,
            heatingSetpoint = heatingSetpoint,
            modeCapabilityId = modeCapId,
            modeCommandName = modeCmdName,
            currentMode = currentMode,
            supportedModes = supportedModes,
            fanCapabilityId = fanCapId,
            fanCommandName = fanCmdName,
            fanMode = fanMode,
            supportedFanModes = supportedFanModes,
            fanArgIsInt = fanArgIsInt,
            levelPercent = levelPercent,
            temperatureC = tempC,
            humidityPercent = humidity,
            dustText = dustText,
            batteryPercent = battery
        )
    }

    suspend fun sendDeviceCommand(
        token: String,
        deviceId: String,
        componentId: String,
        capability: String,
        command: String,
        arguments: List<Any> = emptyList()
    ) {
        withContext(Dispatchers.IO) {
            val commandObj = JSONObject().apply {
                put("component", componentId)
                put("capability", capability)
                put("command", command)
                if (arguments.isNotEmpty()) {
                    val arr = JSONArray()
                    arguments.forEach { arr.put(it) }
                    put("arguments", arr)
                }
            }
            val payload = JSONObject().apply {
                put("commands", JSONArray().put(commandObj))
            }
            executePost(token, "$BASE_URL/devices/$deviceId/commands", payload.toString())
        }
    }

    suspend fun restoreSavedOnState(
        token: String,
        deviceId: String,
        componentId: String,
        saved: SavedDeviceOnState
    ) {
        if (!saved.hasRestorableState) return
        delay(350L)
        if (!saved.modeCapabilityId.isNullOrBlank() &&
            !saved.modeCommandName.isNullOrBlank() &&
            !saved.currentMode.isNullOrBlank() &&
            !saved.currentMode.equals("off", ignoreCase = true)
        ) {
            runCatching {
                sendDeviceCommand(
                    token = token,
                    deviceId = deviceId,
                    componentId = componentId,
                    capability = saved.modeCapabilityId,
                    command = saved.modeCommandName,
                    arguments = listOf(saved.currentMode)
                )
            }
        }
        if (saved.coolingSetpoint != null) {
            runCatching {
                sendDeviceCommand(
                    token = token,
                    deviceId = deviceId,
                    componentId = componentId,
                    capability = "thermostatCoolingSetpoint",
                    command = "setCoolingSetpoint",
                    arguments = listOf(saved.coolingSetpoint)
                )
            }
        }
        if (saved.heatingSetpoint != null) {
            runCatching {
                sendDeviceCommand(
                    token = token,
                    deviceId = deviceId,
                    componentId = componentId,
                    capability = "thermostatHeatingSetpoint",
                    command = "setHeatingSetpoint",
                    arguments = listOf(saved.heatingSetpoint)
                )
            }
        }
        if (!saved.fanCapabilityId.isNullOrBlank() &&
            !saved.fanCommandName.isNullOrBlank() &&
            !saved.fanMode.isNullOrBlank() &&
            saved.fanMode != "0" &&
            !saved.fanMode.equals("off", ignoreCase = true)
        ) {
            val argVal: Any = if (saved.fanArgIsInt) (saved.fanMode.toIntOrNull() ?: saved.fanMode) else saved.fanMode
            runCatching {
                sendDeviceCommand(
                    token = token,
                    deviceId = deviceId,
                    componentId = componentId,
                    capability = saved.fanCapabilityId,
                    command = saved.fanCommandName,
                    arguments = listOf(argVal)
                )
            }
        }
        if (saved.levelPercent != null && saved.levelPercent in 1..100) {
            runCatching {
                sendDeviceCommand(
                    token = token,
                    deviceId = deviceId,
                    componentId = componentId,
                    capability = "switchLevel",
                    command = "setLevel",
                    arguments = listOf(saved.levelPercent)
                )
            }
        }
    }

    private data class Quad<A, B, C, D>(val first: A, val second: B, val third: C, val fourth: D)

    private fun parseStringArray(arr: JSONArray?): List<String> {
        if (arr == null) return emptyList()
        val list = mutableListOf<String>()
        for (i in 0 until arr.length()) {
            val v = arr.optString(i)
            if (v.isNotBlank()) list.add(v)
        }
        return list
    }

    private fun parseDustFromComponent(comp: JSONObject): String? {
        val fineObj = comp.optJSONObject("fineDustSensor")?.optJSONObject("fineDustLevel")
            ?: comp.optJSONObject("dustSensor")?.optJSONObject("fineDustLevel")
        if (fineObj != null && !fineObj.isNull("value")) {
            val pm25 = fineObj.optInt("value", -1)
            if (pm25 >= 0) {
                val grade = when {
                    pm25 <= 15 -> "좋음"
                    pm25 <= 35 -> "보통"
                    pm25 <= 75 -> "나쁨"
                    else -> "매우나쁨"
                }
                return "$grade ($pm25)"
            }
        }
        val dustObj = comp.optJSONObject("dustSensor")?.optJSONObject("dustLevel")
        if (dustObj != null && !dustObj.isNull("value")) {
            val pm10 = dustObj.optInt("value", -1)
            if (pm10 >= 0) {
                val grade = when {
                    pm10 <= 30 -> "좋음"
                    pm10 <= 80 -> "보통"
                    pm10 <= 150 -> "나쁨"
                    else -> "매우나쁨"
                }
                return "$grade ($pm10)"
            }
        }
        return null
    }

    companion object {
        private const val BASE_URL = "https://api.smartthings.com/v1"

        fun demoControlState(deviceId: String, name: String): DeviceControlState = when {
            name.contains("에어컨") -> DeviceControlState(
                deviceId = deviceId,
                componentId = "main",
                deviceName = name,
                supportsSwitch = true,
                isOn = true,
                supportsCoolingSetpoint = true,
                coolingSetpoint = 24,
                modeCapabilityId = "airConditionerMode",
                modeCommandName = "setAirConditionerMode",
                currentMode = "cool",
                supportedModes = listOf("auto", "cool", "dry", "wind"),
                fanCapabilityId = "airConditionerFanMode",
                fanCommandName = "setFanMode",
                fanMode = "auto",
                supportedFanModes = listOf("auto", "low", "medium", "high", "turbo"),
                temperatureC = 23.5,
                humidityPercent = 48
            )
            name.contains("공기청정") -> DeviceControlState(
                deviceId = deviceId,
                componentId = "main",
                deviceName = name,
                supportsSwitch = true,
                isOn = true,
                fanCapabilityId = "airPurifierFanMode",
                fanCommandName = "setAirPurifierFanMode",
                fanMode = "auto",
                supportedFanModes = listOf("auto", "low", "medium", "high", "sleep"),
                temperatureC = 24.2,
                dustText = "좋음 (11)"
            )
            name.contains("환기") -> DeviceControlState(
                deviceId = deviceId,
                componentId = "main",
                deviceName = name,
                supportsSwitch = true,
                isOn = true,
                fanCapabilityId = "fanSpeed",
                fanCommandName = "setFanSpeed",
                fanMode = "2",
                supportedFanModes = listOf("1", "2", "3"),
                fanArgIsInt = true
            )
            name.contains("제습") -> DeviceControlState(
                deviceId = deviceId,
                componentId = "main",
                deviceName = name,
                supportsSwitch = true,
                isOn = false,
                humidityPercent = 51
            )
            else -> DeviceControlState(
                deviceId = deviceId,
                componentId = "main",
                deviceName = name,
                supportsSwitch = false,
                temperatureC = 22.8,
                humidityPercent = 46,
                batteryPercent = 87
            )
        }

        fun demoTemperatureDevices(): List<TemperatureDeviceInfo> = listOf(
            TemperatureDeviceInfo("demo-temp-1", "main", "거실 에어컨", "거실", 23.5),
            TemperatureDeviceInfo("demo-temp-2", "main", "침실 온습도 센서", "침실", 22.8),
            TemperatureDeviceInfo("demo-temp-3", "main", "컴퓨터방 공기청정기", "컴퓨터방", 24.2),
            TemperatureDeviceInfo("demo-temp-4", "main", "게스트룸 온습도 센서", "게스트룸", 21.6),
            TemperatureDeviceInfo("demo-temp-5", "main", "현관 센서", ROOM_OTHERS, 19.4)
        )

        fun demoHumidityDevices(): List<HumidityDeviceInfo> = listOf(
            HumidityDeviceInfo("demo-hum-1", "main", "거실 온습도 센서", "거실", 46),
            HumidityDeviceInfo("demo-hum-2", "main", "안방 제습기", "안방", 51),
            HumidityDeviceInfo("demo-hum-3", "main", "침실 온습도 센서", "침실", 48)
        )

        fun demoDustDevices(): List<DustDeviceInfo> = listOf(
            DustDeviceInfo("demo-dust-1", "main", "거실 공기청정기", "거실", "좋음 (11)"),
            DustDeviceInfo("demo-dust-2", "main", "컴퓨터방 공기청정기", "컴퓨터방", "보통 (22)"),
            DustDeviceInfo("demo-dust-3", "main", "침실 공기질 모니터", "침실", "좋음 (9)")
        )

        fun demoDevices(): List<SmartHomeDevice> = listOf(
            SmartHomeDevice("demo-1", ProviderType.SMARTTHINGS, "거실 조명", "r1", "거실", "거실", DeviceCategory.LIGHT, true, true, "켜짐"),
            SmartHomeDevice("demo-2", ProviderType.SMARTTHINGS, "안방 조명", "r2", "안방", "안방", DeviceCategory.LIGHT, true, false, "꺼짐"),
            SmartHomeDevice("demo-3", ProviderType.SMARTTHINGS, "거실 에어컨", "r1", "거실", "거실", DeviceCategory.AIR_CONDITIONER, true, true, "켜짐"),
            SmartHomeDevice("demo-4", ProviderType.SMARTTHINGS, "공기청정기", "r1", "거실", "거실", DeviceCategory.AIR_PURIFIER, true, true, "켜짐"),
            SmartHomeDevice("demo-5", ProviderType.SMARTTHINGS, "안방 제습기", "r2", "안방", "안방", DeviceCategory.DEHUMIDIFIER, true, false, "꺼짐"),
            SmartHomeDevice("demo-6", ProviderType.SMARTTHINGS, "로봇청소기", "r1", "거실", "거실", DeviceCategory.ROBOT_VACUUM, true, false, "꺼짐"),
            SmartHomeDevice("demo-7", ProviderType.SMARTTHINGS, "식탁 펜던트", "r3", "주방", "주방", DeviceCategory.LIGHT, true, false, "꺼짐"),
            SmartHomeDevice("demo-8", ProviderType.SMARTTHINGS, "현관 스마트플러그", null, null, ROOM_OTHERS, DeviceCategory.PLUG, true, true, "켜짐"),
            SmartHomeDevice("demo-9", ProviderType.SMARTTHINGS, "온습도 센서", null, null, ROOM_OTHERS, DeviceCategory.SENSOR, false, false, "23.5°C · 48%")
        )
    }
}
