package com.home.edjooyyjunmarui.ai

import android.annotation.SuppressLint
import com.home.edjooyyjunmarui.data.MaruiServiceConnection
import com.home.edjooyyjunmarui.data.ServiceModelSettings
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.security.SecureRandom
import java.security.cert.X509Certificate
import java.util.concurrent.TimeUnit
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManager
import javax.net.ssl.X509TrustManager

data class AiOptionItem(
    val value: String,
    val label: String
)

data class AiModelEntry(
    val backend: String,
    val id: String,
    val name: String,
    val isDefault: Boolean = false,
    val defaultEffort: String? = null,
    val efforts: List<AiOptionItem> = emptyList()
) {
    val displayLabel: String
        get() {
            val prefix = if (backend == "codex") "Codex" else "Antigravity"
            return "$prefix · $name"
        }
}

data class AiSessionOptions(
    val currentModel: String? = null,
    val models: List<AiOptionItem> = emptyList(),
    val currentEffort: String? = null,
    val efforts: List<AiOptionItem> = emptyList()
)

class AiGatewayException(
    val statusCode: Int,
    override val message: String,
    val errorCode: String? = null
) : Exception(message)

internal data class MaruiRemoteRequest(val requestId: String, val claimId: String, val message: String)
internal data class ServiceClaim(val sessionId: String, val request: MaruiRemoteRequest?)

class AiGatewayClient(verifyGatewayCertificate: Boolean = false) {

    private val client = if (verifyGatewayCertificate) gatewayClientBuilder().build() else buildPrivateGatewayClient()
    private val jsonMediaType = "application/json; charset=utf-8".toMediaType()

    suspend fun fetchCapabilities(baseUrl: String, apiKey: String): JSONObject = withContext(Dispatchers.IO) {
        val body = executeRequest(
            method = "GET",
            url = "${baseUrl.trimEnd('/')}/v1/capabilities",
            apiKey = apiKey,
            jsonBody = null
        )
        JSONObject(body)
    }

    suspend fun createSession(
        baseUrl: String,
        apiKey: String,
        backend: String = "antigravity",
        name: String = "marui-assistant",
        model: String? = null,
        reasoningEffort: String? = null
    ): String = withContext(Dispatchers.IO) {
        val payload = JSONObject().apply {
            put("backend", backend)
            put("name", name)
            if (!model.isNullOrBlank()) {
                put("model", model)
            }
            if (!reasoningEffort.isNullOrBlank()) {
                put("reasoning_effort", reasoningEffort)
            }
        }
        val body = executeRequest(
            method = "POST",
            url = "${baseUrl.trimEnd('/')}/v1/sessions",
            apiKey = apiKey,
            jsonBody = payload.toString()
        )
        val root = JSONObject(body)
        root.optString("session_id").takeIf { it.isNotBlank() }
            ?: root.optString("id").takeIf { it.isNotBlank() }
            ?: throw AiGatewayException(500, "세션 ID를 응답에서 찾을 수 없습니다.")
    }

    private fun sessionPayload(settings: ServiceModelSettings, name: String): JSONObject = JSONObject().apply {
        put("backend", settings.backend)
        put("name", name)
        settings.model?.let { put("model", it) }
        settings.effort?.let { put("reasoning_effort", it) }
    }

    private fun sessionModel(root: JSONObject): ServiceModelSettings = ServiceModelSettings(
        backend = root.getString("backend"),
        model = root.optString("model").takeIf { it.isNotBlank() && it != "null" },
        effort = if (root.isNull("reasoning_effort")) null else root.getString("reasoning_effort")
    )

    internal suspend fun getSessionModel(baseUrl: String, apiKey: String, sessionId: String): ServiceModelSettings =
        withContext(Dispatchers.IO) {
            sessionModel(JSONObject(executeRequest("GET", "${baseUrl.trimEnd('/')}/v1/sessions/$sessionId", apiKey, null)))
        }

