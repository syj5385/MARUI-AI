package com.home.edjooyyjunmarui.assistant

import android.content.Context
import android.content.Intent
import android.util.Log
import androidx.annotation.MainThread
import androidx.core.content.ContextCompat
import com.home.edjooyyjunmarui.ai.AiGatewayClient
import com.home.edjooyyjunmarui.ai.AiGatewayException
import com.home.edjooyyjunmarui.ai.AssistantToolExecutor
import com.home.edjooyyjunmarui.ai.MaruiRemoteExecution
import com.home.edjooyyjunmarui.data.AppPreferences
import com.home.edjooyyjunmarui.data.ServiceModelSettings
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

internal object AssistantConversation {
    private val sessionLock = Mutex()
    data class Entry(val isUser: Boolean, val text: String, val card: String? = null)

    enum class Phase { READY, THINKING, RUNNING_TOOL, REPORTING, DONE, FAILED, KEY_REQUIRED }

    data class State(
        val messages: List<Entry> = emptyList(),
        val phase: Phase = Phase.READY,
        val detail: String = ""
    ) {
        val isBusy: Boolean
            get() = phase == Phase.THINKING || phase == Phase.RUNNING_TOOL || phase == Phase.REPORTING
    }

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val client by lazy { AiGatewayClient() }
    private val mutableState = MutableStateFlow(State())
    val state = mutableState.asStateFlow()
    private var primedSessionId: String? = null

    @MainThread
    fun clear() {
        if (state.value.isBusy) return
        primedSessionId = null
        mutableState.value = State()
    }

    @MainThread
    fun send(context: Context, userText: String) {
        if (state.value.isBusy) return
        val appContext = context.applicationContext
        val prefs = AppPreferences(appContext)
        val messages = state.value.messages + Entry(isUser = true, text = userText)
        val apiKey = prefs.getAiGatewayKey()
        if (apiKey.isNullOrBlank()) {
            mutableState.value = State(
                messages + Entry(false, "Gateway 키가 등록되지 않았습니다. 우측 상단 설정(⚙️)에서 키를 입력해주세요."),
                Phase.KEY_REQUIRED
            )
            return
        }

        val baseUrl = prefs.getAiGatewayUrl()
        mutableState.value = State(messages, Phase.THINKING)
        try {
            ContextCompat.startForegroundService(appContext, Intent(appContext, AssistantResponseService::class.java))
        } catch (error: IllegalStateException) {
            Log.w("MaruiAssistant", "Android did not allow starting the foreground service", error)
        } catch (error: SecurityException) {
            Log.w("MaruiAssistant", "Foreground service permission unavailable", error)
        }

        scope.launch {
            try {
                val tools = AssistantToolExecutor(appContext, prefs)
                var card: String? = null
                val capture: (String) -> Unit = { if (DevelopmentCard.PATH.matches(it)) card = it }
                val reply = sessionLock.withLock {
                    MaruiRemoteExecution.conversationLock.withLock {
                        var sessionId = getOrCreateSession(prefs, baseUrl, apiKey)
                        val time = tools.buildCurrentTimeContext()
                        val outbound = if (primedSessionId != sessionId) {
                            "${tools.buildSystemToolInstructions()}\n\n$time\n[사용자 요청]\n$userText"
                        } else {
                            "$time\n$userText"
                        }
                        val firstReply = try {
                            client.sendSessionChat(baseUrl, apiKey, sessionId, outbound, onCard = capture)
                        } catch (error: AiGatewayException) {
                            if (error.statusCode != 404) throw error
                            prefs.setAiSessionId(AppPreferences.AI_CHANNEL_ASSISTANT, null)
                            sessionId = getOrCreateSession(prefs, baseUrl, apiKey)
                            val freshOutbound = "${tools.buildSystemToolInstructions()}\n\n$time\n[사용자 요청]\n$userText"
                            client.sendSessionChat(baseUrl, apiKey, sessionId, freshOutbound, onCard = capture)
                        }
                        primedSessionId = sessionId
                        tools.completeToolCalls(
                            firstReply = firstReply,
                            send = { message -> client.sendSessionChat(baseUrl, apiKey, sessionId, message, onCard = capture) },
                            beforeTool = { detail -> mutableState.value = State(messages, Phase.RUNNING_TOOL, detail) },
                            afterTool = { mutableState.value = State(messages, Phase.REPORTING) }
                        )
                    }
                }
                mutableState.value = State(messages + Entry(false, reply, card), Phase.DONE)
            } catch (error: CancellationException) {
                mutableState.value = State(messages + Entry(false, "요청 처리가 중단되었습니다."), Phase.FAILED, "처리가 중단되었습니다.")
                throw error
            } catch (error: Exception) {
                val detail = error.message ?: "LLM 응답을 받지 못했습니다."
                mutableState.value = State(messages + Entry(false, "오류: $detail"), Phase.FAILED, detail)
            }
        }
    }

    suspend fun restart(context: Context): String = sessionLock.withLock {
        check(!state.value.isBusy) { "답변이 끝난 뒤 일반 대화를 재시작하세요." }
        val prefs = AppPreferences(context.applicationContext)
        val apiKey = requireNotNull(prefs.getAiGatewayKey()) { "Gateway 키를 먼저 저장하세요." }
        val url = prefs.getAiGatewayUrl()
        val settings = ServiceModelSettings(
            prefs.getAssistantBackend(), prefs.getAssistantModel(), prefs.getAssistantReasoningEffort()
        )
        val old = prefs.getAiSessionId(AppPreferences.AI_CHANNEL_ASSISTANT)
        val sessionId = if (old == null) {
            client.createSession(url, apiKey, settings.backend, model = settings.model, reasoningEffort = settings.effort)
        } else {
            client.restartConversation(url, apiKey, old, settings)
        }
        if (url == prefs.getAiGatewayUrl() && apiKey == prefs.getAiGatewayKey()) {
            prefs.setAiSessionId(AppPreferences.AI_CHANNEL_ASSISTANT, sessionId)
            clear()
        }
        sessionId
    }

    private suspend fun getOrCreateSession(prefs: AppPreferences, baseUrl: String, apiKey: String): String {
        val existing = prefs.getAiSessionId(AppPreferences.AI_CHANNEL_ASSISTANT)
        if (!existing.isNullOrBlank()) return existing
        val sessionId = client.createSession(
            baseUrl = baseUrl,
            apiKey = apiKey,
            backend = prefs.getAssistantBackend(),
            name = "marui-assistant",
            model = prefs.getAssistantModel(),
            reasoningEffort = prefs.getAssistantReasoningEffort()
        )
        prefs.setAiSessionId(AppPreferences.AI_CHANNEL_ASSISTANT, sessionId)
        return sessionId
    }
}
