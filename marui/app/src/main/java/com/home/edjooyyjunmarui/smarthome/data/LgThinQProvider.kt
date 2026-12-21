package com.home.edjooyyjunmarui.smarthome.data

import android.util.Base64
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID
import java.util.concurrent.TimeUnit

/**
 * LG ThinQ Connect Open API (PAT) provider.
 * Base URL (KR): https://api-kic.lgthinq.com
 */
class LgThinQProvider : SmartHomeProvider {

    override val providerType: ProviderType = ProviderType.LG_THINQ

    private val client = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(20, TimeUnit.SECONDS)
        .writeTimeout(15, TimeUnit.SECONDS)
        .build()

    private val jsonMediaType = "application/json; charset=utf-8".toMediaType()

    override suspend fun fetchDevices(token: String): List<SmartHomeDevice> = withContext(Dispatchers.IO) {
        val rawBody = executeGet(token, "$BASE_URL/devices")
        val root = JSONObject(rawBody)
        val items = root.optJSONArray("response") ?: JSONArray()

        data class RawThinQDevice(
            val deviceId: String,
            val alias: String,
            val deviceType: String,
            val category: DeviceCategory
        )

        val candidates = mutableListOf<RawThinQDevice>()
        for (i in 0 until items.length()) {
            val obj = items.optJSONObject(i) ?: continue
            val deviceId = obj.optString("deviceId").takeIf { it.isNotBlank() } ?: continue
            val info = obj.optJSONObject("deviceInfo") ?: JSONObject()
            val alias = info.optString("alias").takeIf { it.isNotBlank() }
                ?: info.optString("modelName").takeIf { it.isNotBlank() }
                ?: "LG ThinQ 기기"
            val deviceType = info.optString("deviceType").uppercase()
            val category = inferCategory(deviceType, alias)
            candidates.add(RawThinQDevice(deviceId, alias, deviceType, category))
        }

        val semaphore = Semaphore(6)
        coroutineScope {
            candidates.map { raw ->
                async {
                    semaphore.withPermit {
                        val stateInfo = runCatching {
                            queryStateInternal(token, raw.deviceId, defaultOperationKeyFor(raw.deviceType))
                        }.getOrDefault(
                            ThinQStateResult(
                                isOn = false,
                                statusDetail = "꺼짐",
                                operationKey = defaultOperationKeyFor(raw.deviceType),
                                supportsPower = defaultOperationKeyFor(raw.deviceType) != null
                            )
                        )

                        SmartHomeDevice(
                            id = raw.deviceId,
                            provider = ProviderType.LG_THINQ,
                            name = raw.alias,
                            originalRoomId = null,
                            originalRoomName = null,
                            roomName = ROOM_OTHERS,
                            category = raw.category,
                            supportsSwitch = stateInfo.supportsPower,
                            isOn = stateInfo.isOn,
                            statusDetail = stateInfo.statusDetail,
                            // Store the discovered ThinQ operation key in componentId for control commands
                            componentId = stateInfo.operationKey ?: ""
                        )
                    }
                }
            }.awaitAll()
        }.sortedBy { it.name }
    }

    override suspend fun fetchDeviceStatus(
        token: String,
        device: SmartHomeDevice
    ): DeviceStatusSnapshot = withContext(Dispatchers.IO) {
        val state = queryStateInternal(token, device.id, device.componentId.takeIf { it.isNotBlank() })
        DeviceStatusSnapshot(state.isOn, state.statusDetail, state.reportedPower)
    }

    override suspend fun setPower(
        token: String,
        device: SmartHomeDevice,
        turnOn: Boolean
    ) {
        withContext(Dispatchers.IO) {
            val opKey = device.componentId.takeIf { it.isNotBlank() }
                ?: queryStateInternal(token, device.id, null).operationKey
                ?: throw SmartHomeApiException(
                    ProviderType.LG_THINQ,
                    400,
                    "'${device.name}'의 전원 제어 키를 찾을 수 없습니다."
                )

            val opObj = JSONObject().apply {
                put(opKey, if (turnOn) "POWER_ON" else "POWER_OFF")
            }
            val payload = JSONObject().apply {
                put("operation", opObj)
            }
            executePost(token, "$BASE_URL/devices/${device.id}/control", payload.toString())
        }
    }