    internal suspend fun restartConversation(
        baseUrl: String, apiKey: String, oldSessionId: String, settings: ServiceModelSettings
    ): String = withContext(Dispatchers.IO) {
        val body = executeRequest(
            "POST", "${baseUrl.trimEnd('/')}/v1/sessions/$oldSessionId/restart", apiKey,
            sessionPayload(settings, "marui-assistant").toString(),
            idempotencyKey = "assistant-restart-$oldSessionId"
        )
        JSONObject(body).getString("session_id")
    }

    internal suspend fun startServiceConnection(
        baseUrl: String,
        apiKey: String,
        serviceToken: String,
        settings: ServiceModelSettings,
        restartSessionId: String?,
        legacySessionId: String?
    ): MaruiServiceConnection = withContext(Dispatchers.IO) {
        val payload = sessionPayload(settings, "마루이 서비스 채널").apply {
            restartSessionId?.let { put("restart_session_id", it) }
            legacySessionId?.let { put("legacy_session_id", it) }
        }
        val root = JSONObject(executeRequest(
            "POST", "${baseUrl.trimEnd('/')}/v1/service-connections/marui/start", apiKey,
            payload.toString(), serviceToken = serviceToken
        ))
        MaruiServiceConnection(root.getString("connection_id"), root.getString("session_id"), sessionModel(root))
    }

    /**
     * Fetches models from ALL permitted backends (Codex + Antigravity) based on /v1/capabilities.
     */
    suspend fun fetchAllModels(baseUrl: String, apiKey: String): List<AiModelEntry> = withContext(Dispatchers.IO) {
        val capRoot = fetchCapabilities(baseUrl, apiKey)
        val backendsArr = capRoot.optJSONArray("agent_backends") ?: JSONArray()
        val backends = mutableListOf<String>()
        for (i in 0 until backendsArr.length()) {
            backendsArr.optString(i)?.takeIf { it.isNotBlank() }?.let { backends.add(it) }
        }

        val combined = mutableListOf<AiModelEntry>()

        if ("codex" in backends) {
            runCatching {
                val body = executeRequest(
                    method = "GET",
                    url = "${baseUrl.trimEnd('/')}/v1/models?details=true",
                    apiKey = apiKey,
                    jsonBody = null
                )
                val dataArr = JSONObject(body).optJSONArray("data") ?: JSONArray()
                for (i in 0 until dataArr.length()) {
                    val obj = dataArr.optJSONObject(i) ?: continue
                    val id = obj.optString("id").takeIf { it.isNotBlank() } ?: continue
                    val name = obj.optString("name").takeIf { it.isNotBlank() } ?: id
                    val isDefault = obj.optBoolean("default", false)
                    val defaultEffort = obj.optString("default_reasoning_effort").takeIf { it.isNotBlank() }
                    val efforts = parseOptionArray(obj.optJSONArray("reasoning_efforts") ?: JSONArray())
                    combined.add(
                        AiModelEntry(
                            backend = "codex",
                            id = id,
                            name = name,
                            isDefault = isDefault,
                            defaultEffort = defaultEffort,
                            efforts = efforts
                        )
                    )
                }
            }
        }

        if ("antigravity" in backends) {
            runCatching {
                val catalog = fetchAntigravityCatalog(baseUrl, apiKey)
                catalog.models.forEach { m ->
                    combined.add(
                        AiModelEntry(
                            backend = "antigravity",
                            id = m.value,
                            name = m.label,
                            isDefault = m.value == catalog.currentModel,
                            defaultEffort = catalog.currentEffort,
                            efforts = catalog.efforts
                        )
                    )
                }
            }
        }

        combined
    }

    /**
     * Parses GET /v1/antigravity/models?details=true:
     * {
     *   "data": [{"value": "...", "name": "..."}],
     *   "default": "...",
     *   "reasoning": {"current_value": "...", "choices": [{"value": "...", "name": "..."}]}
     * }
     */
    suspend fun fetchAntigravityCatalog(baseUrl: String, apiKey: String): AiSessionOptions =
        withContext(Dispatchers.IO) {
            val body = executeRequest(
                method = "GET",
                url = "${baseUrl.trimEnd('/')}/v1/antigravity/models?details=true",
                apiKey = apiKey,
                jsonBody = null
            )
            val root = JSONObject(body)
            val models = parseOptionArray(root.optJSONArray("data") ?: JSONArray())
            val defaultModel = root.optString("default").takeIf { it.isNotBlank() }

            val reasoningObj = root.optJSONObject("reasoning")
            val currentEffort = reasoningObj?.optString("current_value")?.takeIf { it.isNotBlank() }
            val efforts = parseOptionArray(reasoningObj?.optJSONArray("choices") ?: JSONArray())

            AiSessionOptions(
                currentModel = defaultModel,
                models = models,
                currentEffort = currentEffort,
                efforts = efforts
            )
        }

