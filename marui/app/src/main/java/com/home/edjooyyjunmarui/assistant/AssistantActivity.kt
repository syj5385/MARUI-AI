package com.home.edjooyyjunmarui.assistant

import android.Manifest
import android.animation.ObjectAnimator
import android.animation.ValueAnimator
import android.annotation.SuppressLint
import android.app.AlertDialog
import android.app.Dialog
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.GradientDrawable
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.AudioTrack
import android.media.MediaPlayer
import android.media.MediaRecorder
import android.os.Bundle
import java.io.File
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.text.TextUtils
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.Window
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import com.home.edjooyyjunmarui.R
import com.home.edjooyyjunmarui.ai.AiGatewayClient
import com.home.edjooyyjunmarui.ai.AiModelEntry
import com.home.edjooyyjunmarui.ai.AiOptionItem
import com.home.edjooyyjunmarui.ai.AiGatewayException
import com.home.edjooyyjunmarui.ai.MarkdownRenderer
import com.home.edjooyyjunmarui.ai.MaruiRemoteExecution
import com.home.edjooyyjunmarui.data.AppPreferences
import com.home.edjooyyjunmarui.data.ServiceModelSettings
import com.home.edjooyyjunmarui.databinding.ActivityAssistantBinding
import com.home.edjooyyjunmarui.databinding.DialogAssistantSettingsBinding
import com.home.edjooyyjunmarui.routine.RoutineListDialog
import com.home.edjooyyjunmarui.ui.common.BaseMaruiActivity
import com.home.edjooyyjunmarui.ui.common.applyFadeTransition
import com.home.edjooyyjunmarui.ui.common.enableImmersiveFullscreen
import com.home.edjooyyjunmarui.ui.theme.MaruiPalette
import com.home.edjooyyjunmarui.ui.theme.circleBox
import com.home.edjooyyjunmarui.ui.theme.dp
import com.home.edjooyyjunmarui.ui.theme.paletteFor
import com.home.edjooyyjunmarui.ui.theme.roundedBox
import com.home.edjooyyjunmarui.ui.theme.withAlpha
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import java.util.Locale

class AssistantActivity : BaseMaruiActivity() {

    private lateinit var binding: ActivityAssistantBinding
    private lateinit var prefs: AppPreferences
    private val aiClient = AiGatewayClient()

    private var speechRecognizer: SpeechRecognizer? = null
    private var tts: TextToSpeech? = null
    private var mediaPlayer: MediaPlayer? = null
    private var isTtsReady = false
    private var pendingTtsDoneCallback: (() -> Unit)? = null

    private var isListening = false
    private val isThinking get() = AssistantConversation.state.value.isBusy
    private var speakOnCompletion = false
    private var autoStartPending = true
    private var hasSpokenInCurrentTurn = false
    private var silentRetryCount = 0
    private var userStoppedManually = false
    private var orbPulseAnimator: ObjectAnimator? = null

    private val messages get() = AssistantConversation.state.value.messages