    private data class ThinQStateResult(
        val isOn: Boolean,
        val statusDetail: String?,
        val operationKey: String?,
        val supportsPower: Boolean,
        val reportedPower: Boolean? = null
    )

    private fun queryStateInternal(
        token: String,
        deviceId: String,
        preferredOpKey: String?
    ): ThinQStateResult {
        val body = executeGet(token, "$BASE_URL/devices/$deviceId/state")
        val root = JSONObject(body)
        val resp = root.optJSONObject("response") ?: JSONObject()
        val opObj = resp.optJSONObject("operation")

        var discoveredKey: String? = null
        var rawModeValue: String? = null

        if (opObj != null) {
            if (!preferredOpKey.isNullOrBlank() && opObj.has(preferredOpKey)) {
                discoveredKey = preferredOpKey
                rawModeValue = opObj.optString(preferredOpKey)
            } else {
                val keys = opObj.keys()
                while (keys.hasNext()) {
                    val k = keys.next()
                    if (k.endsWith("OperationMode", ignoreCase = true) || k.equals("power", ignoreCase = true)) {
                        discoveredKey = k
                        rawModeValue = opObj.optString(k)
                        break
                    }
                }
            }
        }

        val effectiveKey = discoveredKey ?: preferredOpKey
        val modeUpper = rawModeValue?.uppercase().orEmpty()
        val isOn = modeUpper.isNotBlank() &&
            modeUpper != "POWER_OFF" &&
            modeUpper != "OFF" &&
            modeUpper != "STOP"

        val supportsPower = effectiveKey != null && isPowerControllableKey(effectiveKey)

        // Build informative status text
        val tempVal = resp.optJSONObject("temperature")?.let { t ->
            if (!t.isNull("currentTemperature")) "${t.optDouble("currentTemperature")}°C" else null
        }
        val humVal = resp.optJSONObject("humidity")?.let { h ->
            if (!h.isNull("currentHumidity")) "${h.optInt("currentHumidity")}%" else null
        }

        val detail = when {
            isOn && tempVal != null -> "켜짐 · $tempVal"
            isOn && humVal != null -> "켜짐 · $humVal"
            isOn -> "켜짐"
            !supportsPower && tempVal != null -> tempVal
            else -> "꺼짐"
        }

        return ThinQStateResult(
            isOn = isOn,
            statusDetail = detail,
            operationKey = effectiveKey,
            supportsPower = supportsPower,
            reportedPower = if (preferredOpKey != null && preferredOpKey != discoveredKey) null else when (modeUpper) {
                "POWER_OFF", "OFF" -> false
                "POWER_ON", "ON" -> true
                else -> null
            }
        )
    }

    private fun isPowerControllableKey(opKey: String): Boolean {
        val lower = opKey.lowercase()
        return lower.contains("aircon") ||
            lower.contains("airpurifier") ||
            lower.contains("dehumidifier") ||
            lower.contains("humidifier") ||
            lower.contains("fan") ||
            lower.contains("styler") ||
            lower.contains("robotcleaner") ||
            lower.contains("power") ||
            lower.endsWith("operationmode")
    }

    private fun defaultOperationKeyFor(deviceType: String): String? = when {
        deviceType.contains("AIR_CONDITIONER") || deviceType.contains("SYSTEM_AIR_CONDITIONER") ->
            "airConOperationMode"
        deviceType.contains("AIR_PURIFIER") ->
            "airPurifierOperationMode"
        deviceType.contains("DEHUMIDIFIER") ->
            "dehumidifierOperationMode"
        deviceType.contains("HUMIDIFIER") ->
            "humidifierOperationMode"
        deviceType.contains("ROBOT_CLEANER") ->
            "robotCleanerOperationMode"
        deviceType.contains("FAN") ->
            "fanOperationMode"
        deviceType.contains("STYLER") ->
            "stylerOperationMode"
        deviceType.contains("WASHER") ->
            "washerOperationMode"
        deviceType.contains("DRYER") ->
            "dryerOperationMode"
        else -> null
    }