    /**
     * Parses GET /v1/sessions/{session_id}/options:
     * {
     *   "data": [
     *     {"category": "model", "current_value": "...", "choices": [{"value": "...", "name": "..."}]},
     *     {"category": "reasoning", "current_value": "...", "choices": [{"value": "...", "name": "..."}]}
     *   ]
     * }
     */
    suspend fun fetchSessionOptions(
        baseUrl: String,
        apiKey: String,
        sessionId: String
    ): AiSessionOptions = withContext(Dispatchers.IO) {
        val body = executeRequest(
            method = "GET",
            url = "${baseUrl.trimEnd('/')}/v1/sessions/$sessionId/options",
            apiKey = apiKey,
            jsonBody = null
        )
        val root = JSONObject(body)
        val dataArr = root.optJSONArray("data") ?: JSONArray()

        var currentModel: String? = null
        var models: List<AiOptionItem> = emptyList()
        var currentEffort: String? = null
        var efforts: List<AiOptionItem> = emptyList()

        for (i in 0 until dataArr.length()) {
            val entry = dataArr.optJSONObject(i) ?: continue
            val category = entry.optString("category")
            val curVal = entry.optString("current_value").takeIf { it.isNotBlank() }
            val choices = parseOptionArray(entry.optJSONArray("choices") ?: JSONArray())
            when (category) {
                "model" -> {
                    currentModel = curVal
                    models = choices
                }
                "reasoning" -> {
                    currentEffort = curVal
                    efforts = choices
                }
            }
        }

        AiSessionOptions(
            currentModel = currentModel,
            models = models,
            currentEffort = currentEffort,
            efforts = efforts
        )
    }

    /**
     * Sends PATCH /v1/sessions/{session_id}/options with exact server keys:
     * { "model": "...", "reasoning": "..." }
     */
    suspend fun updateSessionOptions(
        baseUrl: String,
        apiKey: String,
        sessionId: String,
        model: String?,
        reasoning: String?
    ) {
        withContext(Dispatchers.IO) {
            val payload = JSONObject().apply {
                if (!model.isNullOrBlank()) {
                    put("model", model)
                }
                if (!reasoning.isNullOrBlank()) {
                    put("reasoning", reasoning)
                }
            }
            if (payload.length() == 0) return@withContext
            executeRequest(
                method = "PATCH",
                url = "${baseUrl.trimEnd('/')}/v1/sessions/$sessionId/options",
                apiKey = apiKey,
                jsonBody = payload.toString()
            )
        }
    }

    internal suspend fun developmentModels(base: String, key: String, patch: JSONObject? = null): JSONObject =
        withContext(Dispatchers.IO) {
            JSONObject(executeRequest(if (patch == null) "GET" else "PUT",
                base.trimEnd('/') + "/v1/settings/development-models", key, patch?.toString()))
        }

    internal suspend fun developmentState(base: String, key: String, path: String, body: JSONObject?) =
        withContext(Dispatchers.IO) {
            JSONObject(executeRequest(if (body == null) "GET" else "PUT",
                base.trimEnd('/') + path + "/state", key, body?.toString()))
        }

