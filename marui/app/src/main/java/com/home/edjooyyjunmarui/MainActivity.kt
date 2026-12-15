package com.home.edjooyyjunmarui

import android.Manifest
import android.animation.ObjectAnimator
import android.animation.ValueAnimator
import android.app.Dialog
import android.content.Intent
import android.graphics.Color
import android.graphics.drawable.ColorDrawable
import android.net.Uri
import android.os.Bundle
import android.provider.DocumentsContract
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.Window
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.lifecycle.lifecycleScope
import com.home.edjooyyjunmarui.assistant.AssistantActivity
import com.home.edjooyyjunmarui.data.AppPreferences
import com.home.edjooyyjunmarui.data.MaruiBackup
import com.home.edjooyyjunmarui.data.WeatherInfo
import com.home.edjooyyjunmarui.data.WeatherRepository
import com.home.edjooyyjunmarui.databinding.ActivityMainBinding
import com.home.edjooyyjunmarui.databinding.DialogThemeSettingsBinding
import com.home.edjooyyjunmarui.monitor.MonitorActivity
import com.home.edjooyyjunmarui.schedule.ScheduleManager
import com.home.edjooyyjunmarui.smarthome.SmartHomeActivity
import com.home.edjooyyjunmarui.ui.common.BaseMaruiActivity
import com.home.edjooyyjunmarui.ui.common.applyFadeTransition
import com.home.edjooyyjunmarui.ui.common.enableImmersiveFullscreen
import com.home.edjooyyjunmarui.ui.common.weatherIconRes
import com.home.edjooyyjunmarui.ui.theme.MARUI_ACCENT_PRESETS
import com.home.edjooyyjunmarui.ui.theme.MaruiPalette
import com.home.edjooyyjunmarui.ui.theme.MaruiThemeConfig
import com.home.edjooyyjunmarui.ui.theme.MaruiThemeId
import com.home.edjooyyjunmarui.ui.theme.circleBox
import com.home.edjooyyjunmarui.ui.theme.contrastTextFor
import com.home.edjooyyjunmarui.ui.theme.dp
import com.home.edjooyyjunmarui.ui.theme.paletteFor
import com.home.edjooyyjunmarui.ui.theme.roundedBox
import com.home.edjooyyjunmarui.ui.theme.withAlpha
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.util.Locale

class MainActivity : BaseMaruiActivity() {

    private lateinit var binding: ActivityMainBinding
    private lateinit var prefs: AppPreferences
    private var currentThemeId: MaruiThemeId = MaruiThemeId.IOS_DARK
    private var isMicListening: Boolean = true
    private var clockJob: Job? = null
    private val waveAnimators = mutableListOf<ObjectAnimator>()