    private fun inferCategory(deviceType: String, alias: String): DeviceCategory {
        val lower = alias.lowercase()
        return when {
            deviceType.contains("AIR_CONDITIONER") || lower.contains("에어컨") || lower.contains("휘센") ->
                DeviceCategory.AIR_CONDITIONER
            deviceType.contains("AIR_PURIFIER") || lower.contains("공기청정") || lower.contains("퓨리케어") ->
                DeviceCategory.AIR_PURIFIER
            deviceType.contains("VENTILAT") || deviceType.contains("FAN") || lower.contains("환기") || lower.contains("전열") ->
                DeviceCategory.VENTILATION
            deviceType.contains("DEHUMIDIFIER") || lower.contains("제습") ->
                DeviceCategory.DEHUMIDIFIER
            deviceType.contains("ROBOT_CLEANER") || lower.contains("로봇청소") || lower.contains("코드제로") ->
                DeviceCategory.ROBOT_VACUUM
            deviceType.contains("TV") || lower.contains("tv") || lower.contains("티비") ->
                DeviceCategory.TV
            else -> DeviceCategory.OTHER
        }
    }

    private fun generateMessageId(): String {
        val raw = UUID.randomUUID().toString().replace("-", "").toByteArray(Charsets.UTF_8)
        return Base64.encodeToString(raw, Base64.NO_WRAP or Base64.URL_SAFE or Base64.NO_PADDING)
            .take(22)
    }

    private fun buildBaseRequest(token: String, url: String): Request.Builder =
        Request.Builder()
            .url(url)
            .header("Authorization", "Bearer ${token.trim()}")
            .header("x-api-key", THINQ_API_KEY)
            .header("x-message-id", generateMessageId())
            .header("x-country", "KR")
            .header("x-client-id", THINQ_CLIENT_ID)
            .header("Accept", "application/json")

    private fun executeGet(token: String, url: String): String {
        val request = buildBaseRequest(token, url).get().build()
        client.newCall(request).execute().use { response ->
            val body = response.body?.string().orEmpty()
            if (!response.isSuccessful) {
                throw SmartHomeApiException(
                    ProviderType.LG_THINQ,
                    response.code,
                    parseErrorMessage(response.code, body)
                )
            }
            return body
        }
    }

    private fun executePost(token: String, url: String, jsonBody: String): String {
        val request = buildBaseRequest(token, url)
            .post(jsonBody.toRequestBody(jsonMediaType))
            .build()
        client.newCall(request).execute().use { response ->
            val body = response.body?.string().orEmpty()
            if (!response.isSuccessful) {
                throw SmartHomeApiException(
                    ProviderType.LG_THINQ,
                    response.code,
                    parseErrorMessage(response.code, body)
                )
            }
            return body
        }
    }

    private fun parseErrorMessage(code: Int, body: String): String = when (code) {
        401 -> "LG ThinQ PAT 토큰이 유효하지 않거나 만료되었습니다."
        403 -> "LG ThinQ 접근 권한이 부족합니다. PAT 발급 권한을 확인해주세요."
        429 -> "LG ThinQ 요청이 너무 많습니다. 잠시 후 다시 시도해주세요."
        else -> {
            val parsed = runCatching {
                JSONObject(body).optJSONObject("error")?.optString("message")
            }.getOrNull()
            if (!parsed.isNullOrBlank()) "LG ThinQ 오류 ($code): $parsed"
            else "LG ThinQ 서버 통신 오류 ($code)"
        }
    }

    companion object {
        private const val BASE_URL = "https://api-kic.lgthinq.com"
        private const val THINQ_API_KEY = "v6GFvkweNo7DK7yD3ylIZ9w52aKBU0eJ7wLXkSR3"
        private const val THINQ_CLIENT_ID = "marui-home-android-client"
    }
}