    suspend fun sendSessionChat(
        baseUrl: String,
        apiKey: String,
        sessionId: String,
        message: String,
        maruiClaim: String? = null,
        serviceToken: String? = null,
        onCard: ((String) -> Unit)? = null
    ): String = withContext(Dispatchers.IO) {
        val sessionUrl = "${baseUrl.trimEnd('/')}/v1/sessions/$sessionId"
        val payload = JSONObject().put("message", message).toString()
        fun sendChat() = executeRequest(
            "POST", "$sessionUrl/chat", apiKey, payload, maruiClaim = maruiClaim, serviceToken = serviceToken
        )

        val body = try {
            sendChat()
        } catch (error: AiGatewayException) {
            if (serviceToken != null || error.statusCode != 409 || error.errorCode != "session_requires_resume") throw error
            coroutineContext.ensureActive()
            executeRequest("POST", "$sessionUrl/resume", apiKey, jsonBody = null)
            coroutineContext.ensureActive()
            sendChat()
        }
        val root = JSONObject(body)
        root.optJSONObject("message")?.optJSONArray("attachments")?.let { files ->
            for (i in 0 until files.length()) {
                val file = files.optJSONObject(i) ?: continue
                if (file.optBoolean("external_card")) onCard?.invoke(file.optString("url"))
            }
        }
        root.optJSONObject("message")?.optString("content")?.takeIf { it.isNotBlank() }
            ?: root.optString("content").takeIf { it.isNotBlank() }
            ?: root.optString("reply").takeIf { it.isNotBlank() }
            ?: "응답이 비어 있습니다."
    }

    internal suspend fun claimServiceRequest(
        baseUrl: String, apiKey: String, connectionId: String, serviceToken: String
    ): ServiceClaim = withContext(Dispatchers.IO) {
        val root = JSONObject(executeRequest(
            "POST", "${baseUrl.trimEnd('/')}/v1/service-connections/$connectionId/claim",
            apiKey, null, timeoutSeconds = 8, serviceToken = serviceToken
        ))
        val request = root.optJSONObject("request")?.let {
            MaruiRemoteRequest(it.getString("request_id"), it.getString("claim_id"), it.getString("message"))
        }
        ServiceClaim(root.getString("session_id"), request)
    }

    internal suspend fun finishServiceRequest(
        baseUrl: String, apiKey: String, connectionId: String, serviceToken: String,
        request: MaruiRemoteRequest, reply: String, ok: Boolean
    ) = withContext(Dispatchers.IO) {
        val payload = JSONObject().put("claim_id", request.claimId)
            .put("ok", ok).put("reply", reply.take(32_000))
        executeRequest(
            "POST", "${baseUrl.trimEnd('/')}/v1/service-connections/$connectionId/requests/${request.requestId}/result",
            apiKey, payload.toString(), timeoutSeconds = 8, serviceToken = serviceToken
        )
    }

    suspend fun synthesizeTts(
        baseUrl: String,
        apiKey: String,
        text: String,
        voice: String = "ko-KR-SunHiNeural",
        rate: String = "+0%"
    ): ByteArray = withContext(Dispatchers.IO) {
        val payload = JSONObject().apply {
            put("text", text)
            put("voice", voice)
            put("rate", rate)
        }
        val request = Request.Builder()
            .url("${baseUrl.trimEnd('/')}/v1/tts")
            .header("Authorization", "Bearer ${apiKey.trim()}")
            .header("Accept", "audio/mpeg")
            .post(payload.toString().toRequestBody(jsonMediaType))
            .build()

        client.newCall(request).execute().use { response ->
            val bytes = response.body?.bytes() ?: ByteArray(0)
            if (!response.isSuccessful || bytes.isEmpty()) {
                val errText = runCatching { String(bytes, Charsets.UTF_8) }.getOrDefault("")
                throw AiGatewayException(response.code, parseErrorMessage(response.code, errText))
            }
            bytes
        }
    }

    suspend fun deleteSession(baseUrl: String, apiKey: String, sessionId: String) {
        withContext(Dispatchers.IO) {
            runCatching {
                executeRequest(
                    method = "DELETE",
                    url = "${baseUrl.trimEnd('/')}/v1/sessions/$sessionId",
                    apiKey = apiKey,
                    jsonBody = null
                )
            }
        }
    }