    private val locationPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) {
        loadWeather(forceRefresh = true)
    }

    private val exportBackupLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        val uri = result.data?.data ?: return@registerForActivityResult
        if (result.resultCode == RESULT_OK) exportBackup(uri)
    }

    private val importBackupLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        val uri = result.data?.data ?: return@registerForActivityResult
        if (result.resultCode == RESULT_OK) readBackup(uri)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableImmersiveFullscreen()
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)

        prefs = AppPreferences(this)
        ScheduleManager.rescheduleAll(this)
        currentThemeId = prefs.getThemeId()
        isMicListening = prefs.isMicListening()

        setupClicks()
        applyTheme(currentThemeId)
        updateWeatherUi(WeatherRepository.getCachedOrDefault())

        locationPermissionLauncher.launch(
            arrayOf(
                Manifest.permission.ACCESS_COARSE_LOCATION,
                Manifest.permission.ACCESS_FINE_LOCATION
            )
        )
        loadWeather(forceRefresh = false)
    }

    override fun onResume() {
        super.onResume()
        enableImmersiveFullscreen()
        val savedTheme = prefs.getThemeId()
        if (savedTheme != currentThemeId) {
            currentThemeId = savedTheme
            applyTheme(currentThemeId)
        }
        startClock()
        updateVoiceBarUi()
    }

    override fun onPause() {
        super.onPause()
        clockJob?.cancel()
        stopWaveAnimation()
    }

    private fun setupClicks() {
        binding.btnMainSettings.setOnClickListener {
            showThemeSettingsDialog()
        }
        binding.layoutWeatherSummary.setOnClickListener {
            loadWeather(forceRefresh = true)
        }
        binding.cardSmartHome.setOnClickListener {
            startActivity(Intent(this, SmartHomeActivity::class.java))
            applyFadeTransition(isClosing = false)
        }
        binding.cardAssistant.setOnClickListener {
            startActivity(Intent(this, AssistantActivity::class.java))
            applyFadeTransition(isClosing = false)
        }
        binding.cardMonitor.setOnClickListener {
            startActivity(Intent(this, MonitorActivity::class.java))
            applyFadeTransition(isClosing = false)
        }
        binding.layoutVoiceBar.setOnClickListener {
            isMicListening = !isMicListening
            prefs.setMicListening(isMicListening)
            updateVoiceBarUi()
        }
    }

    private fun startClock() {
        clockJob?.cancel()
        clockJob = lifecycleScope.launch {
            val timeFmt = DateTimeFormatter.ofPattern("HH:mm")
            val dateFmt = DateTimeFormatter.ofPattern("M월 d일 EEEE", Locale.KOREA)
            while (isActive) {
                val now = LocalDateTime.now()
                binding.tvClock.text = now.format(timeFmt)
                binding.tvDate.text = now.format(dateFmt)
                delay(1000L)
            }
        }
    }

    private fun loadWeather(forceRefresh: Boolean) {
        lifecycleScope.launch {
            val info = WeatherRepository.fetchCurrentWeather(this@MainActivity, forceRefresh)
            updateWeatherUi(info)
        }
    }

    private fun updateWeatherUi(weather: WeatherInfo) {
        binding.ivWeatherIcon.setImageResource(weatherIconRes(weather.conditionType))
        binding.tvWeatherTemp.text = "${weather.temperatureC}°"
        binding.tvWeatherLocation.text = "${weather.conditionText} · ${weather.locationName}"
    }

    private fun applyTheme(themeId: MaruiThemeId) {
        val p = paletteFor(themeId)
        binding.rootLayout.setBackgroundColor(p.background)

        binding.tvHomeTitle.setTextColor(p.smartHomeAccent)
        binding.tvHomeSubtitle.setTextColor(p.textSecondary)
        binding.btnMainSettings.background = circleBox(p.surface, p.border, 1f)
        binding.ivMainSettings.setColorFilter(p.textPrimary)

        binding.tvClock.setTextColor(p.textPrimary)
        binding.tvDate.setTextColor(p.textSecondary)
        binding.ivWeatherIcon.setColorFilter(p.monitorAccent)
        binding.tvWeatherTemp.setTextColor(p.textPrimary)
        binding.tvWeatherLocation.setTextColor(p.textSecondary)

        // SmartHome Card
        binding.cardSmartHome.background = roundedBox(p.surface, p.border, 1f, 24f)
        binding.iconBoxSmartHome.background = roundedBox(p.surfaceVariant, radiusDp = 16f)
        binding.ivSmartHome.setColorFilter(p.smartHomeAccent)
        binding.tvSmartHomeTitle.setTextColor(p.textPrimary)
        binding.tvSmartHomeSub.setTextColor(p.textSecondary)
        binding.ivSmartHomeArrow.setColorFilter(p.smartHomeAccent)

        // Assistant Card
        binding.cardAssistant.background = roundedBox(p.surface, p.border, 1f, 24f)
        binding.iconBoxAssistant.background = roundedBox(p.surfaceVariant, radiusDp = 16f)
        binding.ivAssistant.setColorFilter(p.assistantAccent)
        binding.tvAssistantTitle.setTextColor(p.textPrimary)
        binding.tvAssistantSub.setTextColor(p.textSecondary)
        binding.ivAssistantArrow.setColorFilter(p.assistantAccent)

        // Monitor Card
        binding.cardMonitor.background = roundedBox(p.surface, p.border, 1f, 24f)
        binding.iconBoxMonitor.background = roundedBox(p.surfaceVariant, radiusDp = 16f)
        binding.ivMonitor.setColorFilter(p.monitorAccent)
        binding.tvMonitorTitle.setTextColor(p.textPrimary)
        binding.tvMonitorSub.setTextColor(p.textSecondary)
        binding.ivMonitorArrow.setColorFilter(p.monitorAccent)

        updateVoiceBarUi(p)
    }

    private fun updateVoiceBarUi(palette: MaruiPalette = paletteFor(currentThemeId)) {
        val activeColor = if (isMicListening) palette.smartHomeAccent else palette.textMuted
        binding.layoutVoiceBar.background = roundedBox(
            fillColor = if (isMicListening) palette.smartHomeAccentSoft else palette.surface,
            strokeColor = if (isMicListening) withAlpha(palette.smartHomeAccent, 0.35f) else palette.border,
            strokeWidthDp = 1f,
            radiusDp = 22f
        )
        binding.ivMic.setImageResource(if (isMicListening) R.drawable.ic_mic else R.drawable.ic_mic_off)
        binding.ivMic.setColorFilter(activeColor)
        binding.tvVoiceTitle.text = if (isMicListening) "음성 호출 대기 중" else "음성 대기 일시 정지"
        binding.tvVoiceTitle.setTextColor(activeColor)
        binding.tvVoiceSub.text = if (isMicListening) "호출어를 듣고 있어요 · 탭하여 끄기" else "탭하여 다시 듣기 시작"
        binding.tvVoiceSub.setTextColor(palette.textSecondary)

        val bars = listOf(
            binding.waveBar1, binding.waveBar2, binding.waveBar3,
            binding.waveBar4, binding.waveBar5, binding.waveBar6, binding.waveBar7
        )
        bars.forEach { bar ->
            bar.background = roundedBox(activeColor, radiusDp = 8f)
        }

        if (isMicListening) {
            startWaveAnimation(bars)
        } else {
            stopWaveAnimation()
            bars.forEach { it.scaleY = 0.25f }
        }
    }

    private fun startWaveAnimation(bars: List<View>) {
        stopWaveAnimation()
        val durations = listOf(620L, 500L, 740L, 460L, 680L, 540L, 600L)
        bars.forEachIndexed { idx, view ->
            val animator = ObjectAnimator.ofFloat(view, View.SCALE_Y, 0.35f, 1.0f).apply {
                duration = durations[idx % durations.size]
                repeatMode = ValueAnimator.REVERSE
                repeatCount = ValueAnimator.INFINITE
                startDelay = (idx * 70L)
                start()
            }
            waveAnimators.add(animator)
        }
    }

    private fun stopWaveAnimation() {
        waveAnimators.forEach { it.cancel() }
        waveAnimators.clear()
    }

    private fun backupPicker(action: String): Intent = Intent(action).apply {
        addCategory(Intent.CATEGORY_OPENABLE)
        type = "application/json"
        putExtra(
            DocumentsContract.EXTRA_INITIAL_URI,
            DocumentsContract.buildDocumentUri("com.android.externalstorage.documents", "primary:Documents")
        )
        if (action == Intent.ACTION_CREATE_DOCUMENT) {
            val stamp = LocalDateTime.now().format(DateTimeFormatter.ofPattern("yyyy-MM-dd-HHmmss", Locale.ROOT))
            putExtra(Intent.EXTRA_TITLE, "marui-backup-$stamp.json")
        }
    }

    private fun exportBackup(uri: Uri) {
        lifecycleScope.launch {
            val result = withContext(Dispatchers.IO) {
                runCatching { MaruiBackup.write(applicationContext, uri) }
            }
            val message = if (result.isSuccess) "마루이 백업을 저장했습니다." else "백업 파일을 저장하지 못했습니다."
            Toast.makeText(this@MainActivity, message, Toast.LENGTH_LONG).show()
        }
    }

    private fun readBackup(uri: Uri) {
        lifecycleScope.launch {
            val settings = withContext(Dispatchers.IO) {
                runCatching { MaruiBackup.read(applicationContext, uri) }
            }.getOrElse {
                Toast.makeText(this@MainActivity, "올바른 마루이 백업 파일을 선택해 주세요.", Toast.LENGTH_LONG).show()
                return@launch
            }
            AlertDialog.Builder(this@MainActivity)
                .setTitle("마루이 백업 복원")
                .setMessage("이 파일의 설정으로 현재 설정, 루틴, 예약을 덮어씁니다. 현재 연동 키는 그대로 유지됩니다.")
                .setNegativeButton("취소", null)
                .setPositiveButton("복원") { _, _ -> restoreBackup(settings) }
                .show()
        }
    }

    private fun restoreBackup(settings: JSONObject) {
        lifecycleScope.launch {
            val result = withContext(Dispatchers.IO) {
                runCatching { MaruiBackup.restore(applicationContext, settings) }
            }
            if (result.isFailure) {
                Toast.makeText(this@MainActivity, "백업을 복원하지 못했습니다.", Toast.LENGTH_LONG).show()
                return@launch
            }
            MaruiThemeConfig.customAccentColor = prefs.getCustomAccentColor()
            currentThemeId = prefs.getThemeId()
            isMicListening = prefs.isMicListening()
            applyTheme(currentThemeId)
            resetStandbyTimer()
            loadWeather(forceRefresh = true)
            Toast.makeText(this@MainActivity, "마루이 설정을 복원했습니다.", Toast.LENGTH_LONG).show()
        }
    }

    private fun showThemeSettingsDialog() {
        val dialog = Dialog(this)
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE)
        val dlgBinding = DialogThemeSettingsBinding.inflate(layoutInflater)
        dialog.setContentView(dlgBinding.root)
        dialog.window?.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        dialog.window?.setLayout(
            (resources.displayMetrics.widthPixels * 0.92f).toInt(),
            ViewGroup.LayoutParams.WRAP_CONTENT
        )

        fun renderDialog() {
            val p = paletteFor(currentThemeId)
            dlgBinding.dialogRoot.background = roundedBox(p.background, p.border, 1f, 26f)
            dlgBinding.tvDialogTitle.setTextColor(p.textPrimary)
            dlgBinding.tvDialogSubtitle.setTextColor(p.textSecondary)
            dlgBinding.btnClose.background = circleBox(p.surface, p.border, 1f)
            dlgBinding.ivClose.setColorFilter(p.textPrimary)
            dlgBinding.tvStandbySectionTitle.setTextColor(p.textPrimary)
            dlgBinding.tvAccentSectionTitle.setTextColor(p.textPrimary)
            dlgBinding.tvThemeSectionTitle.setTextColor(p.textPrimary)
            dlgBinding.tvBackupSectionTitle.setTextColor(p.textPrimary)
            dlgBinding.tvBackupHint.setTextColor(p.textSecondary)
            listOf(dlgBinding.btnExportBackup, dlgBinding.btnImportBackup).forEach { button ->
                button.setTextColor(p.textPrimary)
                button.background = roundedBox(p.surface, p.border, 1f, 12f)
            }

            // Standby timeout table (2 rows x 3 columns)
            val standbyChoices = listOf(
                0 to "사용 안 함",
                30 to "30초",
                60 to "1분",
                180 to "3분",
                300 to "5분",
                600 to "10분"
            )
            val currentStandbySec = prefs.getStandbyTimeoutSec()
            val standbyContainer = dlgBinding.layoutStandbyOptions
            standbyContainer.removeAllViews()
            val outerRadiusPx = dp(12f).toFloat()
            val strokePx = dp(1f).coerceAtLeast(1)
            standbyContainer.background = roundedBox(p.border, p.border, 1f, 12f)
            standbyContainer.setPadding(strokePx, strokePx, strokePx, strokePx)
            val rows = standbyChoices.chunked(3)
            rows.forEachIndexed { rIdx, rowItems ->
                if (rIdx > 0) {
                    standbyContainer.addView(View(this).apply {
                        layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, strokePx)
                        setBackgroundColor(p.border)
                    })
                }
                val rowLayout = LinearLayout(this).apply {
                    orientation = LinearLayout.HORIZONTAL
                    layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.MATCH_PARENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT
                    )
                }
                rowItems.forEachIndexed { cIdx, (sec, label) ->
                    if (cIdx > 0) {
                        rowLayout.addView(View(this).apply {
                            layoutParams = LinearLayout.LayoutParams(strokePx, LinearLayout.LayoutParams.MATCH_PARENT)
                            setBackgroundColor(p.border)
                        })
                    }
                    val selected = sec == currentStandbySec
                    val tl = if (rIdx == 0 && cIdx == 0) outerRadiusPx else 0f
                    val tr = if (rIdx == 0 && cIdx == rowItems.lastIndex) outerRadiusPx else 0f
                    val br = if (rIdx == rows.lastIndex && cIdx == rowItems.lastIndex) outerRadiusPx else 0f
                    val bl = if (rIdx == rows.lastIndex && cIdx == 0) outerRadiusPx else 0f
                    val cellBg = android.graphics.drawable.GradientDrawable().apply {
                        shape = android.graphics.drawable.GradientDrawable.RECTANGLE
                        cornerRadii = floatArrayOf(tl, tl, tr, tr, br, br, bl, bl)
                        setColor(if (selected) p.smartHomeAccent else p.surface)
                    }
                    val cell = TextView(this).apply {
                        text = label
                        textSize = 13f
                        gravity = Gravity.CENTER
                        setTypeface(typeface, if (selected) android.graphics.Typeface.BOLD else android.graphics.Typeface.NORMAL)
                        setTextColor(if (selected) p.chipSelectedText else p.textPrimary)
                        background = cellBg
                        layoutParams = LinearLayout.LayoutParams(0, dp(42f), 1f)
                        setOnClickListener {
                            prefs.setStandbyTimeoutSec(sec)
                            resetStandbyTimer()
                            renderDialog()
                        }
                    }
                    rowLayout.addView(cell)
                }
                standbyContainer.addView(rowLayout)
            }

            // Accent color presets (2 rows x 6 columns)
            val currentAccent = prefs.getCustomAccentColor()
            dlgBinding.layoutAccentSwatches.removeAllViews()
            MARUI_ACCENT_PRESETS.chunked(6).forEachIndexed { rowIdx, presetRow ->
                val rowView = LinearLayout(this).apply {
                    orientation = LinearLayout.HORIZONTAL
                    gravity = Gravity.CENTER_VERTICAL
                    layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.MATCH_PARENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT
                    ).apply {
                        if (rowIdx > 0) topMargin = dp(10f)
                    }
                }
                presetRow.forEach { preset ->
                    val isSelected = preset.color == currentAccent
                    val cellCol = LinearLayout(this).apply {
                        orientation = LinearLayout.VERTICAL
                        gravity = Gravity.CENTER
                        layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
                        setOnClickListener {
                            prefs.setCustomAccentColor(preset.color)
                            applyTheme(currentThemeId)
                            renderDialog()
                        }
                    }
                    val fillColor = preset.color ?: p.surfaceVariant
                    val dot = LinearLayout(this).apply {
                        gravity = Gravity.CENTER
                        layoutParams = LinearLayout.LayoutParams(dp(38f), dp(38f))
                        background = circleBox(
                            fillColor = fillColor,
                            strokeColor = if (isSelected) p.textPrimary else p.border,
                            strokeWidthDp = if (isSelected) 2.2f else 1f
                        )
                    }
                    if (isSelected) {
                        val check = ImageView(this).apply {
                            setImageResource(R.drawable.ic_check)
                            setColorFilter(if (preset.color != null) contrastTextFor(preset.color) else p.textPrimary)
                            layoutParams = LinearLayout.LayoutParams(dp(18f), dp(18f))
                        }
                        dot.addView(check)
                    } else if (preset.color == null) {
                        val tvDef = TextView(this).apply {
                            text = "기본"
                            textSize = 10f
                            setTypeface(typeface, android.graphics.Typeface.BOLD)
                            setTextColor(p.textSecondary)
                        }
                        dot.addView(tvDef)
                    }
                    val label = TextView(this).apply {
                        text = preset.name
                        textSize = 10f
                        setTextColor(if (isSelected) p.textPrimary else p.textSecondary)
                        layoutParams = LinearLayout.LayoutParams(
                            LinearLayout.LayoutParams.WRAP_CONTENT,
                            LinearLayout.LayoutParams.WRAP_CONTENT
                        ).apply { topMargin = dp(3f) }
                    }
                    cellCol.addView(dot)
                    cellCol.addView(label)
                    rowView.addView(cellCol)
                }
                dlgBinding.layoutAccentSwatches.addView(rowView)
            }

            dlgBinding.viewCustomHexPreview.background = circleBox(p.smartHomeAccent, p.border, 1f)
            dlgBinding.etCustomAccentHex.background = roundedBox(p.surfaceVariant, p.border, 1f, 10f)
            dlgBinding.etCustomAccentHex.setTextColor(p.textPrimary)
            dlgBinding.etCustomAccentHex.setHintTextColor(p.textMuted)
            if (currentAccent != null && dlgBinding.etCustomAccentHex.text.isNullOrBlank()) {
                dlgBinding.etCustomAccentHex.setText(String.format("#%06X", 0xFFFFFF and currentAccent))
            }
            dlgBinding.btnApplyCustomAccent.background = roundedBox(p.smartHomeAccent, radiusDp = 10f)
            dlgBinding.btnApplyCustomAccent.setTextColor(p.chipSelectedText)
            dlgBinding.btnApplyCustomAccent.setOnClickListener {
                val raw = dlgBinding.etCustomAccentHex.text.toString().trim()
                val normalized = if (raw.startsWith("#")) raw else "#$raw"
                val parsed = runCatching { Color.parseColor(normalized) }.getOrNull()
                if (parsed == null) {
                    Toast.makeText(this, "올바른 HEX 색상을 입력하세요 (예: #2563EB)", Toast.LENGTH_SHORT).show()
                } else {
                    prefs.setCustomAccentColor(parsed)
                    applyTheme(currentThemeId)
                    renderDialog()
                }
            }

            dlgBinding.layoutThemeList.removeAllViews()
            MaruiThemeId.entries.forEachIndexed { index, option ->
                val optPalette = paletteFor(option)
                val selected = option == currentThemeId

                val row = LinearLayout(this).apply {
                    orientation = LinearLayout.HORIZONTAL
                    gravity = Gravity.CENTER_VERTICAL
                    setPadding(dp(14f), dp(12f), dp(14f), dp(12f))
                    background = roundedBox(
                        fillColor = if (selected) p.surfaceActive else p.surface,
                        strokeColor = if (selected) p.smartHomeAccent else p.border,
                        strokeWidthDp = if (selected) 2f else 1f,
                        radiusDp = 18f
                    )
                    layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.MATCH_PARENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT
                    ).apply {
                        if (index > 0) topMargin = dp(10f)
                    }
                    setOnClickListener {
                        currentThemeId = option
                        prefs.setThemeId(option)
                        applyTheme(option)
                        renderDialog()
                    }
                }

                // Swatch box
                val swatch = LinearLayout(this).apply {
                    orientation = LinearLayout.HORIZONTAL
                    gravity = Gravity.CENTER
                    layoutParams = LinearLayout.LayoutParams(dp(44f), dp(44f))
                    background = roundedBox(optPalette.background, optPalette.border, 1f, 12f)
                }
                listOf(
                    optPalette.smartHomeAccent,
                    optPalette.assistantAccent,
                    optPalette.monitorAccent
                ).forEachIndexed { dotIdx, dotColor ->
                    val dot = View(this).apply {
                        layoutParams = LinearLayout.LayoutParams(dp(8f), dp(8f)).apply {
                            if (dotIdx > 0) marginStart = dp(3f)
                        }
                        background = circleBox(dotColor)
                    }
                    swatch.addView(dot)
                }
                row.addView(swatch)

                // Labels
                val textCol = LinearLayout(this).apply {
                    orientation = LinearLayout.VERTICAL
                    layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f).apply {
                        marginStart = dp(14f)
                    }
                }
                val tvName = TextView(this).apply {
                    text = option.displayName
                    textSize = 15f
                    setTypeface(typeface, android.graphics.Typeface.BOLD)
                    setTextColor(p.textPrimary)
                }
                val tvSub = TextView(this).apply {
                    text = option.subtitle
                    textSize = 12f
                    setTextColor(p.textSecondary)
                }
                textCol.addView(tvName)
                textCol.addView(tvSub)
                row.addView(textCol)

                if (selected) {
                    val checkWrap = LinearLayout(this).apply {
                        gravity = Gravity.CENTER
                        layoutParams = LinearLayout.LayoutParams(dp(26f), dp(26f))
                        background = circleBox(p.smartHomeAccent)
                    }
                    val ivCheck = ImageView(this).apply {
                        setImageResource(R.drawable.ic_check)
                        setColorFilter(p.chipSelectedText)
                        layoutParams = LinearLayout.LayoutParams(dp(15f), dp(15f))
                    }
                    checkWrap.addView(ivCheck)
                    row.addView(checkWrap)
                }

                dlgBinding.layoutThemeList.addView(row)
            }
        }

        dlgBinding.btnClose.setOnClickListener { dialog.dismiss() }
        dlgBinding.btnExportBackup.setOnClickListener {
            dialog.dismiss()
            exportBackupLauncher.launch(backupPicker(Intent.ACTION_CREATE_DOCUMENT))
        }
        dlgBinding.btnImportBackup.setOnClickListener {
            dialog.dismiss()
            importBackupLauncher.launch(backupPicker(Intent.ACTION_OPEN_DOCUMENT))
        }
        renderDialog()
        dialog.show()
    }
}