    private val audioPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        if (granted) {
            startListening()
        } else {
            updateStatusUi("마이크 권한이 필요합니다", "권한을 허용하면 자동으로 음성을 들을 수 있어요")
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableImmersiveFullscreen()
        binding = ActivityAssistantBinding.inflate(layoutInflater)
        setContentView(binding.root)

        prefs = AppPreferences(this)

        initTts()
        setupKeyboardInsets()
        setupClicks()
        applyTheme()
        applyInteractionMode()
        updateHeaderSubtitle()
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.RESUMED) {
                AssistantConversation.state.collect { renderConversation(it) }
            }
        }
    }

    private fun isVoiceMode(): Boolean =
        prefs.getAssistantMode() == AppPreferences.ASSISTANT_MODE_VOICE

    private fun applyInteractionMode() {
        if (isVoiceMode()) {
            binding.layoutVoiceModeBar.visibility = View.VISIBLE
            binding.layoutInputBar.visibility = View.GONE
            hideKeyboard()
            if (messages.isEmpty() && !isListening && !isThinking) {
                updateStatusUi("무엇을 도와드릴까요?", "말씀하시면 자동으로 질문하고 답변 후 이어서 듣습니다")
            }
        } else {
            binding.layoutVoiceModeBar.visibility = View.GONE
            binding.layoutInputBar.visibility = View.VISIBLE
            userStoppedManually = true
            stopListening()
            stopAudioPlayback()
            if (messages.isEmpty() && !isThinking) {
                updateStatusUi("무엇을 도와드릴까요?", "아래 입력창에 질문을 입력해 대화를 시작하세요")
            }
        }
        updateVoiceButtonUi()
    }

    private fun setupKeyboardInsets() {
        val baseLeft = dp(24f)
        val baseTop = dp(20f)
        val baseRight = dp(24f)
        val baseBottom = dp(18f)

        ViewCompat.setOnApplyWindowInsetsListener(binding.rootLayout) { view, insets ->
            val imeBottom = insets.getInsets(WindowInsetsCompat.Type.ime()).bottom
            val isKeyboardVisible = imeBottom > 0
            view.setPadding(
                baseLeft,
                baseTop,
                baseRight,
                if (isKeyboardVisible) imeBottom + dp(10f) else baseBottom
            )
            if (isKeyboardVisible && messages.isNotEmpty()) {
                binding.scrollMessages.post {
                    binding.scrollMessages.scrollTo(0, binding.layoutMessageList.height)
                }
            }
            insets
        }
    }

    override fun onResume() {
        super.onResume()
        enableImmersiveFullscreen()
        applyTheme()
        applyInteractionMode()
        updateHeaderSubtitle()
        renderMessages()

        if (isVoiceMode() && autoStartPending && !isThinking) {
            autoStartPending = false
            userStoppedManually = false
            ensurePermissionAndListen()
        }
    }

    override fun onPause() {
        super.onPause()
        speakOnCompletion = false
        userStoppedManually = true
        stopListening()
        stopOrbPulse()
        stopAudioPlayback()
    }

    override fun onDestroy() {
        developmentCards.values.forEach {
            binding.layoutMessageList.removeView(it)
            it.release()
        }
        developmentCards.clear()
        super.onDestroy()
        stopAudioPlayback()
        speechRecognizer?.destroy()
        speechRecognizer = null
        tts?.shutdown()
        tts = null
    }

    private fun stopAudioPlayback() {
        pendingTtsDoneCallback = null
        runCatching {
            mediaPlayer?.stop()
            mediaPlayer?.release()
        }
        mediaPlayer = null
        tts?.stop()
    }

    override fun finish() {
        super.finish()
        applyFadeTransition(isClosing = true)
    }

    private fun initTts() {
        tts = TextToSpeech(this) { status ->
            if (status == TextToSpeech.SUCCESS) {
                val res = tts?.setLanguage(Locale.KOREA)
                isTtsReady = res != TextToSpeech.LANG_MISSING_DATA && res != TextToSpeech.LANG_NOT_SUPPORTED
                tts?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                    override fun onStart(utteranceId: String?) = Unit
                    override fun onDone(utteranceId: String?) {
                        runOnUiThread {
                            val cb = pendingTtsDoneCallback
                            pendingTtsDoneCallback = null
                            cb?.invoke()
                        }
                    }
                    @Deprecated("Deprecated in Java")
                    override fun onError(utteranceId: String?) {
                        runOnUiThread {
                            val cb = pendingTtsDoneCallback
                            pendingTtsDoneCallback = null
                            cb?.invoke()
                        }
                    }
                })
            }
        }
    }

    private fun setupClicks() {
        binding.btnBack.setOnClickListener { finish() }
        binding.btnAssistantRoutines.setOnClickListener {
            userStoppedManually = true
            stopListening()
            stopAudioPlayback()
            RoutineListDialog.show(
                context = this,
                layoutInflater = layoutInflater,
                scope = lifecycleScope,
                prefs = prefs
            )
        }
        binding.btnAssistantSettings.setOnClickListener {
            if (isThinking) {
                Toast.makeText(this, "요청 처리가 끝나면 AI 설정을 변경할 수 있어요.", Toast.LENGTH_SHORT).show()
                return@setOnClickListener
            }
            userStoppedManually = true
            stopListening()
            stopAudioPlayback()
            showAssistantSettingsDialog()
        }
        binding.btnSpeak.setOnClickListener {
            when {
                isThinking -> Unit
                isListening -> {
                    userStoppedManually = true
                    stopListening()
                }
                else -> {
                    userStoppedManually = false
                    silentRetryCount = 0
                    stopAudioPlayback()
                    ensurePermissionAndListen()
                }
            }
        }
        binding.btnSendText.setOnClickListener {
            submitTypedPrompt()
        }
        binding.etPromptInput.setOnEditorActionListener { _, actionId, event ->
            when {
                event == null && actionId == EditorInfo.IME_ACTION_SEND -> {
                    submitTypedPrompt()
                    true
                }
                event != null && event.keyCode in listOf(KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_NUMPAD_ENTER)
                    && event.hasNoModifiers()
                    && android.view.inputmethod.BaseInputConnection.getComposingSpanStart(binding.etPromptInput.text) < 0 -> {
                    if (event.action == KeyEvent.ACTION_DOWN && event.repeatCount == 0) submitTypedPrompt()
                    true
                }
                else -> false
            }
        }
    }

    private fun submitTypedPrompt() {
        if (isThinking) return
        val text = binding.etPromptInput.text.toString().trim()
        if (text.isBlank()) return
        if (isListening) {
            userStoppedManually = true
            stopListening()
        }
        stopAudioPlayback()
        binding.etPromptInput.setText("")
        hideKeyboard()
        sendUserMessage(text)
    }

    private fun hideKeyboard() {
        val imm = getSystemService(INPUT_METHOD_SERVICE) as? InputMethodManager
        imm?.hideSoftInputFromWindow(binding.etPromptInput.windowToken, 0)
    }

    private fun ensurePermissionAndListen() {
        val granted = ContextCompat.checkSelfPermission(
            this, Manifest.permission.RECORD_AUDIO
        ) == PackageManager.PERMISSION_GRANTED
        if (granted) {
            startListening()
        } else {
            audioPermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
        }
    }

    private fun startListening() {
        if (isListening || isThinking) return
        if (!SpeechRecognizer.isRecognitionAvailable(this)) {
            updateStatusUi("음성 인식을 사용할 수 없습니다", "단말에 음성 인식 서비스가 설치되어 있지 않습니다.")
            return
        }

        if (speechRecognizer == null) {
            speechRecognizer = SpeechRecognizer.createSpeechRecognizer(this).apply {
                setRecognitionListener(createRecognitionListener())
            }
        }

        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, "ko-KR")
            putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
            putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
            putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_MINIMUM_LENGTH_MILLIS, 5000L)
            putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 3000L)
            putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, 2500L)
        }

        hasSpokenInCurrentTurn = false
        userStoppedManually = false
        isListening = true
        updateVoiceButtonUi()
        updateStatusUi("듣고 있어요...", "말씀이 끝나면 자동으로 질문을 보냅니다")
        startOrbPulse()

        runCatching {
            speechRecognizer?.startListening(intent)
        }.onFailure {
            isListening = false
            stopOrbPulse()
            updateVoiceButtonUi()
            updateStatusUi("음성 인식 시작 실패", "말하기 버튼을 눌러 다시 시도해주세요")
        }
    }

    private fun stopListening() {
        if (!isListening) return
        isListening = false
        stopOrbPulse()
        runCatching { speechRecognizer?.stopListening() }
        updateVoiceButtonUi()
        if (!isThinking) {
            updateStatusUi("무엇을 도와드릴까요?", "말하기 버튼을 눌러 대화를 시작하세요")
        }
    }

    private fun createRecognitionListener(): RecognitionListener = object : RecognitionListener {
        override fun onReadyForSpeech(params: Bundle?) {
            updateStatusUi("듣고 있어요...", "편하게 말씀해 주세요")
        }

        override fun onBeginningOfSpeech() {
            hasSpokenInCurrentTurn = true
            silentRetryCount = 0
            updateStatusUi("듣고 있어요...", "음성을 인식하고 있습니다...")
        }

        override fun onRmsChanged(rmsdB: Float) {
            if (!isListening) return
            val normalized = ((rmsdB + 2f) / 12f).coerceIn(0f, 1f)
            val scale = 1f + (normalized * 0.22f)
            binding.innerOrb.scaleX = scale
            binding.innerOrb.scaleY = scale
        }

        override fun onBufferReceived(buffer: ByteArray?) = Unit

        override fun onEndOfSpeech() {
            isListening = false
            stopOrbPulse()
            binding.innerOrb.scaleX = 1f
            binding.innerOrb.scaleY = 1f
            updateVoiceButtonUi()
            updateStatusUi("인식 처리 중...", binding.tvHeroTranscript.text.toString())
        }

        override fun onError(error: Int) {
            isListening = false
            stopOrbPulse()

            // If user hasn't started speaking yet and didn't manually cancel, gently keep listening
            val isTimeoutOrNoMatch = error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT ||
                error == SpeechRecognizer.ERROR_NO_MATCH
            if (isTimeoutOrNoMatch && !hasSpokenInCurrentTurn && !userStoppedManually && isVoiceMode() && silentRetryCount < 2) {
                silentRetryCount++
                binding.root.postDelayed({
                    if (!isFinishing && !isDestroyed && isVoiceMode() && !isThinking && !userStoppedManually) {
                        startListening()
                    }
                }, 250L)
                return
            }

            silentRetryCount = 0
            updateVoiceButtonUi()
            val msg = when (error) {
                SpeechRecognizer.ERROR_NO_MATCH -> "음성을 정확히 인식하지 못했어요 (코드 7)"
                SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> "음성 입력 시간이 지났어요 (코드 6)"
                SpeechRecognizer.ERROR_AUDIO -> "마이크 입력 오류 (코드 3)"
                SpeechRecognizer.ERROR_SERVER -> "음성 서버 오류 (코드 4)"
                SpeechRecognizer.ERROR_CLIENT -> "클라이언트 오류 (코드 5)"
                SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> "마이크 권한 부족 (코드 9)"
                SpeechRecognizer.ERROR_NETWORK,
                SpeechRecognizer.ERROR_NETWORK_TIMEOUT -> "네트워크 오류 (코드 $error)"
                else -> "음성 인식 오류 (코드 $error)"
            }
            updateStatusUi("음성 대기 중", msg)
        }

        override fun onResults(results: Bundle?) {
            isListening = false
            silentRetryCount = 0
            stopOrbPulse()
            updateVoiceButtonUi()
            val text = results
                ?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                ?.firstOrNull()
                ?.trim()
                .orEmpty()
            if (text.isBlank()) {
                updateStatusUi("음성 대기 중", "인식된 내용이 없습니다. 다시 말씀해 주세요.")
                return
            }
            sendUserMessage(text)
        }

        override fun onPartialResults(partialResults: Bundle?) {
            val stable = partialResults
                ?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                ?.firstOrNull()
                ?.trim()
                .orEmpty()
            val unstable = partialResults
                ?.getStringArrayList("android.speech.extra.UNSTABLE_TEXT")
                ?.firstOrNull()
                ?.trim()
                .orEmpty()
            val liveText = listOf(stable, unstable)
                .filter { it.isNotBlank() }
                .joinToString(" ")
                .trim()
            if (liveText.isNotBlank()) {
                hasSpokenInCurrentTurn = true
                updateStatusUi("듣고 있어요...", liveText, isLiveSpeech = true)
            }
        }

        override fun onEvent(eventType: Int, params: Bundle?) = Unit
    }

    private fun sendUserMessage(userText: String) {
        if (isThinking) return
        speakOnCompletion = isVoiceMode()
        AssistantConversation.send(applicationContext, userText)
    }

    private fun renderConversation(state: AssistantConversation.State) {
        renderMessages()
        updateVoiceButtonUi()
        val speak = speakOnCompletion && !state.isBusy && state.phase == AssistantConversation.Phase.DONE
        if (!state.isBusy) speakOnCompletion = false
        when (state.phase) {
            AssistantConversation.Phase.READY -> Unit
            AssistantConversation.Phase.THINKING -> updateStatusUi("고민하는 중...", randomThinkingPhrase())
            AssistantConversation.Phase.RUNNING_TOOL -> updateStatusUi("실행 중...", state.detail)
            AssistantConversation.Phase.REPORTING -> updateStatusUi("보고 준비 중...", randomToolWrapUpPhrase())
            AssistantConversation.Phase.KEY_REQUIRED -> updateStatusUi("Gateway 키 필요", "우측 상단 설정에서 키를 등록해주세요")
            AssistantConversation.Phase.FAILED -> updateStatusUi("요청 실패", state.detail)
            AssistantConversation.Phase.DONE -> {
                if (speak && isVoiceMode() && !userStoppedManually) {
                    if (prefs.isAssistantTtsEnabled()) {
                        updateStatusUi("답변 중...", "답변이 끝나면 자동으로 다음 요청을 듣습니다")
                    } else {
                        updateStatusUi("답변 완료", "잠시 후 다음 요청을 듣습니다")
                    }
                    speakIfEnabled(state.messages.last().text, onSpeechFinished = { scheduleAutoContinueListening() })
                } else {
                    updateStatusUi("답변 완료", "AI 대화에서 답변을 확인할 수 있어요")
                }
            }
        }
    }

    private fun randomThinkingPhrase(): String = listOf(
        "마루이 두뇌 풀가동 중이에요...",
        "머릿속 회로가 반짝반짝 도는 중...",
        "똑똑한 대답을 열심히 빚고 있어요...",
        "잠깐만요, 좋은 생각 꺼내올게요!",
        "열심히 고민하는 척하는 중..."
    ).random()

    private fun randomToolWrapUpPhrase(): String = listOf(
        "다 했어요! 이제 예쁘게 보고할게요...",
        "미션 클리어! 답변을 포장하는 중이에요...",
        "후다닥 처리 완료! 결과 정리 중...",
        "집사 업무 완료! 곧 말씀드릴게요...",
        "손 빠르게 움직였어요, 잠시만요!"
    ).random()

    private fun scheduleAutoContinueListening() {
        binding.root.postDelayed({
            if (!isFinishing && !isDestroyed && isVoiceMode() && !userStoppedManually && !isThinking && !isListening) {
                silentRetryCount = 0
                ensurePermissionAndListen()
            }
        }, 450L)
    }

    private fun speakIfEnabled(
        text: String,
        forcePlay: Boolean = false,
        onStatus: ((String) -> Unit)? = null,
        onSpeechFinished: (() -> Unit)? = null
    ) {
        if (!forcePlay && !prefs.isAssistantTtsEnabled()) {
            onSpeechFinished?.invoke()
            return
        }
        val cleaned = MarkdownRenderer.stripForTts(text)
        if (cleaned.isBlank()) {
            onSpeechFinished?.invoke()
            return
        }

        stopAudioPlayback()

        val apiKey = prefs.getAiGatewayKey()
        if (!apiKey.isNullOrBlank()) {
            val baseUrl = prefs.getAiGatewayUrl()
            val voice = prefs.getAssistantTtsVoice()
            val rate = prefs.getAssistantTtsRate()
            onStatus?.invoke("서버(/v1/tts)에서 음성 합성 중...")
            lifecycleScope.launch {
                val res = runCatching {
                    aiClient.synthesizeTts(baseUrl, apiKey, cleaned, voice, rate)
                }
                res.onSuccess { mp3Bytes ->
                    val kb = (mp3Bytes.size / 1024).coerceAtLeast(1)
                    onStatus?.invoke("서버 Neural TTS 재생 중 (${kb}KB)")
                    playMp3Bytes(mp3Bytes, onSpeechFinished)
                }.onFailure { err ->
                    onStatus?.invoke("서버 실패(${err.message ?: "오류"}) → 기본 Android TTS 재생")
                    // Fallback to local Android TTS if /v1/tts is not yet enabled on server
                    if (isTtsReady) {
                        pendingTtsDoneCallback = onSpeechFinished
                        tts?.speak(cleaned, TextToSpeech.QUEUE_FLUSH, null, "marui_reply")
                    } else {
                        onSpeechFinished?.invoke()
                    }
                }
            }
        } else if (isTtsReady) {
            onStatus?.invoke("Gateway 키 없음 → 기본 Android TTS 재생")
            pendingTtsDoneCallback = onSpeechFinished
            tts?.speak(cleaned, TextToSpeech.QUEUE_FLUSH, null, "marui_reply")
        } else {
            onSpeechFinished?.invoke()
        }
    }

    private fun playMp3Bytes(bytes: ByteArray, onCompleted: (() -> Unit)? = null) {
        runCatching {
            val file = File(cacheDir, "marui_tts_reply.mp3")
            file.writeBytes(bytes)
            stopAudioPlayback()
            val player = MediaPlayer().apply {
                setAudioAttributes(
                    AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_MEDIA)
                        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                        .build()
                )
                setDataSource(file.absolutePath)
                setOnCompletionListener { mp ->
                    mp.release()
                    if (mediaPlayer == mp) mediaPlayer = null
                    onCompleted?.invoke()
                }
                setOnErrorListener { mp, _, _ ->
                    mp.release()
                    if (mediaPlayer == mp) mediaPlayer = null
                    onCompleted?.invoke()
                    true
                }
                prepare()
                start()
            }
            mediaPlayer = player
        }.onFailure {
            onCompleted?.invoke()
        }
    }

    private fun updateHeaderSubtitle() {
        val modeLabel = if (isVoiceMode()) "대화 모드" else "텍스트 모드"
        val backend = prefs.getAssistantBackend()
        val backendLabel = if (backend == "codex") "Codex" else "Antigravity"
        val model = prefs.getAssistantModel()
        val effort = prefs.getAssistantReasoningEffort()
        val parts = mutableListOf(modeLabel)
        if (!model.isNullOrBlank()) {
            parts.add("$backendLabel · $model")
        }
        if (!effort.isNullOrBlank()) parts.add(localizeEffortLabel(effort))
        binding.tvHeaderSubtitle.text = parts.joinToString(" · ")
    }

    private fun updateStatusUi(title: String, detail: String, isLiveSpeech: Boolean = false) {
        val p = paletteFor(prefs.getThemeId())
        binding.tvHeroStatus.text = title
        binding.tvHeroTranscript.text = detail
        binding.tvHeroTranscript.setTextColor(if (isLiveSpeech) p.textPrimary else p.textSecondary)
        binding.cardHeroTranscript.background = roundedBox(
            fillColor = p.surface,
            strokeColor = if (isLiveSpeech) p.assistantAccent else p.border,
            strokeWidthDp = if (isLiveSpeech) 1.6f else 1f,
            radiusDp = 18f
        )

        val showLiveBar = messages.isNotEmpty() && (isListening || isThinking)
        binding.layoutLiveStatusBar.visibility = if (showLiveBar) View.VISIBLE else View.GONE
        binding.layoutLiveStatusBar.background = roundedBox(
            fillColor = p.surface,
            strokeColor = if (isLiveSpeech) p.assistantAccent else p.border,
            strokeWidthDp = if (isLiveSpeech) 1.6f else 1f,
            radiusDp = 16f
        )
        binding.pbThinking.visibility = if (isThinking) View.VISIBLE else View.GONE
        binding.tvLiveStatusText.setTextColor(if (isLiveSpeech) p.textPrimary else p.textSecondary)
        binding.tvLiveStatusText.text = when {
            isLiveSpeech -> detail
            isThinking -> detail
            else -> "$title  $detail"
        }
    }

    private fun updateVoiceButtonUi() {
        val p = paletteFor(prefs.getThemeId())
        when {
            isThinking -> {
                binding.btnSpeak.background = roundedBox(p.surfaceVariant, p.border, 1f, 26f)
                binding.ivBtnSpeak.setImageResource(R.drawable.ic_ai_star)
                binding.ivBtnSpeak.setColorFilter(p.assistantAccent)
                binding.tvBtnSpeak.text = "응답 생성 중..."
                binding.tvBtnSpeak.setTextColor(p.textSecondary)

                binding.btnSendText.background = roundedBox(p.surfaceVariant, p.border, 1f, 20f)
                binding.btnSendText.setTextColor(p.textMuted)
                binding.btnSendText.text = "..."
                binding.btnSendText.isEnabled = false
            }
            isListening -> {
                binding.btnSpeak.background = roundedBox(p.danger, radiusDp = 26f)
                binding.ivBtnSpeak.setImageResource(R.drawable.ic_mic)
                binding.ivBtnSpeak.setColorFilter(Color.WHITE)
                binding.tvBtnSpeak.text = "듣고 있어요 · 중지"
                binding.tvBtnSpeak.setTextColor(Color.WHITE)

                binding.btnSendText.background = roundedBox(p.assistantAccent, radiusDp = 20f)
                binding.btnSendText.setTextColor(Color.WHITE)
                binding.btnSendText.text = "전송"
                binding.btnSendText.isEnabled = true
            }
            else -> {
                binding.btnSpeak.background = roundedBox(p.assistantAccent, radiusDp = 26f)
                binding.ivBtnSpeak.setImageResource(R.drawable.ic_mic)
                binding.ivBtnSpeak.setColorFilter(Color.WHITE)
                binding.tvBtnSpeak.text = "말하기"
                binding.tvBtnSpeak.setTextColor(Color.WHITE)

                binding.btnSendText.background = roundedBox(p.assistantAccent, radiusDp = 20f)
                binding.btnSendText.setTextColor(Color.WHITE)
                binding.btnSendText.text = "전송"
                binding.btnSendText.isEnabled = true
            }
        }
    }

    private val developmentCards = mutableMapOf<String, DevelopmentCard>()

    private fun renderMessages() {
        val p = paletteFor(prefs.getThemeId())
        val hasMessages = messages.isNotEmpty()
        binding.layoutHeroOrb.visibility = if (hasMessages) View.GONE else View.VISIBLE
        binding.scrollMessages.visibility = if (hasMessages) View.VISIBLE else View.GONE

        binding.layoutMessageList.removeAllViews()
        developmentCards.keys.filter { path -> messages.none { it.card == path } }
            .forEach { developmentCards.remove(it)?.release() }
        if (!hasMessages) return
        messages.forEachIndexed { idx, entry ->
            val row = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = if (entry.isUser) Gravity.END else Gravity.START
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                ).apply {
                    if (idx > 0) topMargin = dp(10f)
                }
            }

            val bubble = TextView(this).apply {
                text = if (entry.isUser) entry.text else MarkdownRenderer.render(entry.text, p)
                textSize = 15f
                setLineSpacing(dp(3f).toFloat(), 1f)
                setPadding(dp(16f), dp(12f), dp(16f), dp(12f))
                maxWidth = (resources.displayMetrics.widthPixels * 0.78f).toInt()
                if (entry.isUser) {
                    setTextColor(Color.WHITE)
                    background = roundedBox(p.assistantAccent, radiusDp = 18f)
                } else {
                    setTextColor(p.textPrimary)
                    setTextIsSelectable(true)
                    setOnTouchListener { view, event ->
                        if (event.getToolType(0) == MotionEvent.TOOL_TYPE_MOUSE) {
                            view.parent.requestDisallowInterceptTouchEvent(
                                event.actionMasked != MotionEvent.ACTION_UP && event.actionMasked != MotionEvent.ACTION_CANCEL
                            )
                        }
                        false
                    }
                    background = roundedBox(p.surface, p.border, 1f, 18f)
                }
            }
            row.addView(bubble)
            binding.layoutMessageList.addView(row)
            entry.card?.let { path ->
                val card = developmentCards.getOrPut(path) { DevelopmentCard(this, prefs, path, p) }
                card.applyPalette(p)
                binding.layoutMessageList.addView(card, LinearLayout.LayoutParams(-1,-2).apply { topMargin = dp(8f) })
                val report = TextView(this).apply {
                    textSize = 15f
                    setTextColor(p.textPrimary)
                    setTextIsSelectable(true)
                    setPadding(dp(16f),dp(12f),dp(16f),dp(12f))
                    background = roundedBox(p.surface, p.border, 1f, 18f)
                }
                binding.layoutMessageList.addView(report, LinearLayout.LayoutParams(-1,-2).apply { topMargin = dp(8f) })
                card.bindReport { content ->
                    report.visibility = if (content.isBlank()) View.GONE else View.VISIBLE
                    report.text = MarkdownRenderer.render(content, p)
                }
            }
        }

        binding.scrollMessages.post {
            binding.scrollMessages.scrollTo(0, binding.layoutMessageList.height)
        }
    }

    private fun startOrbPulse() {
        stopOrbPulse()
        orbPulseAnimator = ObjectAnimator.ofFloat(binding.outerOrb, View.ALPHA, 0.55f, 1f).apply {
            duration = 700L
            repeatMode = ValueAnimator.REVERSE
            repeatCount = ValueAnimator.INFINITE
            start()
        }
    }

    private fun stopOrbPulse() {
        orbPulseAnimator?.cancel()
        orbPulseAnimator = null
        binding.outerOrb.alpha = 1f
    }

    private fun showAssistantSettingsDialog() {
        val dialog = Dialog(this)
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE)
        val dlg = DialogAssistantSettingsBinding.inflate(layoutInflater)
        dialog.setContentView(dlg.root)
        dialog.window?.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        dialog.window?.setLayout(
            (resources.displayMetrics.widthPixels * 0.92f).toInt(),
            ViewGroup.LayoutParams.WRAP_CONTENT
        )

        val p = paletteFor(prefs.getThemeId())
        dlg.dialogRoot.background = roundedBox(p.background, p.border, 1f, 26f)
        dlg.tvAiSettingsTitle.setTextColor(p.textPrimary)
        dlg.tvAiSettingsSub.setTextColor(p.textSecondary)
        dlg.btnCloseAiSettings.background = circleBox(p.surface, p.border, 1f)
        dlg.ivCloseAiSettings.setColorFilter(p.textPrimary)

        // Section 0: Interaction Mode (Voice vs Text)
        dlg.cardInteractionMode.background = roundedBox(p.surface, p.border, 1f, 18f)
        dlg.tvInteractionModeTitle.setTextColor(p.textPrimary)
        dlg.tvInteractionModeDesc.setTextColor(p.textSecondary)

        val interactionModeOptions = listOf(
            AiOptionItem(AppPreferences.ASSISTANT_MODE_VOICE, "대화 모드 (음성)"),
            AiOptionItem(AppPreferences.ASSISTANT_MODE_TEXT, "텍스트 모드")
        )

        fun renderInteractionMode() {
            val currentMode = prefs.getAssistantMode()
            dlg.tvInteractionModeDesc.text = if (currentMode == AppPreferences.ASSISTANT_MODE_VOICE) {
                "직접 말로 대화하며, 답변이 끝나면 자동으로 다음 요청을 듣습니다"
            } else {
                "음성 기능 없이 텍스트 입력으로만 대화합니다"
            }
            populateOptionTable(
                container = dlg.layoutInteractionModeTable,
                options = interactionModeOptions,
                selectedValue = currentMode,
                palette = p
            ) { chosen ->
                prefs.setAssistantMode(chosen.value)
                applyInteractionMode()
                updateHeaderSubtitle()
                renderInteractionMode()
            }
        }
        renderInteractionMode()

        // Section 1: Gateway
        dlg.cardGateway.background = roundedBox(p.surface, p.border, 1f, 18f)
        dlg.tvGatewayTitle.setTextColor(p.textPrimary)
        dlg.etGatewayUrl.background = roundedBox(p.surfaceVariant, p.border, 1f, 12f)
        dlg.etGatewayUrl.setTextColor(p.textPrimary)
        dlg.etGatewayUrl.setHintTextColor(p.textMuted)
        dlg.etGatewayUrl.setText(prefs.getAiGatewayUrl())

        dlg.etGatewayKey.background = roundedBox(p.surfaceVariant, p.border, 1f, 12f)
        dlg.etGatewayKey.setTextColor(p.textPrimary)
        dlg.etGatewayKey.setHintTextColor(p.textMuted)
        dlg.etGatewayKey.setText(prefs.getAiGatewayKey().orEmpty())

        dlg.btnSaveGateway.background = roundedBox(p.assistantAccent, radiusDp = 12f)
        dlg.btnSaveGateway.setTextColor(Color.WHITE)
        dlg.btnClearGateway.background = roundedBox(p.surfaceVariant, p.border, 1f, 12f)
        dlg.btnClearGateway.setTextColor(p.danger)

        // Section 2: Model
        dlg.cardModelSection.background = roundedBox(p.surface, p.border, 1f, 18f)
        dlg.tvModelSectionTitle.setTextColor(p.textPrimary)
        dlg.tvModelStatus.setTextColor(p.textSecondary)

        // Section 3: Reasoning Effort
        dlg.cardEffortSection.background = roundedBox(p.surface, p.border, 1f, 18f)
        dlg.tvEffortSectionTitle.setTextColor(p.textPrimary)

        // Section 3.5: Custom System Prompt
        dlg.cardCustomPrompt.background = roundedBox(p.surface, p.border, 1f, 18f)
        dlg.tvCustomPromptTitle.setTextColor(p.textPrimary)
        dlg.tvCustomPromptDesc.setTextColor(p.textSecondary)
        dlg.etCustomPrompt.background = roundedBox(p.surfaceVariant, p.border, 1f, 12f)
        dlg.etCustomPrompt.setTextColor(p.textPrimary)
        dlg.etCustomPrompt.setHintTextColor(p.textMuted)
        dlg.etCustomPrompt.setText(prefs.getAssistantCustomPrompt())
        dlg.btnSaveCustomPrompt.background = roundedBox(p.assistantAccent, radiusDp = 12f)
        dlg.btnSaveCustomPrompt.setTextColor(p.chipSelectedText)
        dlg.btnSaveCustomPrompt.setOnClickListener {
            val text = dlg.etCustomPrompt.text.toString().trim()
            prefs.setAssistantCustomPrompt(text)
            Toast.makeText(
                this,
                if (text.isBlank()) "기본 지침을 초기화했습니다." else "기본 지침을 저장했습니다. 일반 대화를 재시작하면 적용됩니다.",
                Toast.LENGTH_SHORT
            ).show()
        }

        // Section 4: TTS & Reset
        dlg.cardVoiceSessionSection.background = roundedBox(p.surface, p.border, 1f, 18f)
        dlg.tvTtsLabel.setTextColor(p.textPrimary)
        dlg.tvTtsVoiceLabel.setTextColor(p.textSecondary)
        dlg.tvTtsRateLabel.setTextColor(p.textSecondary)
        dlg.btnPreviewVoice.background = roundedBox(p.surfaceVariant, p.border, 1f, 12f)
        dlg.btnPreviewVoice.setTextColor(p.assistantAccent)
        dlg.btnMicTest.background = roundedBox(p.surfaceVariant, p.border, 1f, 12f)
        dlg.btnMicTest.setTextColor(p.smartHomeAccent)
        dlg.btnResetSession.background = roundedBox(p.surfaceVariant, p.border, 1f, 12f)
        dlg.btnResetSession.setTextColor(p.textPrimary)

        dlg.cardServiceSection.background = roundedBox(p.surface, p.border, 1f, 18f)
        dlg.tvServiceSectionTitle.setTextColor(p.textPrimary)
        dlg.tvServiceChannelState.setTextColor(p.textSecondary)
        dlg.tvConversationSessionState.setTextColor(p.textSecondary)
        dlg.btnStartServiceChannel.setTextColor(p.assistantAccent)
        dlg.btnRestartServiceChannel.setTextColor(p.textPrimary)

        val voiceOptions = listOf(
            AiOptionItem("ko-KR-SunHiNeural", "선희 (여성)"),
            AiOptionItem("ko-KR-InJoonNeural", "인준 (남성)")
        )
        val rateOptions = listOf(
            AiOptionItem("-15%", "느리게"),
            AiOptionItem("+0%", "보통"),
            AiOptionItem("+15%", "빠르게"),
            AiOptionItem("+30%", "매우 빠르게")
        )

        fun renderTtsVoiceAndRate() {
            populateOptionTable(
                container = dlg.layoutTtsVoiceTable,
                options = voiceOptions,
                selectedValue = prefs.getAssistantTtsVoice(),
                palette = p
            ) { chosen ->
                prefs.setAssistantTtsVoice(chosen.value)
                renderTtsVoiceAndRate()
            }
            populateOptionTable(
                container = dlg.layoutTtsRateTable,
                options = rateOptions,
                selectedValue = prefs.getAssistantTtsRate(),
                palette = p
            ) { chosen ->
                prefs.setAssistantTtsRate(chosen.value)
                renderTtsVoiceAndRate()
            }
        }
        renderTtsVoiceAndRate()

        dlg.btnPreviewVoice.setOnClickListener {
            speakIfEnabled(
                text = "안녕하세요, 은주영준마루이뱀톨집의 인공지능 비서 마루이입니다.",
                forcePlay = true,
                onStatus = { statusText -> dlg.btnPreviewVoice.text = statusText }
            )
        }

        dlg.btnMicTest.setOnClickListener {
            runMicHardwareTest(dlg.btnMicTest)
        }

        fun renderTtsToggle() {
            val enabled = prefs.isAssistantTtsEnabled()
            dlg.tvTtsState.text = if (enabled) "켜짐" else "꺼짐"
            dlg.tvTtsState.background = roundedBox(
                fillColor = if (enabled) p.smartHomeAccent else p.surfaceVariant,
                strokeColor = if (enabled) null else p.border,
                strokeWidthDp = 1f,
                radiusDp = 12f
            )
            dlg.tvTtsState.setTextColor(if (enabled) p.chipSelectedText else p.textSecondary)
        }
        renderTtsToggle()

        dlg.rowTtsToggle.setOnClickListener {
            prefs.setAssistantTtsEnabled(!prefs.isAssistantTtsEnabled())
            renderTtsToggle()
        }

        var loadedModels: List<AiModelEntry> = emptyList()
        var loadedEfforts: List<AiOptionItem> = defaultEffortOptions()

        var currentConversationModel: ServiceModelSettings? = null
        var channelOperationRunning = false
        var modelRequestId = 0

        fun modelLabel(settings: ServiceModelSettings): String =
            loadedModels.firstOrNull { it.backend == settings.backend && it.id == settings.model }
                ?.displayLabel ?: settings.model ?: settings.backend

        fun describeModel(settings: ServiceModelSettings): String =
            listOfNotNull(modelLabel(settings), settings.effort).joinToString(" · ")

        fun renderChannelSettings() {
            val connected = !prefs.getAiGatewayKey().isNullOrBlank() && loadedModels.isNotEmpty()
            val ordinary = ServiceModelSettings(
                prefs.getAssistantBackend(), prefs.getAssistantModel(), prefs.getAssistantReasoningEffort()
            )
            val configuredService = prefs.getServiceModelSettings()
            val selectedService = loadedModels.firstOrNull {
                it.backend == configuredService.backend && it.id == configuredService.model
            }
            val serviceConnection = prefs.getServiceConnection()
            val savedConversation = prefs.getAiSessionId(AppPreferences.AI_CHANNEL_ASSISTANT)
            dlg.tvConversationSessionState.text = when (val current = currentConversationModel) {
                null -> if (savedConversation == null) "첫 메시지를 보내면 일반 대화가 시작됩니다." else "기존 일반 대화가 연결되어 있습니다."
                ordinary -> "사용 중인 모델  ${describeModel(current)}"
                else -> "사용 중  ${describeModel(current)}\n재시작 시  ${describeModel(ordinary)}"
            }
            dlg.tvServiceChannelState.text = when (val current = serviceConnection?.settings) {
                null -> "서비스 채널을 시작하면 웹에서 전달한 요청을 받을 수 있습니다."
                configuredService -> "시작됨  ${describeModel(current)}"
                else -> "사용 중  ${describeModel(current)}\n재시작 시  ${describeModel(configuredService)}"
            }
            dlg.btnServiceModel.text = "서비스 모델  ${modelLabel(configuredService)}"
            dlg.btnServiceEffort.text = "서비스 추론 강도  ${configuredService.effort ?: "기본값"}"
            dlg.btnServiceModel.isEnabled = connected && !channelOperationRunning
            dlg.btnServiceEffort.isEnabled = connected && !channelOperationRunning && selectedService != null
            dlg.btnStartServiceChannel.isEnabled = connected && !channelOperationRunning &&
                selectedService != null && serviceConnection == null
            dlg.btnRestartServiceChannel.isEnabled = connected && !channelOperationRunning &&
                selectedService != null && serviceConnection != null
            dlg.btnResetSession.isEnabled = connected && !channelOperationRunning
            dlg.btnSaveGateway.isEnabled = !channelOperationRunning
            dlg.btnClearGateway.isEnabled = !channelOperationRunning
        }

        fun applyModelOrEffort(selectedEntry: AiModelEntry?, newEffort: String?) {
            if (channelOperationRunning) return
            prefs.setServiceModelSettings(prefs.getServiceModelSettings())
            if (selectedEntry != null) {
                prefs.setAssistantBackend(selectedEntry.backend)
                prefs.setAssistantModel(selectedEntry.id)
                loadedEfforts = selectedEntry.efforts.ifEmpty { defaultEffortOptions() }
                val effort = prefs.getAssistantReasoningEffort()
                if (effort == null || loadedEfforts.none { it.value.equals(effort, true) }) {
                    prefs.setAssistantReasoningEffort(selectedEntry.defaultEffort ?: loadedEfforts.firstOrNull()?.value)
                }
            }
            if (newEffort != null) prefs.setAssistantReasoningEffort(newEffort)
            updateHeaderSubtitle()
        }

        fun runChannelOperation(success: String, operation: suspend () -> Unit) {
            if (channelOperationRunning) return
            channelOperationRunning = true
            renderChannelSettings()
            lifecycleScope.launch {
                try {
                    operation()
                    Toast.makeText(this@AssistantActivity, success, Toast.LENGTH_SHORT).show()
                } catch (error: CancellationException) {
                    throw error
                } catch (error: Exception) {
                    val message = when ((error as? AiGatewayException)?.errorCode) {
                        "service_channel_busy" -> "서비스 요청이 끝난 뒤 다시 시도하세요."
                        "session_busy" -> "일반 대화의 답변이 끝난 뒤 다시 시도하세요."
                        else -> error.message ?: "채널 설정을 완료하지 못했습니다."
                    }
                    Toast.makeText(this@AssistantActivity, message, Toast.LENGTH_LONG).show()
                } finally {
                    channelOperationRunning = false
                    renderChannelSettings()
                }
            }
        }

        dlg.btnServiceModel.setOnClickListener {
            val items = loadedModels.toList()
            val saved = prefs.getServiceModelSettings()
            val selected = items.indexOfFirst { it.backend == saved.backend && it.id == saved.model }
            AlertDialog.Builder(this)
                .setTitle("서비스 채널 모델")
                .setSingleChoiceItems(items.map { it.displayLabel }.toTypedArray(), selected) { choice, position ->
                    val entry = items[position]
                    val efforts = entry.efforts.ifEmpty { defaultEffortOptions() }
                    val effort = saved.effort?.takeIf { value -> efforts.any { it.value == value } }
                        ?: entry.defaultEffort ?: efforts.firstOrNull()?.value
                    prefs.setServiceModelSettings(ServiceModelSettings(entry.backend, entry.id, effort))
                    renderChannelSettings()
                    choice.dismiss()
                }
                .setNegativeButton("닫기", null)
                .show()
        }

        dlg.btnServiceEffort.setOnClickListener {
            val saved = prefs.getServiceModelSettings()
            val model = loadedModels.firstOrNull { it.backend == saved.backend && it.id == saved.model }
                ?: return@setOnClickListener
            val items = model.efforts.ifEmpty { defaultEffortOptions() }
            AlertDialog.Builder(this)
                .setTitle("서비스 채널 추론 강도")
                .setSingleChoiceItems(items.map { it.label }.toTypedArray(), items.indexOfFirst { it.value == saved.effort }) { choice, position ->
                    prefs.setServiceModelSettings(saved.copy(effort = items[position].value))
                    renderChannelSettings()
                    choice.dismiss()
                }
                .setNegativeButton("닫기", null)
                .show()
        }

        dlg.btnStartServiceChannel.setOnClickListener {
            runChannelOperation("서비스 채널을 시작했습니다.") { MaruiRemoteExecution.start(prefs, restart = false) }
        }
        dlg.btnRestartServiceChannel.setOnClickListener {
            runChannelOperation("서비스 채널을 재시작했습니다.") { MaruiRemoteExecution.start(prefs, restart = true) }
        }

        fun renderModelsAndEfforts() {
            val selectedBackend = prefs.getAssistantBackend()
            val selectedModel = prefs.getAssistantModel()
            dlg.layoutModelList.removeAllViews()
            if (loadedModels.isEmpty()) {
                dlg.tvModelStatus.visibility = View.VISIBLE
            } else {
                dlg.tvModelStatus.visibility = View.GONE
                loadedModels.forEachIndexed { idx, item ->
                    val selected = item.backend == selectedBackend && item.id == selectedModel
                    val row = LinearLayout(this).apply {
                        orientation = LinearLayout.HORIZONTAL
                        gravity = Gravity.CENTER_VERTICAL
                        setPadding(dp(12f), dp(11f), dp(12f), dp(11f))
                        background = roundedBox(
                            fillColor = if (selected) p.surfaceActive else p.surfaceVariant,
                            strokeColor = if (selected) p.assistantAccent else p.border,
                            strokeWidthDp = if (selected) 1.6f else 1f,
                            radiusDp = 12f
                        )
                        layoutParams = LinearLayout.LayoutParams(
                            LinearLayout.LayoutParams.MATCH_PARENT,
                            LinearLayout.LayoutParams.WRAP_CONTENT
                        ).apply {
                            if (idx > 0) topMargin = dp(6f)
                        }
                        setOnClickListener {
                            applyModelOrEffort(selectedEntry = item, newEffort = null)
                            renderModelsAndEfforts()
                        }
                    }
                    val tv = TextView(this).apply {
                        text = item.displayLabel
                        textSize = 14f
                        setTypeface(typeface, if (selected) Typeface.BOLD else Typeface.NORMAL)
                        setTextColor(if (selected) p.assistantAccent else p.textPrimary)
                        layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
                    }
                    row.addView(tv)
                    if (selected) {
                        val checkWrap = LinearLayout(this).apply {
                            gravity = Gravity.CENTER
                            layoutParams = LinearLayout.LayoutParams(dp(22f), dp(22f))
                            background = circleBox(p.assistantAccent)
                        }
                        val iv = ImageView(this).apply {
                            setImageResource(R.drawable.ic_check)
                            setColorFilter(Color.WHITE)
                            layoutParams = LinearLayout.LayoutParams(dp(13f), dp(13f))
                        }
                        checkWrap.addView(iv)
                        row.addView(checkWrap)
                    }
                    dlg.layoutModelList.addView(row)
                }
            }

            populateOptionTable(
                container = dlg.layoutEffortTable,
                options = loadedEfforts,
                selectedValue = prefs.getAssistantReasoningEffort(),
                palette = p
            ) { chosen ->
                applyModelOrEffort(selectedEntry = null, newEffort = chosen.value)
                renderModelsAndEfforts()
            }
            renderChannelSettings()
        }

        val development = DevelopmentModels(this, dlg.developmentModels, aiClient, p)
        fun fetchModelsAndOptions(url: String, key: String, showSuccessToast: Boolean) {
            development.load(url, key)
            dlg.tvModelStatus.visibility = View.VISIBLE
            dlg.tvModelStatus.text = "서버에서 Codex 및 Antigravity 모델을 불러오는 중..."
            val requestId = ++modelRequestId
            lifecycleScope.launch {
                val res = runCatching {
                    aiClient.fetchAllModels(url, key)
                }

                if (requestId != modelRequestId) return@launch
                res.onSuccess { allModels ->
                    loadedModels = allModels
                    val curBackend = prefs.getAssistantBackend()
                    val curModel = prefs.getAssistantModel()
                    val activeEntry = allModels.firstOrNull { it.backend == curBackend && it.id == curModel }
                        ?: allModels.firstOrNull { it.isDefault }
                        ?: allModels.firstOrNull()

                    if (activeEntry != null) {
                        if (curModel.isNullOrBlank() || allModels.none { it.backend == curBackend && it.id == curModel }) {
                            prefs.setAssistantBackend(activeEntry.backend)
                            prefs.setAssistantModel(activeEntry.id)
                        }
                        loadedEfforts = activeEntry.efforts.ifEmpty { defaultEffortOptions() }
                        val savedEffort = prefs.getAssistantReasoningEffort()
                        if (savedEffort.isNullOrBlank() || loadedEfforts.none { it.value.equals(savedEffort, true) }) {
                            val initEffort = activeEntry.defaultEffort ?: loadedEfforts.firstOrNull()?.value
                            prefs.setAssistantReasoningEffort(initEffort)
                        }
                    }

                    val selectedService = prefs.getServiceModelSettings()
                    if (activeEntry != null && allModels.none {
                            it.backend == selectedService.backend && it.id == selectedService.model
                        }) {
                        prefs.setServiceModelSettings(
                            ServiceModelSettings(activeEntry.backend, activeEntry.id, activeEntry.defaultEffort)
                        )
                    } else {
                        prefs.setServiceModelSettings(selectedService)
                    }
                    updateHeaderSubtitle()
                    if (allModels.isEmpty()) {
                        dlg.tvModelStatus.text = "사용 가능한 모델 목록이 비어 있습니다."
                    }
                    renderModelsAndEfforts()
                    if (showSuccessToast) {
                        Toast.makeText(this@AssistantActivity, "Gateway 연결 및 ${allModels.size}개 모델 조회 완료", Toast.LENGTH_SHORT).show()
                    }
                }.onFailure { err ->
                    dlg.tvModelStatus.visibility = View.VISIBLE
                    dlg.tvModelStatus.text = err.message ?: "모델 목록을 불러오지 못했습니다."
                }
                val sessionId = prefs.getAiSessionId(AppPreferences.AI_CHANNEL_ASSISTANT)
                val model = sessionId?.let { runCatching { aiClient.getSessionModel(url, key, it) }.getOrNull() }
                if (requestId == modelRequestId && sessionId == prefs.getAiSessionId(AppPreferences.AI_CHANNEL_ASSISTANT)) {
                    currentConversationModel = model
                    renderChannelSettings()
                }
            }
        }

        dlg.btnSaveGateway.setOnClickListener {
            val url = dlg.etGatewayUrl.text.toString().trim()
            val key = dlg.etGatewayKey.text.toString().trim()
            if (url.isBlank() || key.isBlank()) {
                Toast.makeText(this, "Gateway 주소와 키를 모두 입력해주세요.", Toast.LENGTH_SHORT).show()
                return@setOnClickListener
            }
            if (url != prefs.getAiGatewayUrl() || key != prefs.getAiGatewayKey()) {
                prefs.setAiSessionId(AppPreferences.AI_CHANNEL_ASSISTANT, null)
                prefs.clearServiceConnection()
                currentConversationModel = null
                loadedModels = emptyList()
                AssistantConversation.clear()
            }
            prefs.setAiGatewayUrl(url)
            prefs.saveAiGatewayKey(key)
            renderChannelSettings()
            fetchModelsAndOptions(url, key, showSuccessToast = true)
        }

        dlg.btnClearGateway.setOnClickListener {
            modelRequestId++
            development.clear()
            prefs.clearAiGatewayKey()
            prefs.clearServiceConnection()
            currentConversationModel = null
            prefs.setAiSessionId(AppPreferences.AI_CHANNEL_ASSISTANT, null)
            AssistantConversation.clear()
            dlg.etGatewayKey.setText("")
            loadedModels = emptyList()
            dlg.tvModelStatus.visibility = View.VISIBLE
            dlg.tvModelStatus.text = "Gateway 키가 초기화되었습니다."
            renderModelsAndEfforts()
        }

        dlg.btnResetSession.setOnClickListener {
            fun restart() = runChannelOperation("새 일반 대화를 시작했습니다.") {
                val sessionId = AssistantConversation.restart(this@AssistantActivity)
                val key = requireNotNull(prefs.getAiGatewayKey())
                currentConversationModel = runCatching {
                    aiClient.getSessionModel(prefs.getAiGatewayUrl(), key, sessionId)
                }.getOrNull()
                updateStatusUi("무엇을 도와드릴까요?", "새 대화가 준비되었습니다")
            }
            if (prefs.getAiSessionId(AppPreferences.AI_CHANNEL_ASSISTANT) == null) {
                restart()
            } else {
                AlertDialog.Builder(this)
                    .setTitle("일반 대화를 재시작할까요?")
                    .setMessage("기존 일반 대화와 Gateway 기록이 삭제됩니다.")
                    .setNegativeButton("취소", null)
                    .setPositiveButton("재시작") { _, _ -> restart() }
                    .show()
            }
        }

        dlg.btnCloseAiSettings.setOnClickListener { dialog.dismiss() }
        dialog.setOnDismissListener {
            if (!isFinishing && !isDestroyed && isVoiceMode() && !isThinking && !isListening) {
                userStoppedManually = false
                silentRetryCount = 0
                ensurePermissionAndListen()
            }
        }

        renderModelsAndEfforts()
        val existingKey = prefs.getAiGatewayKey()
        if (!existingKey.isNullOrBlank()) {
            fetchModelsAndOptions(prefs.getAiGatewayUrl(), existingKey, showSuccessToast = false)
        }
        dialog.show()
    }

    private fun populateOptionTable(
        container: LinearLayout,
        options: List<AiOptionItem>,
        selectedValue: String?,
        palette: MaruiPalette,
        onClick: (AiOptionItem) -> Unit
    ) {
        container.removeAllViews()
        if (options.isEmpty()) return

        val outerRadiusPx = dp(12f).toFloat()
        val strokePx = dp(1f).coerceAtLeast(1)
        container.background = roundedBox(palette.border, palette.border, 1f, 12f)
        container.setPadding(strokePx, strokePx, strokePx, strokePx)

        val rows = if (options.size <= 4) listOf(options) else options.chunked(3)
        val lastRowIndex = rows.lastIndex

        rows.forEachIndexed { rowIndex, rowItems ->
            if (rowIndex > 0) {
                container.addView(View(this).apply {
                    layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, strokePx)
                    setBackgroundColor(palette.border)
                })
            }
            val rowLayout = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                )
            }
            val lastColIndex = rowItems.lastIndex
            rowItems.forEachIndexed { colIndex, item ->
                if (colIndex > 0) {
                    rowLayout.addView(View(this).apply {
                        layoutParams = LinearLayout.LayoutParams(strokePx, LinearLayout.LayoutParams.MATCH_PARENT)
                        setBackgroundColor(palette.border)
                    })
                }
                val selected = item.value.equals(selectedValue, ignoreCase = true)
                val tl = if (rowIndex == 0 && colIndex == 0) outerRadiusPx else 0f
                val tr = if (rowIndex == 0 && colIndex == lastColIndex) outerRadiusPx else 0f
                val br = if (rowIndex == lastRowIndex && colIndex == lastColIndex) outerRadiusPx else 0f
                val bl = if (rowIndex == lastRowIndex && colIndex == 0) outerRadiusPx else 0f

                val cellBg = GradientDrawable().apply {
                    shape = GradientDrawable.RECTANGLE
                    cornerRadii = floatArrayOf(tl, tl, tr, tr, br, br, bl, bl)
                    setColor(if (selected) palette.assistantAccent else palette.surfaceVariant)
                }

                val cell = TextView(this).apply {
                    text = localizeEffortLabel(item.label)
                    textSize = 13f
                    gravity = Gravity.CENTER
                    maxLines = 1
                    ellipsize = TextUtils.TruncateAt.END
                    setTypeface(typeface, if (selected) Typeface.BOLD else Typeface.NORMAL)
                    setTextColor(if (selected) Color.WHITE else palette.textPrimary)
                    background = cellBg
                    layoutParams = LinearLayout.LayoutParams(0, dp(44f), 1f)
                    setPadding(dp(4f), 0, dp(4f), 0)
                    setOnClickListener { onClick(item) }
                }
                rowLayout.addView(cell)
            }
            container.addView(rowLayout)
        }
    }

    @SuppressLint("MissingPermission")
    private fun runMicHardwareTest(buttonView: TextView) {
        val granted = ContextCompat.checkSelfPermission(
            this, Manifest.permission.RECORD_AUDIO
        ) == PackageManager.PERMISSION_GRANTED
        if (!granted) {
            Toast.makeText(this, "마이크 권한이 필요합니다.", Toast.LENGTH_SHORT).show()
            audioPermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
            return
        }

        buttonView.isEnabled = false
        buttonView.text = "녹음 중... 말씀해 보세요 (3초)"

        lifecycleScope.launch {
            val result = kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
                val sampleRate = 16000
                val durationSec = 3
                val totalSamples = sampleRate * durationSec
                val minBuf = AudioRecord.getMinBufferSize(
                    sampleRate,
                    AudioFormat.CHANNEL_IN_MONO,
                    AudioFormat.ENCODING_PCM_16BIT
                ).coerceAtLeast(2048)

                val recorder = AudioRecord(
                    MediaRecorder.AudioSource.MIC,
                    sampleRate,
                    AudioFormat.CHANNEL_IN_MONO,
                    AudioFormat.ENCODING_PCM_16BIT,
                    minBuf * 2
                )
                if (recorder.state != AudioRecord.STATE_INITIALIZED) {
                    recorder.release()
                    return@withContext Triple<ShortArray?, Int, Int>(null, -1, -1)
                }

                val pcm = ShortArray(totalSamples)
                var offset = 0
                var maxPeak = 0
                var sumAbs = 0L
                var validCount = 0
                val skipSamples = sampleRate / 3 // skip initial 0.33s mic startup pop
                try {
                    recorder.startRecording()
                    while (offset < totalSamples) {
                        val toRead = (totalSamples - offset).coerceAtMost(minBuf / 2)
                        val read = recorder.read(pcm, offset, toRead)
                        if (read <= 0) break
                        for (i in offset until (offset + read)) {
                            if (i >= skipSamples) {
                                val amp = kotlin.math.abs(pcm[i].toInt())
                                if (amp > maxPeak) maxPeak = amp
                                sumAbs += amp
                                validCount++
                            }
                        }
                        offset += read
                    }
                    recorder.stop()
                } finally {
                    recorder.release()
                }
                val avgAmp = if (validCount > 0) (sumAbs / validCount).toInt() else 0
                Triple(pcm.copyOf(offset), maxPeak, avgAmp)
            }

            val (recorded, peak, avgAmp) = result
            if (recorded == null || recorded.isEmpty()) {
                buttonView.text = "마이크 초기화 실패 (하드웨어 없음)"
                buttonView.isEnabled = true
                return@launch
            }

            val audioMgr = getSystemService(AUDIO_SERVICE) as? android.media.AudioManager
            val curVol = audioMgr?.getStreamVolume(android.media.AudioManager.STREAM_MUSIC) ?: -1
            val maxVol = audioMgr?.getStreamMaxVolume(android.media.AudioManager.STREAM_MUSIC) ?: -1
            if (curVol == 0 && maxVol > 0) {
                audioMgr?.setStreamVolume(android.media.AudioManager.STREAM_MUSIC, (maxVol * 2) / 3, 0)
            }

            buttonView.text = "재생 중... (최대:$peak / 평균:$avgAmp / 볼륨:$curVol/$maxVol)"

            kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
                val sampleRate = 16000
                val minOut = AudioTrack.getMinBufferSize(
                    sampleRate,
                    AudioFormat.CHANNEL_OUT_MONO,
                    AudioFormat.ENCODING_PCM_16BIT
                ).coerceAtLeast(2048)

                val track = AudioTrack.Builder()
                    .setAudioAttributes(
                        AudioAttributes.Builder()
                            .setUsage(AudioAttributes.USAGE_MEDIA)
                            .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                            .build()
                    )
                    .setAudioFormat(
                        AudioFormat.Builder()
                            .setSampleRate(sampleRate)
                            .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                            .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                            .build()
                    )
                    .setBufferSizeInBytes(minOut.coerceAtLeast(recorded.size * 2))
                    .setTransferMode(AudioTrack.MODE_STATIC)
                    .build()

                try {
                    track.write(recorded, 0, recorded.size)
                    track.play()
                    Thread.sleep(3200L)
                    track.stop()
                } finally {
                    track.release()
                }
            }

            buttonView.text = "완료 (최대:$peak / 평균:$avgAmp) · 다시 하기"
            buttonView.isEnabled = true
        }
    }

    private fun defaultEffortOptions(): List<AiOptionItem> = listOf(
        AiOptionItem("low", "낮음"),
        AiOptionItem("medium", "보통"),
        AiOptionItem("high", "높음")
    )

    private fun localizeEffortLabel(raw: String): String = when (raw.lowercase().trim()) {
        "none", "minimal", "off" -> "최소"
        "low" -> "낮음"
        "medium", "med", "default" -> "보통"
        "high" -> "높음"
        "max", "xhigh" -> "최대"
        else -> raw
    }

    private fun applyTheme() {
        val p = paletteFor(prefs.getThemeId())
        binding.rootLayout.setBackgroundColor(p.background)

        binding.btnBack.background = circleBox(p.surface, p.border, 1f)
        binding.ivBack.setColorFilter(p.textPrimary)
        binding.tvHeaderSubtitle.setTextColor(p.textSecondary)

        binding.btnAssistantRoutines.background = circleBox(p.surface, p.border, 1f)
        binding.ivAssistantRoutines.setColorFilter(p.textPrimary)


        binding.btnAssistantSettings.background = circleBox(p.surface, p.border, 1f)
        binding.ivAssistantSettings.setColorFilter(p.textPrimary)

        binding.outerOrb.background = circleBox(withAlpha(p.assistantAccent, 0.10f))
        binding.midOrb.background = circleBox(withAlpha(p.assistantAccent, 0.18f))
        binding.innerOrb.background = circleBox(withAlpha(p.assistantAccent, 0.28f))
        binding.ivAiStar.setColorFilter(p.assistantAccent)

        binding.tvHeroStatus.setTextColor(p.textPrimary)
        binding.cardHeroTranscript.background = roundedBox(p.surface, p.border, 1f, 18f)
        binding.tvHeroTranscript.setTextColor(p.textSecondary)

        binding.layoutLiveStatusBar.background = roundedBox(p.surface, p.border, 1f, 16f)
        binding.tvLiveStatusText.setTextColor(p.textSecondary)

        binding.etPromptInput.background = roundedBox(p.surface, p.border, 1f, 22f)
        binding.etPromptInput.setTextColor(p.textPrimary)
        binding.etPromptInput.setHintTextColor(p.textMuted)

        updateVoiceButtonUi()
    }
}