    private fun parseOptionArray(arr: JSONArray): List<AiOptionItem> {
        val result = mutableListOf<AiOptionItem>()
        for (i in 0 until arr.length()) {
            val item = arr.opt(i) ?: continue
            when (item) {
                is String -> {
                    if (item.isNotBlank()) {
                        result.add(AiOptionItem(value = item, label = item))
                    }
                }
                is JSONObject -> {
                    val value = item.optString("value").takeIf { it.isNotBlank() }
                        ?: item.optString("id").takeIf { it.isNotBlank() }
                        ?: item.optString("name").takeIf { it.isNotBlank() }
                        ?: continue
                    val label = item.optString("name").takeIf { it.isNotBlank() }
                        ?: item.optString("label").takeIf { it.isNotBlank() }
                        ?: item.optString("display_name").takeIf { it.isNotBlank() }
                        ?: value
                    result.add(AiOptionItem(value = value, label = label))
                }
            }
        }
        return result
    }

    private fun executeRequest(
        method: String,
        url: String,
        apiKey: String,
        jsonBody: String?,
        timeoutSeconds: Long? = null,
        maruiClaim: String? = null,
        serviceToken: String? = null,
        idempotencyKey: String? = null
    ): String {
        val builder = Request.Builder()
            .url(url)
            .header("Authorization", "Bearer ${apiKey.trim()}")
            .header("Accept", "application/json")

        maruiClaim?.let { builder.header("X-Marui-Claim", it) }
        serviceToken?.let { builder.header("X-Service-Token", it) }
        idempotencyKey?.let { builder.header("Idempotency-Key", it) }
        val body = jsonBody?.toRequestBody(jsonMediaType)
        when (method) {
            "GET" -> builder.get()
            "POST" -> builder.post(body ?: "{}".toRequestBody(jsonMediaType))
            "PUT" -> builder.put(requireNotNull(body))
            "PATCH" -> builder.patch(body ?: "{}".toRequestBody(jsonMediaType))
            "DELETE" -> builder.delete()
        }

        val call = client.newCall(builder.build())
        timeoutSeconds?.let { call.timeout().timeout(it, TimeUnit.SECONDS) }
        call.execute().use { response ->
            val respBody = response.body?.string().orEmpty()
            if (!response.isSuccessful) {
                val errorCode = runCatching {
                    JSONObject(respBody).optJSONObject("error")?.optString("code")?.takeIf { it.isNotBlank() }
                }.getOrNull()
                throw AiGatewayException(response.code, parseErrorMessage(response.code, respBody), errorCode)
            }
            return respBody
        }
    }

    private fun parseErrorMessage(code: Int, body: String): String = when (code) {
        401 -> "Gateway 키가 유효하지 않습니다. 설정에서 키를 확인해주세요."
        403 -> "해당 백엔드 또는 모델에 대한 접근 권한이 없습니다."
        404 -> "세션 또는 경로를 찾을 수 없습니다."
        429 -> "요청이 너무 많습니다. 잠시 후 다시 시도해주세요."
        503 -> "LLM 서버가 일시적으로 준비되지 않았습니다."
        else -> {
            val detail = runCatching {
                val obj = JSONObject(body)
                obj.optJSONObject("error")?.optString("message")?.takeIf { it.isNotBlank() }
                    ?: obj.optString("detail").takeIf { it.isNotBlank() }
            }.getOrNull()
            if (!detail.isNullOrBlank()) "LLM 서버 오류 ($code): $detail"
            else "LLM 서버 통신 오류 ($code)"
        }
    }

    @SuppressLint("CustomX509TrustManager", "TrustAllX509TrustManager")
    private fun buildPrivateGatewayClient(): OkHttpClient {
        val trustManager = object : X509TrustManager {
            override fun checkClientTrusted(chain: Array<out X509Certificate>?, authType: String?) = Unit
            override fun checkServerTrusted(chain: Array<out X509Certificate>?, authType: String?) = Unit
            override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
        }
        val sslContext = SSLContext.getInstance("TLS").apply {
            init(null, arrayOf<TrustManager>(trustManager), SecureRandom())
        }
        return gatewayClientBuilder()
            .sslSocketFactory(sslContext.socketFactory, trustManager)
            .hostnameVerifier { _, _ -> true }
            .build()
    }

    private fun gatewayClientBuilder(): OkHttpClient.Builder = OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(120, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
}
