package com.home.edjooyyjunmarui.ai

import android.content.Context
import android.util.Log
import com.home.edjooyyjunmarui.data.AppPreferences
import com.home.edjooyyjunmarui.data.MaruiServiceConnection
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withTimeout
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull

internal object MaruiRemoteExecution {
    val conversationLock = Mutex()
    private val connectionLock = Mutex()

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private val client by lazy { AiGatewayClient(verifyGatewayCertificate = true) }
    private var visibleScreens = 0
    private var listener: Job? = null

    fun screenStarted(context: Context) {
        visibleScreens++
        if (listener?.isActive == true) return
        listener = scope.launch {
            val prefs = AppPreferences(context)
            val tools = AssistantToolExecutor(context, prefs)
            while (visibleScreens > 0) {
                delay(poll(prefs, tools))
            }
        }
    }

    fun screenStopped() {
        visibleScreens--
    }

    suspend fun start(prefs: AppPreferences, restart: Boolean): MaruiServiceConnection = connectionLock.withLock {
        val apiKey = requireNotNull(prefs.getAiGatewayKey()) { "Gateway 키를 먼저 저장하세요." }
        val url = prefs.getAiGatewayUrl()
        val token = prefs.getOrCreateServiceToken()
        val old = prefs.getServiceConnection()
        val connection = client.startServiceConnection(
            url, apiKey, token, prefs.getServiceModelSettings(),
            if (restart) old?.sessionId else null,
            prefs.getAiSessionId(AppPreferences.AI_CHANNEL_ASSISTANT)
        )
        if (prefs.getAiGatewayUrl() == url && prefs.getAiGatewayKey() == apiKey) {
            prefs.setServiceConnection(connection)
        }
        connection
    }

    private suspend fun poll(prefs: AppPreferences, tools: AssistantToolExecutor): Long {
        val apiKey = prefs.getAiGatewayKey() ?: return 6000
        val connection = prefs.getServiceConnection() ?: return 6000
        val token = prefs.getServiceToken() ?: return 6000
        val baseUrl = prefs.getAiGatewayUrl().toHttpUrlOrNull()?.takeIf { it.isHttps }?.toString() ?: return 6000
        if (!conversationLock.tryLock()) return 6000
        try {
            val claim = client.claimServiceRequest(baseUrl, apiKey, connection.connectionId, token)
            val request = claim.request
            if (request != null) {
                processRequest(prefs, tools, baseUrl, apiKey, connection.connectionId, token, claim.sessionId, request)
            }
        } catch (error: CancellationException) {
            throw error
        } catch (error: AiGatewayException) {
            if (error.statusCode in setOf(401, 403, 404, 429)) return 30_000
            Log.w("MaruiRemote", "External request unavailable (HTTP ${error.statusCode})")
            return 15_000
        } catch (_: Exception) {
            Log.w("MaruiRemote", "External request connection unavailable")
            return 15_000
        } finally {
            conversationLock.unlock()
        }
        return 6000
    }

    private suspend fun processRequest(
        prefs: AppPreferences,
        tools: AssistantToolExecutor,
        baseUrl: String,
        apiKey: String,
        connectionId: String,
        serviceToken: String,
        sessionId: String,
        request: MaruiRemoteRequest
    ) {
        var ok = true
        // A lost reply must not replay a command, even across process restarts.
        val key = connectionId + "/" + request.requestId
        val reply = if (!prefs.beginRemoteRequest(key)) {
            ok = false
            "이미 처리한 요청입니다. 중복 실행하지 않았습니다. 루틴과 실행 기록을 확인해 주세요."
        } else try {
            withTimeout(240_000) {
                val prompt = "${tools.buildSystemToolInstructions()}\n\n${tools.buildCurrentTimeContext()}" +
                    "\n[사용자 요청]\n${request.message}"
                val firstReply = client.sendSessionChat(baseUrl, apiKey, sessionId, prompt, request.claimId, serviceToken)
                tools.completeToolCalls(firstReply, send = {
                    client.sendSessionChat(baseUrl, apiKey, sessionId, it, request.claimId, serviceToken)
                })
            }
        } catch (_: TimeoutCancellationException) {
            ok = false
            "응답 시간이 초과됐습니다. 기기 명령이 실행됐을 수 있으니 상태를 확인해 주세요."
        } catch (error: CancellationException) {
            throw error
        } catch (error: AiGatewayException) {
            ok = false
            error.message
        } catch (_: Exception) {
            ok = false
            "마루이에서 요청을 처리하지 못했습니다. 기기 상태를 확인해 주세요."
        }
        repeat(3) { attempt ->
            try {
                client.finishServiceRequest(baseUrl, apiKey, connectionId, serviceToken, request, reply, ok)
                return
            } catch (error: CancellationException) {
                throw error
            } catch (error: Exception) {
                if (attempt == 2) throw error
                delay(2000)
            }
        }
    }
}
