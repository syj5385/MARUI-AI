package com.home.edjooyyjunmarui.monitor

import android.animation.ObjectAnimator
import android.animation.ValueAnimator
import android.app.Dialog
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.ColorDrawable
import android.os.Bundle
import android.text.TextUtils
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.Window
import android.view.animation.LinearInterpolator
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.lifecycleScope
import com.home.edjooyyjunmarui.R
import com.home.edjooyyjunmarui.data.AppPreferences
import com.home.edjooyyjunmarui.data.BoundTempSensor
import com.home.edjooyyjunmarui.data.WeatherInfo
import com.home.edjooyyjunmarui.data.WeatherRepository
import com.home.edjooyyjunmarui.databinding.ActivityMonitorBinding
import com.home.edjooyyjunmarui.databinding.DialogDeviceControllerBinding
import com.home.edjooyyjunmarui.databinding.DialogMonitorSettingsBinding
import com.home.edjooyyjunmarui.databinding.DialogTempSensorPickerBinding
import com.home.edjooyyjunmarui.databinding.DialogWeatherLocationBinding
import com.home.edjooyyjunmarui.databinding.DialogWidgetSettingsBinding
import com.home.edjooyyjunmarui.routine.RoutineExecutor
import com.home.edjooyyjunmarui.routine.formatRoutineStartTime
import com.home.edjooyyjunmarui.smarthome.data.DeviceCategory
import com.home.edjooyyjunmarui.smarthome.data.DeviceControlState
import com.home.edjooyyjunmarui.smarthome.data.DustDeviceInfo
import com.home.edjooyyjunmarui.smarthome.data.HumidityDeviceInfo
import com.home.edjooyyjunmarui.smarthome.data.ProviderType
import com.home.edjooyyjunmarui.smarthome.data.SmartHomeDevice
import com.home.edjooyyjunmarui.smarthome.data.SmartHomeRepository
import com.home.edjooyyjunmarui.smarthome.data.SmartThingsProvider
import com.home.edjooyyjunmarui.smarthome.data.TemperatureDeviceInfo
import com.home.edjooyyjunmarui.ui.common.BaseMaruiActivity
import com.home.edjooyyjunmarui.ui.common.applyFadeTransition
import com.home.edjooyyjunmarui.ui.common.deviceIconRes
import com.home.edjooyyjunmarui.ui.common.enableImmersiveFullscreen
import com.home.edjooyyjunmarui.ui.common.routineIconRes
import com.home.edjooyyjunmarui.ui.common.weatherIconRes
import com.home.edjooyyjunmarui.ui.theme.MaruiPalette
import com.home.edjooyyjunmarui.ui.theme.circleBox
import com.home.edjooyyjunmarui.ui.theme.dp
import com.home.edjooyyjunmarui.ui.theme.paletteFor
import com.home.edjooyyjunmarui.ui.theme.roundedBox
import kotlinx.coroutines.Job
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.util.Locale

open class MonitorActivity : BaseMaruiActivity() {

    protected open val isStandbyMode: Boolean = false

    private data class MonitorRoomSlot(
        val key: String,
        val displayName: String,
        val card: LinearLayout,
        val tvLabel: TextView,
        val tvDevice: TextView,
        val tvValue: TextView
    )

    private lateinit var binding: ActivityMonitorBinding
    private lateinit var prefs: AppPreferences
    private val smartThingsProvider = SmartThingsProvider()
    private lateinit var smartHomeRepository: SmartHomeRepository
    private lateinit var roomSlots: List<MonitorRoomSlot>

    private val roomTempValues = mutableMapOf<String, Double?>()
    private var indoorHumidityValue: Int? = null
    private var indoorDustValue: String? = null
    private val quickDeviceIsOn = mutableMapOf<String, Boolean>()
    private val quickDeviceBusyLabel = mutableMapOf<String, String>()
    private var lastWeatherInfo: WeatherInfo = WeatherRepository.getCachedOrDefault()
    private var clockJob: Job? = null
    private var autoRefreshJob: Job? = null
    private var refreshSpinnerAnimator: ObjectAnimator? = null
    private var isManualRefreshing: Boolean = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableImmersiveFullscreen()
        binding = ActivityMonitorBinding.inflate(layoutInflater)
        setContentView(binding.root)

        prefs = AppPreferences(this)
        smartHomeRepository = SmartHomeRepository(prefs, smartThingsProvider)

        roomSlots = listOf(
            MonitorRoomSlot(
                key = ROOM_LIVING,
                displayName = "거실",
                card = binding.cardTempLiving,
                tvLabel = binding.tvTempLivingLabel,
                tvDevice = binding.tvTempLivingDevice,
                tvValue = binding.tvTempLivingValue
            ),
            MonitorRoomSlot(
                key = ROOM_BEDROOM,
                displayName = "침실",
                card = binding.cardTempBedroom,
                tvLabel = binding.tvTempBedroomLabel,
                tvDevice = binding.tvTempBedroomDevice,
                tvValue = binding.tvTempBedroomValue
            ),
            MonitorRoomSlot(
                key = ROOM_COMPUTER,
                displayName = "컴퓨터방",
                card = binding.cardTempComputer,
                tvLabel = binding.tvTempComputerLabel,
                tvDevice = binding.tvTempComputerDevice,
                tvValue = binding.tvTempComputerValue
            ),
            MonitorRoomSlot(
                key = ROOM_GUEST,
                displayName = "게스트룸",
                card = binding.cardTempGuest,
                tvLabel = binding.tvTempGuestLabel,
                tvDevice = binding.tvTempGuestDevice,
                tvValue = binding.tvTempGuestValue
            )
        )

        setupClicks()
        if (isStandbyMode) {
            binding.btnBack.visibility = View.GONE
            binding.btnRefreshWeather.visibility = View.GONE
            binding.btnMonitorSettings.visibility = View.GONE
        }
        applyTheme()
        updateWeatherUi(WeatherRepository.getCachedOrDefault())
        renderRoomTempCards()
        renderHumidityCard()
        renderDustCard()
        renderQuickControlWidgets()
        loadWeather(forceRefresh = false)
        refreshIndoorSensors()
    }

    override fun onResume() {
        super.onResume()
        enableImmersiveFullscreen()
        applyTheme()
        renderRoomTempCards()
        renderHumidityCard()
        renderDustCard()
        renderQuickControlWidgets()
        updateHeaderSubtitle()
        startClock()
        refreshIndoorSensors()
        startAutoRefresh()
    }

    override fun onPause() {
        super.onPause()
        clockJob?.cancel()
        autoRefreshJob?.cancel()
        stopRefreshSpinner()
    }

    override fun finish() {
        super.finish()
        applyFadeTransition(isClosing = true)
    }

    private fun setupClicks() {
        binding.btnBack.setOnClickListener { finish() }
        binding.btnRefreshWeather.setOnClickListener {
            triggerManualRefresh()
        }
        binding.btnMonitorSettings.setOnClickListener {
            showMonitorSettingsDialog()
        }
        binding.cardOutdoorWeather.setOnLongClickListener {
            if (!isStandbyMode) {
                showWeatherLocationDialog()
            }
            true
        }

        roomSlots.forEach { slot ->
            slot.card.setOnClickListener {
                val controlDevice = prefs.getWidgetControlDevice(slot.key)
                if (controlDevice == null) {
                    Toast.makeText(
                        this,
                        "${slot.displayName} 위젯을 길게 눌러 제어할 기기를 설정하세요.",
                        Toast.LENGTH_SHORT
                    ).show()
                } else {
                    showDeviceControllerDialog(controlDevice)
                }
            }
            slot.card.setOnLongClickListener {
                showWidgetSettingsDialog(
                    widgetKey = slot.key,
                    displayName = slot.displayName,
                    tempSlot = slot,
                    isHumidity = false,
                    isDust = false
                )
                true
            }
        }

        binding.cardIndoorHumidity.setOnClickListener {
            val controlDevice = prefs.getWidgetControlDevice(WIDGET_HUMIDITY)
            if (controlDevice == null) {
                Toast.makeText(
                    this,
                    "습도 위젯을 길게 눌러 제어할 기기를 설정하세요.",
                    Toast.LENGTH_SHORT
                ).show()
            } else {
                showDeviceControllerDialog(controlDevice)
            }
        }
        binding.cardIndoorHumidity.setOnLongClickListener {
            showWidgetSettingsDialog(
                widgetKey = WIDGET_HUMIDITY,
                displayName = "습도",
                tempSlot = null,
                isHumidity = true,
                isDust = false
            )
            true
        }

        binding.cardIndoorDust.setOnClickListener {
            val controlDevice = prefs.getWidgetControlDevice(WIDGET_DUST)
            if (controlDevice == null) {
                Toast.makeText(
                    this,
                    "미세먼지 위젯을 길게 눌러 제어할 기기를 설정하세요.",
                    Toast.LENGTH_SHORT
                ).show()
            } else {
                showDeviceControllerDialog(controlDevice)
            }
        }
        binding.cardIndoorDust.setOnLongClickListener {
            showWidgetSettingsDialog(
                widgetKey = WIDGET_DUST,
                displayName = "미세먼지",
                tempSlot = null,
                isHumidity = false,
                isDust = true
            )
            true
        }
    }

    private fun startClock() {
        clockJob?.cancel()
        clockJob = lifecycleScope.launch {
            val timeFmt = DateTimeFormatter.ofPattern("HH:mm")
            val dateFmt = DateTimeFormatter.ofPattern("yyyy년 M월 d일 EEEE", Locale.KOREA)
            while (isActive) {
                val now = LocalDateTime.now()
                binding.tvMonitorClock.text = now.format(timeFmt)
                binding.tvMonitorDate.text = now.format(dateFmt)
                delay(1000L)
            }
        }
    }

    private fun loadWeather(forceRefresh: Boolean) {
        lifecycleScope.launch {
            val info = WeatherRepository.fetchCurrentWeather(this@MonitorActivity, forceRefresh)
            updateWeatherUi(info)
        }
    }

    private fun updateWeatherUi(weather: WeatherInfo) {
        lastWeatherInfo = weather
        updateHeaderSubtitle()
        binding.ivMonitorWeather.setImageResource(weatherIconRes(weather.conditionType))
        binding.tvMonitorTemp.text = "${weather.temperatureC}°"
        binding.tvMonitorConditionLocation.text = "${weather.conditionText} · ${weather.locationName}"
        binding.tvMonitorHighLow.text = "최고 ${weather.maxTempC}° / 최저 ${weather.minTempC}°"
    }

    private fun updateHeaderSubtitle() {
        if (isStandbyMode) {
            binding.tvHeaderSubtitle.text = "대기 모드 · 두 번 터치하여 돌아가기"
            return
        }
        val weatherPart = if (lastWeatherInfo.isLive) "실시간 날씨" else "우리 집 환경"
        val intervalSec = prefs.getMonitorRefreshIntervalSec()
        val intervalPart = if (intervalSec <= 0) "수동 갱신" else "${formatIntervalLabel(intervalSec)}마다 갱신"
        binding.tvHeaderSubtitle.text = "$weatherPart · $intervalPart"
    }

    private fun startAutoRefresh() {
        autoRefreshJob?.cancel()
        val intervalSec = prefs.getMonitorRefreshIntervalSec()
        if (intervalSec <= 0) return

        autoRefreshJob = lifecycleScope.launch {
            while (isActive) {
                delay(intervalSec * 1000L)
                refreshIndoorSensors()
                loadWeather(forceRefresh = false)
            }
        }
    }

    private fun triggerManualRefresh() {
        if (isManualRefreshing) return
        isManualRefreshing = true
        startRefreshSpinner()

        lifecycleScope.launch {
            val startTime = System.currentTimeMillis()
            val weatherJob = async {
                WeatherRepository.fetchCurrentWeather(this@MonitorActivity, forceRefresh = true)
            }
            val sensorsJob = async {
                fetchAllIndoorSensorsSuspend()
            }

            val weather = weatherJob.await()
            sensorsJob.await()
            updateWeatherUi(weather)
            renderRoomTempCards()
            renderHumidityCard()
            renderDustCard()
            renderQuickControlWidgets()

            // Ensure at least one smooth spin is visible
            val elapsed = System.currentTimeMillis() - startTime
            if (elapsed < 600L) {
                delay(600L - elapsed)
            }
            stopRefreshSpinner()
            isManualRefreshing = false
        }
    }

    private fun startRefreshSpinner() {
        stopRefreshSpinner()
        refreshSpinnerAnimator = ObjectAnimator.ofFloat(binding.ivRefreshWeather, View.ROTATION, 0f, 360f).apply {
            duration = 750L
            interpolator = LinearInterpolator()
            repeatCount = ValueAnimator.INFINITE
            start()
        }
    }

    private fun stopRefreshSpinner() {
        refreshSpinnerAnimator?.cancel()
        refreshSpinnerAnimator = null
        binding.ivRefreshWeather.rotation = 0f
    }

    private suspend fun fetchAllIndoorSensorsSuspend() {
        val bindings = prefs.getRoomTempSensors()
        val humiditySensor = prefs.getHumiditySensor()
        val dustSensor = prefs.getDustSensor()
        val quickDevices = prefs.getMonitorQuickDevices()
        if (bindings.isEmpty() && humiditySensor == null && dustSensor == null && quickDevices.isEmpty()) return

        val token = prefs.getSmartThingsToken()
        val isDemo = prefs.isDemoMode()

        kotlinx.coroutines.coroutineScope {
            val tempJobs = roomSlots.mapNotNull { slot ->
                val sensor = bindings[slot.key] ?: return@mapNotNull null
                async {
                    val tempC = fetchTemperatureForSensor(sensor, token, isDemo)
                    slot.key to tempC
                }
            }
            val humidityJob = humiditySensor?.let { sensor ->
                async { fetchHumidityForSensor(sensor, token, isDemo) }
            }
            val dustJob = dustSensor?.let { sensor ->
                async { fetchDustForSensor(sensor, token, isDemo) }
            }
            val quickJobs = quickDevices.map { dev ->
                async {
                    val isOn = fetchQuickDevicePower(dev, token, isDemo)
                    dev.deviceId to isOn
                }
            }

            tempJobs.awaitAll().forEach { (key, tempC) ->
                if (tempC != null) {
                    roomTempValues[key] = tempC
                }
            }
            humidityJob?.await()?.let { hum ->
                indoorHumidityValue = hum
            }
            dustJob?.await()?.let { dust ->
                indoorDustValue = dust
            }
            quickJobs.awaitAll().forEach { (devId, isOn) ->
                if (isOn != null) {
                    quickDeviceIsOn[devId] = isOn
                }
            }
        }
    }

    private suspend fun fetchQuickDevicePower(
        device: BoundTempSensor,
        token: String?,
        isDemo: Boolean
    ): Boolean? {
        if (isRoutineQuickSlot(device)) return null
        if (isDemo || device.deviceId.startsWith("demo-")) {
            return quickDeviceIsOn[device.deviceId]
                ?: SmartThingsProvider.demoDevices().firstOrNull { it.id == device.deviceId }?.isOn
                ?: false
        }
        if (token.isNullOrBlank()) return null
        val stub = toQuickSmartHomeDevice(device)
        return runCatching {
            smartThingsProvider.fetchDeviceStatus(token, stub).isOn
        }.getOrNull()
    }

    private fun refreshIndoorSensors() {
        lifecycleScope.launch {
            fetchAllIndoorSensorsSuspend()
            renderRoomTempCards()
            renderHumidityCard()
            renderDustCard()
            renderQuickControlWidgets()
        }
    }

    private fun refreshDust(sensor: BoundTempSensor, showToast: Boolean = false) {
        val token = prefs.getSmartThingsToken()
        val isDemo = prefs.isDemoMode()

        lifecycleScope.launch {
            val dust = fetchDustForSensor(sensor, token, isDemo)
            if (dust != null) {
                indoorDustValue = dust
                renderDustCard()
                if (showToast) {
                    Toast.makeText(this@MonitorActivity, "실내 미세먼지 업데이트: $dust", Toast.LENGTH_SHORT).show()
                }
            } else if (showToast) {
                Toast.makeText(this@MonitorActivity, "미세먼지 값을 가져오지 못했습니다.", Toast.LENGTH_SHORT).show()
            }
        }
    }

    private suspend fun fetchDustForSensor(
        sensor: BoundTempSensor,
        token: String?,
        isDemo: Boolean
    ): String? {
        if (isDemo || sensor.deviceId.startsWith("demo-")) {
            return SmartThingsProvider.demoDustDevices()
                .firstOrNull { it.deviceId == sensor.deviceId }
                ?.currentDustText
        }
        if (token.isNullOrBlank()) return null
        return runCatching {
            smartThingsProvider.fetchDeviceDust(token, sensor.deviceId, sensor.componentId)
        }.getOrNull()
    }

    private fun refreshHumidity(sensor: BoundTempSensor, showToast: Boolean = false) {
        val token = prefs.getSmartThingsToken()
        val isDemo = prefs.isDemoMode()

        lifecycleScope.launch {
            val hum = fetchHumidityForSensor(sensor, token, isDemo)
            if (hum != null) {
                indoorHumidityValue = hum
                renderHumidityCard()
                if (showToast) {
                    Toast.makeText(this@MonitorActivity, "실내 습도 업데이트: $hum%", Toast.LENGTH_SHORT).show()
                }
            } else if (showToast) {
                Toast.makeText(this@MonitorActivity, "습도 값을 가져오지 못했습니다.", Toast.LENGTH_SHORT).show()
            }
        }
    }

    private suspend fun fetchHumidityForSensor(
        sensor: BoundTempSensor,
        token: String?,
        isDemo: Boolean
    ): Int? {
        if (isDemo || sensor.deviceId.startsWith("demo-")) {
            return SmartThingsProvider.demoHumidityDevices()
                .firstOrNull { it.deviceId == sensor.deviceId }
                ?.currentHumidityPercent
        }
        if (token.isNullOrBlank()) return null
        return runCatching {
            smartThingsProvider.fetchDeviceHumidity(token, sensor.deviceId, sensor.componentId)
        }.getOrNull()
    }

    private fun refreshSingleRoomTemperature(
        slot: MonitorRoomSlot,
        sensor: BoundTempSensor,
        showToast: Boolean = false
    ) {
        val token = prefs.getSmartThingsToken()
        val isDemo = prefs.isDemoMode()

        lifecycleScope.launch {
            val tempC = fetchTemperatureForSensor(sensor, token, isDemo)
            if (tempC != null) {
                roomTempValues[slot.key] = tempC
                renderRoomTempCards()
                if (showToast) {
                    Toast.makeText(
                        this@MonitorActivity,
                        "${slot.displayName} 온도 업데이트: ${formatTemp(tempC)}",
                        Toast.LENGTH_SHORT
                    ).show()
                }
            } else if (showToast) {
                Toast.makeText(
                    this@MonitorActivity,
                    "${slot.displayName} 온도 값을 가져오지 못했습니다.",
                    Toast.LENGTH_SHORT
                ).show()
            }
        }
    }

    private suspend fun fetchTemperatureForSensor(
        sensor: BoundTempSensor,
        token: String?,
        isDemo: Boolean
    ): Double? {
        if (isDemo || sensor.deviceId.startsWith("demo-")) {
            return SmartThingsProvider.demoTemperatureDevices()
                .firstOrNull { it.deviceId == sensor.deviceId }
                ?.currentTemperatureC
        }
        if (token.isNullOrBlank()) return null
        return runCatching {
            smartThingsProvider.fetchDeviceTemperature(token, sensor.deviceId, sensor.componentId)
        }.getOrNull()
    }

    private fun renderRoomTempCards() {
        val p = paletteFor(prefs.getThemeId())
        val boundMap = prefs.getRoomTempSensors()
        val anyBound = boundMap.isNotEmpty()

        binding.cardIndoorTempUnified.background = roundedBox(
            fillColor = p.surface,
            strokeColor = if (anyBound) p.borderActive else p.border,
            strokeWidthDp = if (anyBound) 1.2f else 1f,
            radiusDp = 22f
        )
        binding.dividerTempHorizontal.setBackgroundColor(p.border)
        binding.dividerTempV1.setBackgroundColor(p.border)
        binding.dividerTempV2.setBackgroundColor(p.border)

        roomSlots.forEach { slot ->
            val bound = boundMap[slot.key]
            val tempVal = roomTempValues[slot.key]
            val isHero = slot.key == ROOM_LIVING

            slot.tvLabel.text = slot.displayName
            slot.tvLabel.setTextColor(if (isHero) p.textPrimary else p.textSecondary)

            if (bound != null) {
                slot.tvDevice.text = bound.deviceName
                slot.tvDevice.setTextColor(p.smartHomeAccent)
                slot.tvValue.text = if (tempVal != null) formatTemp(tempVal) else "--°C"
                slot.tvValue.setTextColor(p.textPrimary)
            } else {
                slot.tvDevice.text = if (isHero) "미연결 · 길게 눌러 설정" else "미연결"
                slot.tvDevice.setTextColor(p.textMuted)
                slot.tvValue.text = "--°C"
                slot.tvValue.setTextColor(p.textMuted)
            }
        }
    }

    private fun showTemperatureSensorPickerDialog(
        slot: MonitorRoomSlot,
        onUpdated: () -> Unit = {}
    ) {
        val dialog = Dialog(this)
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE)
        val dlg = DialogTempSensorPickerBinding.inflate(layoutInflater)
        dialog.setContentView(dlg.root)
        dialog.window?.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        dialog.window?.setLayout(
            (resources.displayMetrics.widthPixels * 0.92f).toInt(),
            ViewGroup.LayoutParams.WRAP_CONTENT
        )

        val p = paletteFor(prefs.getThemeId())
        val currentBound = prefs.getRoomTempSensors()[slot.key]

        dlg.dialogRoot.background = roundedBox(p.background, p.border, 1f, 26f)
        dlg.tvTempPickerTitle.text = "${slot.displayName} 온도 기기 설정"
        dlg.tvTempPickerTitle.setTextColor(p.textPrimary)
        dlg.tvTempPickerSub.setTextColor(p.textSecondary)
        dlg.btnCloseTempPicker.background = circleBox(p.surface, p.border, 1f)
        dlg.ivCloseTempPicker.setColorFilter(p.textPrimary)
        dlg.tvTempLoadingMsg.setTextColor(p.textSecondary)

        dlg.btnUnbindTempSensor.background = roundedBox(p.surfaceVariant, p.border, 1f, 14f)
        dlg.btnUnbindTempSensor.setTextColor(p.danger)
        dlg.btnUnbindTempSensor.visibility = if (currentBound != null) View.VISIBLE else View.GONE
        dlg.btnUnbindTempSensor.setOnClickListener {
            prefs.setRoomTempSensor(slot.key, null)
            roomTempValues.remove(slot.key)
            renderRoomTempCards()
            onUpdated()
            Toast.makeText(this, "${slot.displayName} 온도 기기 연결을 해제했습니다.", Toast.LENGTH_SHORT).show()
            dialog.dismiss()
        }

        dlg.btnCloseTempPicker.setOnClickListener { dialog.dismiss() }
        dialog.show()

        val token = prefs.getSmartThingsToken()
        val isDemo = prefs.isDemoMode()

        if (token.isNullOrBlank() && !isDemo) {
            dlg.pbTempLoading.visibility = View.GONE
            dlg.tvTempLoadingMsg.text =
                "SmartThings 토큰이 설정되지 않았습니다.\n스마트홈 설정(⚙️)에서 토큰을 입력하거나 데모 모드를 켜주세요."
            return
        }

        lifecycleScope.launch {
            val result = runCatching {
                if (isDemo && token.isNullOrBlank()) {
                    SmartThingsProvider.demoTemperatureDevices()
                } else {
                    smartThingsProvider.fetchTemperatureDevices(token!!)
                }
            }

            result.onSuccess { devices ->
                if (devices.isEmpty()) {
                    dlg.pbTempLoading.visibility = View.GONE
                    dlg.tvTempLoadingMsg.text = "온도를 측정할 수 있는 SmartThings 기기가 없습니다."
                } else {
                    dlg.layoutTempLoading.visibility = View.GONE
                    dlg.scrollTempDevices.visibility = View.VISIBLE
                    populateTempDeviceList(
                        container = dlg.layoutTempDeviceList,
                        devices = devices,
                        currentBound = currentBound,
                        palette = p,
                        onSelected = { chosen ->
                            val sensor = BoundTempSensor(
                                deviceId = chosen.deviceId,
                                componentId = chosen.componentId,
                                deviceName = chosen.name
                            )
                            prefs.setRoomTempSensor(slot.key, sensor)
                            if (chosen.currentTemperatureC != null) {
                                roomTempValues[slot.key] = chosen.currentTemperatureC
                            }
                            renderRoomTempCards()
                            onUpdated()
                            Toast.makeText(
                                this@MonitorActivity,
                                "${slot.displayName} → '${chosen.name}' 연결 완료",
                                Toast.LENGTH_SHORT
                            ).show()
                            dialog.dismiss()
                        }
                    )
                }
            }.onFailure { err ->
                dlg.pbTempLoading.visibility = View.GONE
                dlg.tvTempLoadingMsg.text = err.message ?: "기기 목록을 불러오지 못했습니다."
            }
        }
    }

    private fun populateTempDeviceList(
        container: LinearLayout,
        devices: List<TemperatureDeviceInfo>,
        currentBound: BoundTempSensor?,
        palette: MaruiPalette,
        onSelected: (TemperatureDeviceInfo) -> Unit
    ) {
        container.removeAllViews()
        devices.forEachIndexed { idx, device ->
            val isSelected = currentBound?.deviceId == device.deviceId &&
                currentBound.componentId == device.componentId

            val row = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER_VERTICAL
                setPadding(dp(14f), dp(12f), dp(14f), dp(12f))
                background = roundedBox(
                    fillColor = if (isSelected) palette.surfaceActive else palette.surface,
                    strokeColor = if (isSelected) palette.smartHomeAccent else palette.border,
                    strokeWidthDp = if (isSelected) 1.8f else 1f,
                    radiusDp = 16f
                )
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                ).apply {
                    if (idx > 0) topMargin = dp(8f)
                }
                setOnClickListener { onSelected(device) }
            }

            val icon = ImageView(this).apply {
                setImageResource(R.drawable.ic_sensor)
                setColorFilter(if (isSelected) palette.smartHomeAccent else palette.textSecondary)
                layoutParams = LinearLayout.LayoutParams(dp(24f), dp(24f))
            }
            row.addView(icon)

            val infoCol = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f).apply {
                    marginStart = dp(12f)
                }
            }
            val tvName = TextView(this).apply {
                text = device.name
                textSize = 15f
                setTypeface(typeface, Typeface.BOLD)
                setTextColor(palette.textPrimary)
            }
            val tvRoom = TextView(this).apply {
                text = device.roomName
                textSize = 12f
                setTextColor(palette.textSecondary)
            }
            infoCol.addView(tvName)
            infoCol.addView(tvRoom)
            row.addView(infoCol)

            val tvTemp = TextView(this).apply {
                text = device.currentTemperatureC?.let { formatTemp(it) } ?: "--°C"
                textSize = 16f
                setTypeface(typeface, Typeface.BOLD)
                setTextColor(if (isSelected) palette.smartHomeAccent else palette.textPrimary)
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.WRAP_CONTENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                ).apply {
                    marginEnd = if (isSelected) dp(10f) else 0
                }
            }
            row.addView(tvTemp)

            if (isSelected) {
                val checkWrap = LinearLayout(this).apply {
                    gravity = Gravity.CENTER
                    layoutParams = LinearLayout.LayoutParams(dp(24f), dp(24f))
                    background = circleBox(palette.smartHomeAccent)
                }
                val ivCheck = ImageView(this).apply {
                    setImageResource(R.drawable.ic_check)
                    setColorFilter(palette.chipSelectedText)
                    layoutParams = LinearLayout.LayoutParams(dp(14f), dp(14f))
                }
                checkWrap.addView(ivCheck)
                row.addView(checkWrap)
            }

            container.addView(row)
        }
    }

    private fun applyTheme() {
        val p = paletteFor(prefs.getThemeId())
        binding.rootLayout.setBackgroundColor(p.background)

        binding.btnBack.background = circleBox(p.surface, p.border, 1f)
        binding.ivBack.setColorFilter(p.textPrimary)
        binding.tvHeaderSubtitle.setTextColor(p.textSecondary)
        binding.btnRefreshWeather.background = circleBox(p.surface, p.border, 1f)
        binding.ivRefreshWeather.setColorFilter(p.textPrimary)
        binding.btnMonitorSettings.background = circleBox(p.surface, p.border, 1f)
        binding.ivMonitorSettings.setColorFilter(p.textPrimary)

        binding.tvMonitorClock.setTextColor(p.textPrimary)
        binding.tvMonitorDate.setTextColor(p.textSecondary)

        binding.cardOutdoorWeather.background = roundedBox(p.surface, p.border, 1f, 22f)
        binding.ivMonitorWeather.setColorFilter(p.monitorAccent)
        binding.tvMonitorTemp.setTextColor(p.textPrimary)
        binding.tvMonitorConditionLocation.setTextColor(p.textPrimary)
        binding.tvMonitorHighLow.setTextColor(p.textSecondary)

        binding.tvIndoorSectionTitle.setTextColor(p.textPrimary)
        binding.tvIndoorTempHint.setTextColor(p.textMuted)

        renderRoomTempCards()
        renderHumidityCard()
        renderDustCard()
        renderQuickControlWidgets()
    }

    private fun renderHumidityCard() {
        val p = paletteFor(prefs.getThemeId())
        val bound = prefs.getHumiditySensor()

        binding.tvIndoorHumidityLabel.setTextColor(p.textPrimary)
        if (bound != null) {
            binding.tvIndoorHumidityDevice.text = bound.deviceName
            binding.tvIndoorHumidityDevice.setTextColor(p.smartHomeAccent)
            binding.tvIndoorHumidityValue.text = indoorHumidityValue?.let { "$it%" } ?: "--%"
            binding.tvIndoorHumidityValue.setTextColor(p.textPrimary)
            binding.cardIndoorHumidity.background = roundedBox(p.surface, p.borderActive, 1.2f, 20f)
        } else {
            binding.tvIndoorHumidityDevice.text = "미연결"
            binding.tvIndoorHumidityDevice.setTextColor(p.textMuted)
            binding.tvIndoorHumidityValue.text = "--%"
            binding.tvIndoorHumidityValue.setTextColor(p.textMuted)
            binding.cardIndoorHumidity.background = roundedBox(p.surface, p.border, 1f, 20f)
        }
    }

    private fun showHumiditySensorPickerDialog(onUpdated: () -> Unit = {}) {
        val dialog = Dialog(this)
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE)
        val dlg = DialogTempSensorPickerBinding.inflate(layoutInflater)
        dialog.setContentView(dlg.root)
        dialog.window?.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        dialog.window?.setLayout(
            (resources.displayMetrics.widthPixels * 0.92f).toInt(),
            ViewGroup.LayoutParams.WRAP_CONTENT
        )

        val p = paletteFor(prefs.getThemeId())
        val currentBound = prefs.getHumiditySensor()

        dlg.dialogRoot.background = roundedBox(p.background, p.border, 1f, 26f)
        dlg.tvTempPickerTitle.text = "실내 습도 기기 설정"
        dlg.tvTempPickerTitle.setTextColor(p.textPrimary)
        dlg.tvTempPickerSub.text = "SmartThings에서 습도를 측정할 수 있는 기기를 선택하세요"
        dlg.tvTempPickerSub.setTextColor(p.textSecondary)
        dlg.btnCloseTempPicker.background = circleBox(p.surface, p.border, 1f)
        dlg.ivCloseTempPicker.setColorFilter(p.textPrimary)
        dlg.tvTempLoadingMsg.text = "습도 측정 가능 기기를 불러오는 중..."
        dlg.tvTempLoadingMsg.setTextColor(p.textSecondary)

        dlg.btnUnbindTempSensor.background = roundedBox(p.surfaceVariant, p.border, 1f, 14f)
        dlg.btnUnbindTempSensor.setTextColor(p.danger)
        dlg.btnUnbindTempSensor.visibility = if (currentBound != null) View.VISIBLE else View.GONE
        dlg.btnUnbindTempSensor.setOnClickListener {
            prefs.setHumiditySensor(null)
            indoorHumidityValue = null
            renderHumidityCard()
            onUpdated()
            Toast.makeText(this, "실내 습도 기기 연결을 해제했습니다.", Toast.LENGTH_SHORT).show()
            dialog.dismiss()
        }

        dlg.btnCloseTempPicker.setOnClickListener { dialog.dismiss() }
        dialog.show()

        val token = prefs.getSmartThingsToken()
        val isDemo = prefs.isDemoMode()

        if (token.isNullOrBlank() && !isDemo) {
            dlg.pbTempLoading.visibility = View.GONE
            dlg.tvTempLoadingMsg.text =
                "SmartThings 토큰이 설정되지 않았습니다.\n스마트홈 설정(⚙️)에서 토큰을 입력하거나 데모 모드를 켜주세요."
            return
        }

        lifecycleScope.launch {
            val result = runCatching {
                if (isDemo && token.isNullOrBlank()) {
                    SmartThingsProvider.demoHumidityDevices()
                } else {
                    smartThingsProvider.fetchHumidityDevices(token!!)
                }
            }

            result.onSuccess { devices ->
                if (devices.isEmpty()) {
                    dlg.pbTempLoading.visibility = View.GONE
                    dlg.tvTempLoadingMsg.text = "습도를 측정할 수 있는 SmartThings 기기가 없습니다."
                } else {
                    dlg.layoutTempLoading.visibility = View.GONE
                    dlg.scrollTempDevices.visibility = View.VISIBLE
                    populateHumidityDeviceList(
                        container = dlg.layoutTempDeviceList,
                        devices = devices,
                        currentBound = currentBound,
                        palette = p,
                        onSelected = { chosen ->
                            val sensor = BoundTempSensor(
                                deviceId = chosen.deviceId,
                                componentId = chosen.componentId,
                                deviceName = chosen.name
                            )
                            prefs.setHumiditySensor(sensor)
                            if (chosen.currentHumidityPercent != null) {
                                indoorHumidityValue = chosen.currentHumidityPercent
                            }
                            renderHumidityCard()
                            onUpdated()
                            Toast.makeText(
                                this@MonitorActivity,
                                "실내 습도 → '${chosen.name}' 연결 완료",
                                Toast.LENGTH_SHORT
                            ).show()
                            dialog.dismiss()
                        }
                    )
                }
            }.onFailure { err ->
                dlg.pbTempLoading.visibility = View.GONE
                dlg.tvTempLoadingMsg.text = err.message ?: "기기 목록을 불러오지 못했습니다."
            }
        }
    }

    private fun populateHumidityDeviceList(
        container: LinearLayout,
        devices: List<HumidityDeviceInfo>,
        currentBound: BoundTempSensor?,
        palette: MaruiPalette,
        onSelected: (HumidityDeviceInfo) -> Unit
    ) {
        container.removeAllViews()
        devices.forEachIndexed { idx, device ->
            val isSelected = currentBound?.deviceId == device.deviceId &&
                currentBound.componentId == device.componentId

            val row = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER_VERTICAL
                setPadding(dp(14f), dp(12f), dp(14f), dp(12f))
                background = roundedBox(
                    fillColor = if (isSelected) palette.surfaceActive else palette.surface,
                    strokeColor = if (isSelected) palette.smartHomeAccent else palette.border,
                    strokeWidthDp = if (isSelected) 1.8f else 1f,
                    radiusDp = 16f
                )
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                ).apply {
                    if (idx > 0) topMargin = dp(8f)
                }
                setOnClickListener { onSelected(device) }
            }

            val icon = ImageView(this).apply {
                setImageResource(R.drawable.ic_drop)
                setColorFilter(if (isSelected) palette.smartHomeAccent else palette.textSecondary)
                layoutParams = LinearLayout.LayoutParams(dp(24f), dp(24f))
            }
            row.addView(icon)

            val infoCol = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f).apply {
                    marginStart = dp(12f)
                }
            }
            val tvName = TextView(this).apply {
                text = device.name
                textSize = 15f
                setTypeface(typeface, Typeface.BOLD)
                setTextColor(palette.textPrimary)
            }
            val tvRoom = TextView(this).apply {
                text = device.roomName
                textSize = 12f
                setTextColor(palette.textSecondary)
            }
            infoCol.addView(tvName)
            infoCol.addView(tvRoom)
            row.addView(infoCol)

            val tvHum = TextView(this).apply {
                text = device.currentHumidityPercent?.let { "$it%" } ?: "--%"
                textSize = 16f
                setTypeface(typeface, Typeface.BOLD)
                setTextColor(if (isSelected) palette.smartHomeAccent else palette.textPrimary)
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.WRAP_CONTENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                ).apply {
                    marginEnd = if (isSelected) dp(10f) else 0
                }
            }
            row.addView(tvHum)

            if (isSelected) {
                val checkWrap = LinearLayout(this).apply {
                    gravity = Gravity.CENTER
                    layoutParams = LinearLayout.LayoutParams(dp(24f), dp(24f))
                    background = circleBox(palette.smartHomeAccent)
                }
                val ivCheck = ImageView(this).apply {
                    setImageResource(R.drawable.ic_check)
                    setColorFilter(palette.chipSelectedText)
                    layoutParams = LinearLayout.LayoutParams(dp(14f), dp(14f))
                }
                checkWrap.addView(ivCheck)
                row.addView(checkWrap)
            }

            container.addView(row)
        }
    }

    private fun renderDustCard() {
        val p = paletteFor(prefs.getThemeId())
        val bound = prefs.getDustSensor()

        binding.tvIndoorDustLabel.setTextColor(p.textPrimary)
        if (bound != null) {
            binding.tvIndoorDustDevice.text = bound.deviceName
            binding.tvIndoorDustDevice.setTextColor(p.smartHomeAccent)
            binding.tvIndoorDustValue.text = indoorDustValue ?: "--"
            binding.tvIndoorDustValue.setTextColor(p.textPrimary)
            binding.cardIndoorDust.background = roundedBox(p.surface, p.borderActive, 1.2f, 20f)
        } else {
            binding.tvIndoorDustDevice.text = "미연결"
            binding.tvIndoorDustDevice.setTextColor(p.textMuted)
            binding.tvIndoorDustValue.text = "--"
            binding.tvIndoorDustValue.setTextColor(p.textMuted)
            binding.cardIndoorDust.background = roundedBox(p.surface, p.border, 1f, 20f)
        }
    }

    private fun showDustSensorPickerDialog(onUpdated: () -> Unit = {}) {
        val dialog = Dialog(this)
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE)
        val dlg = DialogTempSensorPickerBinding.inflate(layoutInflater)
        dialog.setContentView(dlg.root)
        dialog.window?.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        dialog.window?.setLayout(
            (resources.displayMetrics.widthPixels * 0.92f).toInt(),
            ViewGroup.LayoutParams.WRAP_CONTENT
        )

        val p = paletteFor(prefs.getThemeId())
        val currentBound = prefs.getDustSensor()

        dlg.dialogRoot.background = roundedBox(p.background, p.border, 1f, 26f)
        dlg.tvTempPickerTitle.text = "실내 미세먼지 기기 설정"
        dlg.tvTempPickerTitle.setTextColor(p.textPrimary)
        dlg.tvTempPickerSub.text = "SmartThings에서 미세먼지를 측정할 수 있는 기기를 선택하세요"
        dlg.tvTempPickerSub.setTextColor(p.textSecondary)
        dlg.btnCloseTempPicker.background = circleBox(p.surface, p.border, 1f)
        dlg.ivCloseTempPicker.setColorFilter(p.textPrimary)
        dlg.tvTempLoadingMsg.text = "미세먼지 측정 가능 기기를 불러오는 중..."
        dlg.tvTempLoadingMsg.setTextColor(p.textSecondary)

        dlg.btnUnbindTempSensor.background = roundedBox(p.surfaceVariant, p.border, 1f, 14f)
        dlg.btnUnbindTempSensor.setTextColor(p.danger)
        dlg.btnUnbindTempSensor.visibility = if (currentBound != null) View.VISIBLE else View.GONE
        dlg.btnUnbindTempSensor.setOnClickListener {
            prefs.setDustSensor(null)
            indoorDustValue = null
            renderDustCard()
            onUpdated()
            Toast.makeText(this, "실내 미세먼지 기기 연결을 해제했습니다.", Toast.LENGTH_SHORT).show()
            dialog.dismiss()
        }

        dlg.btnCloseTempPicker.setOnClickListener { dialog.dismiss() }
        dialog.show()

        val token = prefs.getSmartThingsToken()
        val isDemo = prefs.isDemoMode()

        if (token.isNullOrBlank() && !isDemo) {
            dlg.pbTempLoading.visibility = View.GONE
            dlg.tvTempLoadingMsg.text =
                "SmartThings 토큰이 설정되지 않았습니다.\n스마트홈 설정(⚙️)에서 토큰을 입력하거나 데모 모드를 켜주세요."
            return
        }

        lifecycleScope.launch {
            val result = runCatching {
                if (isDemo && token.isNullOrBlank()) {
                    SmartThingsProvider.demoDustDevices()
                } else {
                    smartThingsProvider.fetchDustDevices(token!!)
                }
            }

            result.onSuccess { devices ->
                if (devices.isEmpty()) {
                    dlg.pbTempLoading.visibility = View.GONE
                    dlg.tvTempLoadingMsg.text = "미세먼지를 측정할 수 있는 SmartThings 기기가 없습니다."
                } else {
                    dlg.layoutTempLoading.visibility = View.GONE
                    dlg.scrollTempDevices.visibility = View.VISIBLE
                    populateDustDeviceList(
                        container = dlg.layoutTempDeviceList,
                        devices = devices,
                        currentBound = currentBound,
                        palette = p,
                        onSelected = { chosen ->
                            val sensor = BoundTempSensor(
                                deviceId = chosen.deviceId,
                                componentId = chosen.componentId,
                                deviceName = chosen.name
                            )
                            prefs.setDustSensor(sensor)
                            if (chosen.currentDustText != null) {
                                indoorDustValue = chosen.currentDustText
                            }
                            renderDustCard()
                            onUpdated()
                            Toast.makeText(
                                this@MonitorActivity,
                                "실내 미세먼지 → '${chosen.name}' 연결 완료",
                                Toast.LENGTH_SHORT
                            ).show()
                            dialog.dismiss()
                        }
                    )
                }
            }.onFailure { err ->
                dlg.pbTempLoading.visibility = View.GONE
                dlg.tvTempLoadingMsg.text = err.message ?: "기기 목록을 불러오지 못했습니다."
            }
        }
    }

    private fun populateDustDeviceList(
        container: LinearLayout,
        devices: List<DustDeviceInfo>,
        currentBound: BoundTempSensor?,
        palette: MaruiPalette,
        onSelected: (DustDeviceInfo) -> Unit
    ) {
        container.removeAllViews()
        devices.forEachIndexed { idx, device ->
            val isSelected = currentBound?.deviceId == device.deviceId &&
                currentBound.componentId == device.componentId

            val row = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER_VERTICAL
                setPadding(dp(14f), dp(12f), dp(14f), dp(12f))
                background = roundedBox(
                    fillColor = if (isSelected) palette.surfaceActive else palette.surface,
                    strokeColor = if (isSelected) palette.smartHomeAccent else palette.border,
                    strokeWidthDp = if (isSelected) 1.8f else 1f,
                    radiusDp = 16f
                )
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                ).apply {
                    if (idx > 0) topMargin = dp(8f)
                }
                setOnClickListener { onSelected(device) }
            }

            val icon = ImageView(this).apply {
                setImageResource(R.drawable.ic_wind)
                setColorFilter(if (isSelected) palette.smartHomeAccent else palette.textSecondary)
                layoutParams = LinearLayout.LayoutParams(dp(24f), dp(24f))
            }
            row.addView(icon)

            val infoCol = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f).apply {
                    marginStart = dp(12f)
                }
            }
            val tvName = TextView(this).apply {
                text = device.name
                textSize = 15f
                setTypeface(typeface, Typeface.BOLD)
                setTextColor(palette.textPrimary)
            }
            val tvRoom = TextView(this).apply {
                text = device.roomName
                textSize = 12f
                setTextColor(palette.textSecondary)
            }
            infoCol.addView(tvName)
            infoCol.addView(tvRoom)
            row.addView(infoCol)

            val tvDust = TextView(this).apply {
                text = device.currentDustText ?: "--"
                textSize = 15f
                setTypeface(typeface, Typeface.BOLD)
                setTextColor(if (isSelected) palette.smartHomeAccent else palette.textPrimary)
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.WRAP_CONTENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                ).apply {
                    marginEnd = if (isSelected) dp(10f) else 0
                }
            }
            row.addView(tvDust)

            if (isSelected) {
                val checkWrap = LinearLayout(this).apply {
                    gravity = Gravity.CENTER
                    layoutParams = LinearLayout.LayoutParams(dp(24f), dp(24f))
                    background = circleBox(palette.smartHomeAccent)
                }
                val ivCheck = ImageView(this).apply {
                    setImageResource(R.drawable.ic_check)
                    setColorFilter(palette.chipSelectedText)
                    layoutParams = LinearLayout.LayoutParams(dp(14f), dp(14f))
                }
                checkWrap.addView(ivCheck)
                row.addView(checkWrap)
            }

            container.addView(row)
        }
    }

    private fun showMonitorSettingsDialog() {
        val dialog = Dialog(this)
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE)
        val dlg = DialogMonitorSettingsBinding.inflate(layoutInflater)
        dialog.setContentView(dlg.root)
        dialog.window?.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        dialog.window?.setLayout(
            (resources.displayMetrics.widthPixels * 0.90f).toInt(),
            ViewGroup.LayoutParams.WRAP_CONTENT
        )

        val p = paletteFor(prefs.getThemeId())
        dlg.dialogRoot.background = roundedBox(p.background, p.border, 1f, 26f)
        dlg.tvMonitorSettingsTitle.setTextColor(p.textPrimary)
        dlg.tvMonitorSettingsSub.text = "갱신 주기, 날씨 지역, 빠른 제어 기기를 설정합니다"
        dlg.tvMonitorSettingsSub.setTextColor(p.textSecondary)
        dlg.btnCloseMonitorSettings.background = circleBox(p.surface, p.border, 1f)
        dlg.ivCloseMonitorSettings.setColorFilter(p.textPrimary)

        val options = listOf(
            0 to "사용 안 함 (수동)",
            30 to "30초마다",
            60 to "1분마다",
            300 to "5분마다 (권장)",
            600 to "10분마다",
            1800 to "30분마다",
            3600 to "1시간마다"
        )

        var currentSec = prefs.getMonitorRefreshIntervalSec()
        var isDropdownExpanded = false
        dlg.layoutIntervalOptions.removeAllViews()

        // 1. Refresh Interval Dropdown Trigger Row
        val dropdownTrigger = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(16f), dp(14f), dp(14f), dp(14f))
            background = roundedBox(p.surface, p.border, 1f, 16f)
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            )
        }
        val tvIntervalLabel = TextView(this).apply {
            text = "센서 자동 갱신 주기"
            textSize = 15f
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(p.textPrimary)
            layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
        }
        val tvSelectedInterval = TextView(this).apply {
            textSize = 14f
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(p.smartHomeAccent)
            setPadding(dp(12f), dp(6f), dp(12f), dp(6f))
            background = roundedBox(p.surfaceVariant, p.border, 1f, 12f)
        }
        dropdownTrigger.addView(tvIntervalLabel)
        dropdownTrigger.addView(tvSelectedInterval)
        dlg.layoutIntervalOptions.addView(dropdownTrigger)

        // Expandable Dropdown Menu Container
        val dropdownMenu = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(8f), dp(8f), dp(8f), dp(8f))
            background = roundedBox(p.surface, p.smartHomeAccent, 1.2f, 16f)
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            ).apply {
                topMargin = dp(6f)
            }
            visibility = View.GONE
        }
        dlg.layoutIntervalOptions.addView(dropdownMenu)

        fun renderDropdown() {
            val currentLabel = options.firstOrNull { it.first == currentSec }?.second
                ?: "${formatIntervalLabel(currentSec)}마다"
            tvSelectedInterval.text = if (isDropdownExpanded) "$currentLabel ▴" else "$currentLabel ▾"
            dropdownMenu.visibility = if (isDropdownExpanded) View.VISIBLE else View.GONE

            dropdownMenu.removeAllViews()
            options.forEachIndexed { idx, (sec, label) ->
                val selected = sec == currentSec
                val itemRow = LinearLayout(this).apply {
                    orientation = LinearLayout.HORIZONTAL
                    gravity = Gravity.CENTER_VERTICAL
                    setPadding(dp(12f), dp(10f), dp(12f), dp(10f))
                    background = roundedBox(
                        fillColor = if (selected) p.surfaceActive else Color.TRANSPARENT,
                        radiusDp = 12f
                    )
                    layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.MATCH_PARENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT
                    ).apply {
                        if (idx > 0) topMargin = dp(2f)
                    }
                    setOnClickListener {
                        currentSec = sec
                        prefs.setMonitorRefreshIntervalSec(sec)
                        updateHeaderSubtitle()
                        startAutoRefresh()
                        isDropdownExpanded = false
                        renderDropdown()
                    }
                }
                val tvOpt = TextView(this).apply {
                    text = label
                    textSize = 14f
                    setTypeface(typeface, if (selected) Typeface.BOLD else Typeface.NORMAL)
                    setTextColor(if (selected) p.smartHomeAccent else p.textPrimary)
                    layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
                }
                itemRow.addView(tvOpt)
                if (selected) {
                    val ivCheck = ImageView(this).apply {
                        setImageResource(R.drawable.ic_check)
                        setColorFilter(p.smartHomeAccent)
                        layoutParams = LinearLayout.LayoutParams(dp(16f), dp(16f))
                    }
                    itemRow.addView(ivCheck)
                }
                dropdownMenu.addView(itemRow)
            }
        }

        dropdownTrigger.setOnClickListener {
            isDropdownExpanded = !isDropdownExpanded
            renderDropdown()
        }
        renderDropdown()

        // Weather Location Settings button inside Monitor Settings
        val savedLoc = prefs.getCustomWeatherLocation()
        val locLabel = savedLoc?.name?.substringBefore(" (") ?: "자동 감지"
        val locRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(16f), dp(14f), dp(16f), dp(14f))
            background = roundedBox(p.surface, p.monitorAccent, 1.2f, 16f)
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            ).apply {
                topMargin = dp(16f)
            }
            setOnClickListener {
                dialog.dismiss()
                showWeatherLocationDialog()
            }
        }
        val tvLoc = TextView(this).apply {
            text = "날씨 지역 설정 ($locLabel)"
            textSize = 15f
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(p.monitorAccent)
            layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
        }
        val ivLocArrow = ImageView(this).apply {
            setImageResource(R.drawable.ic_chevron_right)
            setColorFilter(p.monitorAccent)
            layoutParams = LinearLayout.LayoutParams(dp(20f), dp(20f))
        }
        locRow.addView(tvLoc)
        locRow.addView(ivLocArrow)
        dlg.layoutIntervalOptions.addView(locRow)

        // Quick Control Devices Management button inside Monitor Settings
        val quickCount = prefs.getMonitorQuickDevices().size
        val quickRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(16f), dp(14f), dp(16f), dp(14f))
            background = roundedBox(p.surface, p.smartHomeAccent, 1.2f, 16f)
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            ).apply {
                topMargin = dp(10f)
            }
            setOnClickListener {
                dialog.dismiss()
                showQuickDevicesManagerDialog()
            }
        }
        val tvQuick = TextView(this).apply {
            text = "하단 빠른 제어 기기 설정 ($quickCount/${AppPreferences.MAX_MONITOR_QUICK_DEVICES})"
            textSize = 15f
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(p.smartHomeAccent)
            layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
        }
        val ivArrow = ImageView(this).apply {
            setImageResource(R.drawable.ic_chevron_right)
            setColorFilter(p.smartHomeAccent)
            layoutParams = LinearLayout.LayoutParams(dp(20f), dp(20f))
        }
        quickRow.addView(tvQuick)
        quickRow.addView(ivArrow)
        dlg.layoutIntervalOptions.addView(quickRow)

        dlg.btnCloseMonitorSettings.setOnClickListener { dialog.dismiss() }
        dialog.show()
    }

    private fun showDeviceControllerDialog(sensor: BoundTempSensor) {
        val dialog = Dialog(this)
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE)
        val dlg = DialogDeviceControllerBinding.inflate(layoutInflater)
        dialog.setContentView(dlg.root)
        dialog.window?.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        dialog.window?.setLayout(
            (resources.displayMetrics.widthPixels * 0.92f).toInt(),
            ViewGroup.LayoutParams.WRAP_CONTENT
        )

        val p = paletteFor(prefs.getThemeId())
        dlg.dialogRoot.background = roundedBox(p.background, p.border, 1f, 26f)
        dlg.tvControlTitle.text = sensor.deviceName
        dlg.tvControlTitle.setTextColor(p.textPrimary)
        dlg.tvControlSubtitle.setTextColor(p.textSecondary)
        dlg.btnCloseControl.background = circleBox(p.surface, p.border, 1f)
        dlg.ivCloseControl.setColorFilter(p.textPrimary)
        dlg.tvControlLoadingMsg.setTextColor(p.textSecondary)

        dlg.layoutSetpointSection.background = roundedBox(p.surface, p.border, 1f, 18f)
        dlg.tvSetpointLabel.setTextColor(p.textSecondary)
        dlg.tvSetpointValue.setTextColor(p.textPrimary)
        dlg.btnTempMinus.background = roundedBox(p.surfaceVariant, p.border, 1f, 14f)
        dlg.btnTempMinus.setTextColor(p.textPrimary)
        dlg.btnTempPlus.background = roundedBox(p.surfaceVariant, p.border, 1f, 14f)
        dlg.btnTempPlus.setTextColor(p.textPrimary)

        dlg.layoutModeSection.background = roundedBox(p.surface, p.border, 1f, 18f)
        dlg.tvModeLabel.setTextColor(p.textSecondary)

        dlg.layoutFanSection.background = roundedBox(p.surface, p.border, 1f, 18f)
        dlg.tvFanLabel.setTextColor(p.textSecondary)

        dlg.layoutSensorOnlyInfo.background = roundedBox(p.surface, p.border, 1f, 18f)
        dlg.tvSensorOnlyNotice.setTextColor(p.textSecondary)
        dlg.tvSensorOnlyReadings.setTextColor(p.textPrimary)

        dlg.btnCloseControl.setOnClickListener { dialog.dismiss() }
        dialog.show()

        val token = prefs.getSmartThingsToken()
        val isDemo = prefs.isDemoMode() || sensor.deviceId.startsWith("demo-")

        if (!isDemo && token.isNullOrBlank()) {
            dlg.pbControlLoading.visibility = View.GONE
            dlg.tvControlLoadingMsg.text = "SmartThings 토큰이 설정되지 않았습니다."
            return
        }

        var currentState: DeviceControlState? = null
        var isSending = false

        fun renderControlState(st: DeviceControlState) {
            currentState = st
            dlg.tvControlTitle.text = st.deviceName

            val summaryParts = mutableListOf<String>()
            st.temperatureC?.let { summaryParts.add(formatTemp(it)) }
            st.humidityPercent?.let { summaryParts.add("$it%") }
            st.dustText?.let { summaryParts.add(it) }
            if (st.supportsSwitch) {
                summaryParts.add(if (st.isOn) "켜짐" else "꺼짐")
            } else {
                st.currentMode?.let { summaryParts.add(localizeModeLabel(it)) }
            }
            dlg.tvControlSubtitle.text = summaryParts.joinToString(" · ").ifBlank { "연결됨" }

            // 1. Power toggle
            if (st.supportsSwitch) {
                dlg.btnControlPower.visibility = View.VISIBLE
                val bg = if (st.isOn) p.smartHomeAccent else p.surface
                val fg = if (st.isOn) p.chipSelectedText else p.textPrimary
                dlg.btnControlPower.background = roundedBox(bg, if (st.isOn) p.smartHomeAccent else p.border, 1.2f, 18f)
                dlg.ivControlPower.setColorFilter(fg)
                dlg.tvControlPower.setTextColor(fg)
                dlg.tvControlPower.text = if (st.isOn) "전원 끄기 (켜짐)" else "전원 켜기 (꺼짐)"
            } else {
                dlg.btnControlPower.visibility = View.GONE
            }

            // 2. Target temperature stepper
            val hasSetpoint = st.supportsCoolingSetpoint || st.supportsHeatingSetpoint
            if (hasSetpoint) {
                dlg.layoutSetpointSection.visibility = View.VISIBLE
                val tempVal = st.coolingSetpoint ?: st.heatingSetpoint ?: 24
                dlg.tvSetpointValue.text = "${tempVal}°C"
            } else {
                dlg.layoutSetpointSection.visibility = View.GONE
            }

            // 3. Operating mode table (airConditionerMode / thermostatMode)
            if (st.supportedModes.isNotEmpty() && st.modeCapabilityId != null && st.modeCommandName != null) {
                dlg.layoutModeSection.visibility = View.VISIBLE
                populateOptionTable(
                    container = dlg.layoutModeChips,
                    options = st.supportedModes,
                    selectedOption = st.currentMode,
                    labelMapper = ::localizeModeLabel,
                    palette = p
                ) { mode ->
                    if (isSending) return@populateOptionTable
                    isSending = true
                    lifecycleScope.launch {
                        val res = runCatching {
                            if (!isDemo) {
                                smartThingsProvider.sendDeviceCommand(
                                    token = token!!,
                                    deviceId = st.deviceId,
                                    componentId = st.componentId,
                                    capability = st.modeCapabilityId,
                                    command = st.modeCommandName,
                                    arguments = listOf(mode)
                                )
                            }
                        }
                        isSending = false
                        res.onSuccess {
                            val updated = st.copy(currentMode = mode)
                            prefs.saveLastDeviceOnState(updated.deviceId, updated.toSavedOnState())
                            renderControlState(updated)
                        }.onFailure { err ->
                            Toast.makeText(this@MonitorActivity, err.message ?: "모드 변경 실패", Toast.LENGTH_SHORT).show()
                        }
                    }
                }
            } else {
                dlg.layoutModeSection.visibility = View.GONE
            }

            // 4. Fan speed table
            if (st.supportedFanModes.isNotEmpty() && st.fanCapabilityId != null && st.fanCommandName != null) {
                dlg.layoutFanSection.visibility = View.VISIBLE
                populateOptionTable(
                    container = dlg.layoutFanChips,
                    options = st.supportedFanModes,
                    selectedOption = st.fanMode,
                    labelMapper = ::localizeFanLabel,
                    palette = p
                ) { fan ->
                    if (isSending) return@populateOptionTable
                    isSending = true
                    lifecycleScope.launch {
                        val res = runCatching {
                            if (!isDemo) {
                                val argValue: Any = if (st.fanArgIsInt) (fan.toIntOrNull() ?: fan) else fan
                                smartThingsProvider.sendDeviceCommand(
                                    token = token!!,
                                    deviceId = st.deviceId,
                                    componentId = st.componentId,
                                    capability = st.fanCapabilityId,
                                    command = st.fanCommandName,
                                    arguments = listOf(argValue)
                                )
                            }
                        }
                        isSending = false
                        res.onSuccess {
                            val updated = st.copy(fanMode = fan)
                            prefs.saveLastDeviceOnState(updated.deviceId, updated.toSavedOnState())
                            renderControlState(updated)
                        }.onFailure { err ->
                            Toast.makeText(this@MonitorActivity, err.message ?: "풍량 변경 실패", Toast.LENGTH_SHORT).show()
                        }
                    }
                }
            } else {
                dlg.layoutFanSection.visibility = View.GONE
            }

            // 5. Sensor-only info
            if (!st.hasAnyControl) {
                dlg.layoutSensorOnlyInfo.visibility = View.VISIBLE
                val lines = mutableListOf<String>()
                st.temperatureC?.let { lines.add("온도: ${formatTemp(it)}") }
                st.humidityPercent?.let { lines.add("습도: $it%") }
                st.dustText?.let { lines.add("미세먼지: $it") }
                st.batteryPercent?.let { lines.add("배터리: $it%") }
                dlg.tvSensorOnlyReadings.text = lines.joinToString("\n").ifBlank { "측정값 없음" }
            } else {
                dlg.layoutSensorOnlyInfo.visibility = View.GONE
            }
        }

        // Power click
        dlg.btnControlPower.setOnClickListener {
            val st = currentState ?: return@setOnClickListener
            if (isSending) return@setOnClickListener
            isSending = true
            val nextOn = !st.isOn
            if (!nextOn) {
                prefs.saveLastDeviceOnState(st.deviceId, st.toSavedOnState())
            }
            val savedOnState = if (nextOn) prefs.getLastDeviceOnState(st.deviceId) else null
            lifecycleScope.launch {
                val res = runCatching {
                    if (!isDemo) {
                        smartThingsProvider.sendDeviceCommand(
                            token = token!!,
                            deviceId = st.deviceId,
                            componentId = st.componentId,
                            capability = "switch",
                            command = if (nextOn) "on" else "off"
                        )
                        if (nextOn && savedOnState != null) {
                            smartThingsProvider.restoreSavedOnState(
                                token = token,
                                deviceId = st.deviceId,
                                componentId = st.componentId,
                                saved = savedOnState
                            )
                        }
                    }
                }
                isSending = false
                res.onSuccess {
                    val updated = if (nextOn && savedOnState != null) {
                        st.copy(
                            isOn = true,
                            coolingSetpoint = savedOnState.coolingSetpoint ?: st.coolingSetpoint,
                            heatingSetpoint = savedOnState.heatingSetpoint ?: st.heatingSetpoint,
                            currentMode = savedOnState.currentMode ?: st.currentMode,
                            fanMode = savedOnState.fanMode ?: st.fanMode,
                            levelPercent = savedOnState.levelPercent ?: st.levelPercent
                        )
                    } else {
                        st.copy(isOn = nextOn)
                    }
                    renderControlState(updated)
                }.onFailure { err ->
                    Toast.makeText(this@MonitorActivity, err.message ?: "전원 제어 실패", Toast.LENGTH_SHORT).show()
                }
            }
        }

        // Setpoint +/- clicks
        fun stepSetpoint(delta: Int) {
            val st = currentState ?: return
            if (isSending) return
            val isCooling = st.supportsCoolingSetpoint
            val current = (if (isCooling) st.coolingSetpoint else st.heatingSetpoint) ?: 24
            val min = if (isCooling) st.coolingMin else st.heatingMin
            val max = if (isCooling) st.coolingMax else st.heatingMax
            val next = (current + delta).coerceIn(min, max)
            if (next == current) return

            isSending = true
            lifecycleScope.launch {
                val res = runCatching {
                    if (!isDemo) {
                        smartThingsProvider.sendDeviceCommand(
                            token = token!!,
                            deviceId = st.deviceId,
                            componentId = st.componentId,
                            capability = if (isCooling) "thermostatCoolingSetpoint" else "thermostatHeatingSetpoint",
                            command = if (isCooling) "setCoolingSetpoint" else "setHeatingSetpoint",
                            arguments = listOf(next)
                        )
                    }
                }
                isSending = false
                res.onSuccess {
                    val updated = if (isCooling) st.copy(coolingSetpoint = next) else st.copy(heatingSetpoint = next)
                    prefs.saveLastDeviceOnState(updated.deviceId, updated.toSavedOnState())
                    renderControlState(updated)
                }.onFailure { err ->
                    Toast.makeText(this@MonitorActivity, err.message ?: "희망 온도 변경 실패", Toast.LENGTH_SHORT).show()
                }
            }
        }

        dlg.btnTempMinus.setOnClickListener { stepSetpoint(-1) }
        dlg.btnTempPlus.setOnClickListener { stepSetpoint(+1) }

        // Fetch initial control state
        lifecycleScope.launch {
            val result = runCatching {
                if (isDemo) {
                    SmartThingsProvider.demoControlState(sensor.deviceId, sensor.deviceName)
                } else {
                    smartThingsProvider.fetchDeviceControlState(
                        token = token!!,
                        deviceId = sensor.deviceId,
                        componentId = sensor.componentId,
                        fallbackName = sensor.deviceName
                    )
                }
            }
            result.onSuccess { state ->
                if (state.isOn) {
                    prefs.saveLastDeviceOnState(state.deviceId, state.toSavedOnState())
                }
                dlg.layoutControlLoading.visibility = View.GONE
                dlg.scrollControlContent.visibility = View.VISIBLE
                renderControlState(state)
            }.onFailure { err ->
                dlg.pbControlLoading.visibility = View.GONE
                dlg.tvControlLoadingMsg.text = err.message ?: "기기 정보를 불러오지 못했습니다."
            }
        }
    }

    /**
     * Renders selectable controller options as an equal-width rectangular table:
     * - 1..4 options: single row split evenly across full width
     * - 5+ options: rows of up to 3 evenly split cells
     */
    private fun populateOptionTable(
        container: LinearLayout,
        options: List<String>,
        selectedOption: String?,
        labelMapper: (String) -> String,
        palette: MaruiPalette,
        onOptionClick: (String) -> Unit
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
                val hDivider = View(this).apply {
                    layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.MATCH_PARENT,
                        strokePx
                    )
                    setBackgroundColor(palette.border)
                }
                container.addView(hDivider)
            }

            val rowLayout = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                )
            }

            val lastColIndex = rowItems.lastIndex
            rowItems.forEachIndexed { colIndex, option ->
                if (colIndex > 0) {
                    val vDivider = View(this).apply {
                        layoutParams = LinearLayout.LayoutParams(
                            strokePx,
                            LinearLayout.LayoutParams.MATCH_PARENT
                        )
                        setBackgroundColor(palette.border)
                    }
                    rowLayout.addView(vDivider)
                }

                val selected = option.equals(selectedOption, ignoreCase = true)
                val tl = if (rowIndex == 0 && colIndex == 0) outerRadiusPx else 0f
                val tr = if (rowIndex == 0 && colIndex == lastColIndex) outerRadiusPx else 0f
                val br = if (rowIndex == lastRowIndex && colIndex == lastColIndex) outerRadiusPx else 0f
                val bl = if (rowIndex == lastRowIndex && colIndex == 0) outerRadiusPx else 0f

                val cellBg = android.graphics.drawable.GradientDrawable().apply {
                    shape = android.graphics.drawable.GradientDrawable.RECTANGLE
                    cornerRadii = floatArrayOf(tl, tl, tr, tr, br, br, bl, bl)
                    setColor(if (selected) palette.chipSelectedBg else palette.surfaceVariant)
                }

                val cell = TextView(this).apply {
                    text = labelMapper(option)
                    textSize = 14f
                    gravity = Gravity.CENTER
                    maxLines = 1
                    ellipsize = android.text.TextUtils.TruncateAt.END
                    setTypeface(typeface, if (selected) Typeface.BOLD else Typeface.NORMAL)
                    setTextColor(if (selected) palette.chipSelectedText else palette.textPrimary)
                    background = cellBg
                    layoutParams = LinearLayout.LayoutParams(0, dp(46f), 1f)
                    setPadding(dp(6f), 0, dp(6f), 0)
                    setOnClickListener { onOptionClick(option) }
                }
                rowLayout.addView(cell)
            }

            container.addView(rowLayout)
        }
    }

    private fun localizeModeLabel(raw: String): String = when (raw.lowercase().trim()) {
        "auto" -> "자동"
        "cool" -> "냉방"
        "dry" -> "제습"
        "wind", "fanonly" -> "송풍"
        "heat" -> "난방"
        "off" -> "꺼짐"
        "away", "eco", "energysaveheat", "energy save heat", "asleep" -> "외출"
        "rush hour", "emergency heat" -> "급속 난방"
        "aicomfort" -> "AI 쾌적"
        else -> raw
    }

    private fun localizeFanLabel(raw: String): String = when (raw.lowercase()) {
        "auto" -> "자동"
        "low" -> "약"
        "medium" -> "중"
        "high" -> "강"
        "turbo", "max" -> "터보"
        "sleep" -> "취침"
        "quiet", "windfree" -> "무풍/저소음"
        "smart" -> "스마트"
        else -> raw
    }

    private fun formatIntervalLabel(seconds: Int): String = when {
        seconds < 60 -> "${seconds}초"
        seconds < 3600 -> "${seconds / 60}분"
        else -> "${seconds / 3600}시간"
    }

    private fun formatTemp(tempC: Double): String = String.format(Locale.US, "%.1f°C", tempC)

    private fun showWidgetSettingsDialog(
        widgetKey: String,
        displayName: String,
        tempSlot: MonitorRoomSlot?,
        isHumidity: Boolean,
        isDust: Boolean
    ) {
        val dialog = Dialog(this)
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE)
        val dlg = DialogWidgetSettingsBinding.inflate(layoutInflater)
        dialog.setContentView(dlg.root)
        dialog.window?.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        dialog.window?.setLayout(
            (resources.displayMetrics.widthPixels * 0.90f).toInt(),
            ViewGroup.LayoutParams.WRAP_CONTENT
        )

        val p = paletteFor(prefs.getThemeId())
        dlg.dialogRoot.background = roundedBox(p.background, p.border, 1f, 26f)
        dlg.tvWidgetSettingsTitle.text = "$displayName 위젯 설정"
        dlg.tvWidgetSettingsTitle.setTextColor(p.textPrimary)
        dlg.tvWidgetSettingsSub.setTextColor(p.textSecondary)
        dlg.btnCloseWidgetSettings.background = circleBox(p.surface, p.border, 1f)
        dlg.ivCloseWidgetSettings.setColorFilter(p.textPrimary)

        dlg.rowSourceDevice.background = roundedBox(p.surface, p.border, 1f, 18f)
        dlg.ivRowSourceIcon.setColorFilter(p.smartHomeAccent)
        dlg.tvRowSourceTitle.setTextColor(p.textPrimary)
        dlg.ivRowSourceArrow.setColorFilter(p.textMuted)

        dlg.rowControlDevice.background = roundedBox(p.surface, p.border, 1f, 18f)
        dlg.ivRowControlIcon.setColorFilter(p.assistantAccent)
        dlg.tvRowControlTitle.setTextColor(p.textPrimary)
        dlg.ivRowControlArrow.setColorFilter(p.textMuted)

        fun refreshRowLabels() {
            val sourceDevice = when {
                tempSlot != null -> prefs.getRoomTempSensors()[tempSlot.key]
                isHumidity -> prefs.getHumiditySensor()
                isDust -> prefs.getDustSensor()
                else -> null
            }
            val controlDevice = prefs.getWidgetControlDevice(widgetKey)

            dlg.tvRowSourceValue.text = sourceDevice?.deviceName ?: "미연결 · 탭하여 선택"
            dlg.tvRowSourceValue.setTextColor(
                if (sourceDevice != null) p.smartHomeAccent else p.textMuted
            )

            dlg.tvRowControlValue.text = controlDevice?.deviceName ?: "미연결 · 탭하여 선택"
            dlg.tvRowControlValue.setTextColor(
                if (controlDevice != null) p.assistantAccent else p.textMuted
            )
        }

        dlg.rowSourceDevice.setOnClickListener {
            when {
                tempSlot != null -> showTemperatureSensorPickerDialog(tempSlot) { refreshRowLabels() }
                isHumidity -> showHumiditySensorPickerDialog { refreshRowLabels() }
                isDust -> showDustSensorPickerDialog { refreshRowLabels() }
            }
        }

        dlg.rowControlDevice.setOnClickListener {
            val requiredCaps = when {
                tempSlot != null -> setOf("temperatureMeasurement")
                isHumidity -> setOf("relativeHumidityMeasurement")
                isDust -> setOf("dustSensor", "fineDustSensor", "veryFineDustSensor")
                else -> emptySet()
            }
            showControlDevicePickerDialog(widgetKey, displayName, requiredCaps) { refreshRowLabels() }
        }

        dlg.btnCloseWidgetSettings.setOnClickListener { dialog.dismiss() }
        refreshRowLabels()
        dialog.show()
    }

    private fun showControlDevicePickerDialog(
        widgetKey: String,
        displayName: String,
        requiredCapabilities: Set<String>,
        onUpdated: () -> Unit
    ) {
        val dialog = Dialog(this)
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE)
        val dlg = DialogTempSensorPickerBinding.inflate(layoutInflater)
        dialog.setContentView(dlg.root)
        dialog.window?.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        dialog.window?.setLayout(
            (resources.displayMetrics.widthPixels * 0.92f).toInt(),
            ViewGroup.LayoutParams.WRAP_CONTENT
        )

        val p = paletteFor(prefs.getThemeId())
        val currentBound = prefs.getWidgetControlDevice(widgetKey)

        dlg.dialogRoot.background = roundedBox(p.background, p.border, 1f, 26f)
        dlg.tvTempPickerTitle.text = "$displayName 제어 기기 선택"
        dlg.tvTempPickerTitle.setTextColor(p.textPrimary)
        dlg.tvTempPickerSub.text = "관련 센서가 있는 제어 기기를 우선 표시합니다"
        dlg.tvTempPickerSub.setTextColor(p.textSecondary)
        dlg.btnCloseTempPicker.background = circleBox(p.surface, p.border, 1f)
        dlg.ivCloseTempPicker.setColorFilter(p.textPrimary)
        dlg.tvTempLoadingMsg.text = "제어 가능한 기기를 불러오는 중..."
        dlg.tvTempLoadingMsg.setTextColor(p.textSecondary)

        dlg.btnToggleAllDevices.background = roundedBox(p.surfaceVariant, p.border, 1f, 14f)
        dlg.btnToggleAllDevices.setTextColor(p.textPrimary)

        dlg.btnUnbindTempSensor.background = roundedBox(p.surfaceVariant, p.border, 1f, 14f)
        dlg.btnUnbindTempSensor.setTextColor(p.danger)
        dlg.btnUnbindTempSensor.visibility = if (currentBound != null) View.VISIBLE else View.GONE
        dlg.btnUnbindTempSensor.setOnClickListener {
            prefs.setWidgetControlDevice(widgetKey, null)
            onUpdated()
            Toast.makeText(this, "$displayName 제어 기기 연결을 해제했습니다.", Toast.LENGTH_SHORT).show()
            dialog.dismiss()
        }

        dlg.btnCloseTempPicker.setOnClickListener { dialog.dismiss() }
        dialog.show()

        val token = prefs.getSmartThingsToken()
        val isDemo = prefs.isDemoMode()

        if (token.isNullOrBlank() && !isDemo) {
            dlg.pbTempLoading.visibility = View.GONE
            dlg.tvTempLoadingMsg.text =
                "SmartThings 토큰이 설정되지 않았습니다.\n스마트홈 설정(⚙️)에서 토큰을 입력하거나 데모 모드를 켜주세요."
            return
        }

        lifecycleScope.launch {
            val result = runCatching {
                if (isDemo && token.isNullOrBlank()) {
                    val allDemo = SmartThingsProvider.demoDevices().filter { it.supportsSwitch }
                    val matchedDemo = allDemo.filter { d ->
                        when {
                            "temperatureMeasurement" in requiredCapabilities ->
                                d.name.contains("에어컨") || d.name.contains("공기청정")
                            "relativeHumidityMeasurement" in requiredCapabilities ->
                                d.name.contains("제습") || d.name.contains("에어컨")
                            "dustSensor" in requiredCapabilities ->
                                d.name.contains("공기청정")
                            else -> true
                        }
                    }
                    Pair(matchedDemo, allDemo)
                } else {
                    smartThingsProvider.fetchControllableDevicesPartitioned(token!!, requiredCapabilities)
                }
            }

            result.onSuccess { (matchedDevices, allDevices) ->
                if (allDevices.isEmpty()) {
                    dlg.pbTempLoading.visibility = View.GONE
                    dlg.tvTempLoadingMsg.text = "제어 가능한 SmartThings 기기가 없습니다."
                } else {
                    var showAll = matchedDevices.isEmpty()

                    fun renderList() {
                        val listToShow = if (showAll) allDevices else matchedDevices
                        dlg.layoutTempLoading.visibility = View.GONE
                        dlg.scrollTempDevices.visibility = View.VISIBLE
                        dlg.tvTempPickerSub.text = if (showAll) {
                            "전체 제어 가능 기기 (${allDevices.size}개)"
                        } else {
                            "관련 측정·제어 가능 기기 (${matchedDevices.size}개)"
                        }

                        if (allDevices.size > matchedDevices.size && matchedDevices.isNotEmpty()) {
                            dlg.btnToggleAllDevices.visibility = View.VISIBLE
                            dlg.btnToggleAllDevices.text = if (showAll) {
                                "관련 기기만 보기 (${matchedDevices.size}개)"
                            } else {
                                "모든 제어 기기 보기 (${allDevices.size}개)"
                            }
                        } else {
                            dlg.btnToggleAllDevices.visibility = View.GONE
                        }

                        populateControlDeviceList(
                            container = dlg.layoutTempDeviceList,
                            devices = listToShow,
                            currentBound = currentBound,
                            palette = p,
                            onSelected = { chosen ->
                                val target = BoundTempSensor(
                                    deviceId = chosen.id,
                                    componentId = chosen.componentId,
                                    deviceName = chosen.name
                                )
                                prefs.setWidgetControlDevice(widgetKey, target)
                                onUpdated()
                                Toast.makeText(
                                    this@MonitorActivity,
                                    "$displayName 제어 기기 → '${chosen.name}' 연결 완료",
                                    Toast.LENGTH_SHORT
                                ).show()
                                dialog.dismiss()
                            }
                        )
                    }

                    dlg.btnToggleAllDevices.setOnClickListener {
                        showAll = !showAll
                        renderList()
                    }
                    renderList()
                }
            }.onFailure { err ->
                dlg.pbTempLoading.visibility = View.GONE
                dlg.tvTempLoadingMsg.text = err.message ?: "기기 목록을 불러오지 못했습니다."
            }
        }
    }

    private fun populateControlDeviceList(
        container: LinearLayout,
        devices: List<SmartHomeDevice>,
        currentBound: BoundTempSensor?,
        palette: MaruiPalette,
        onSelected: (SmartHomeDevice) -> Unit
    ) {
        container.removeAllViews()
        devices.forEachIndexed { idx, device ->
            val isSelected = currentBound?.deviceId == device.id &&
                currentBound.componentId == device.componentId

            val row = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER_VERTICAL
                setPadding(dp(14f), dp(12f), dp(14f), dp(12f))
                background = roundedBox(
                    fillColor = if (isSelected) palette.surfaceActive else palette.surface,
                    strokeColor = if (isSelected) palette.assistantAccent else palette.border,
                    strokeWidthDp = if (isSelected) 1.8f else 1f,
                    radiusDp = 16f
                )
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                ).apply {
                    if (idx > 0) topMargin = dp(8f)
                }
                setOnClickListener { onSelected(device) }
            }

            val icon = ImageView(this).apply {
                setImageResource(deviceIconRes(device.category))
                setColorFilter(if (isSelected) palette.assistantAccent else palette.textSecondary)
                layoutParams = LinearLayout.LayoutParams(dp(24f), dp(24f))
            }
            row.addView(icon)

            val infoCol = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f).apply {
                    marginStart = dp(12f)
                }
            }
            val tvName = TextView(this).apply {
                text = device.name
                textSize = 15f
                setTypeface(typeface, Typeface.BOLD)
                setTextColor(palette.textPrimary)
            }
            val tvRoom = TextView(this).apply {
                text = if (device.supportsSwitch) {
                    "${device.roomName} · ${if (device.isOn) "켜짐" else "꺼짐"}"
                } else {
                    device.roomName
                }
                textSize = 12f
                setTextColor(palette.textSecondary)
            }
            infoCol.addView(tvName)
            infoCol.addView(tvRoom)
            row.addView(infoCol)

            if (isSelected) {
                val checkWrap = LinearLayout(this).apply {
                    gravity = Gravity.CENTER
                    layoutParams = LinearLayout.LayoutParams(dp(24f), dp(24f))
                    background = circleBox(palette.assistantAccent)
                }
                val ivCheck = ImageView(this).apply {
                    setImageResource(R.drawable.ic_check)
                    setColorFilter(palette.chipSelectedText)
                    layoutParams = LinearLayout.LayoutParams(dp(14f), dp(14f))
                }
                checkWrap.addView(ivCheck)
                row.addView(checkWrap)
            }

            container.addView(row)
        }
    }

    private fun toQuickSmartHomeDevice(dev: BoundTempSensor): SmartHomeDevice = SmartHomeDevice(
        id = dev.deviceId,
        provider = ProviderType.SMARTTHINGS,
        name = dev.deviceName,
        originalRoomId = null,
        originalRoomName = null,
        roomName = "",
        category = DeviceCategory.OTHER,
        supportsSwitch = true,
        isOn = quickDeviceIsOn[dev.deviceId] ?: false,
        componentId = dev.componentId
    )

    private fun isRoutineQuickSlot(slot: BoundTempSensor): Boolean =
        slot.componentId == ROUTINE_SLOT_COMPONENT || slot.deviceId.startsWith(ROUTINE_SLOT_PREFIX)

    private fun quickDeviceIconRes(deviceName: String, isOn: Boolean): Int {
        // 추후 다른 기기 전용 이미지를 추가할 때 여기에 분기를 추가하세요.
        return when {
            deviceName.contains("조명") -> if (isOn) R.drawable.ic_light_on else R.drawable.ic_light_off
            deviceName.contains("환기") || deviceName.contains("전열") -> R.drawable.ic_ventilation
            deviceName.contains("청소기") || deviceName.contains("제트봇") -> R.drawable.ic_robot_vacuum
            else -> R.drawable.ic_power
        }
    }

    private fun renderQuickControlWidgets() {
        val p = paletteFor(prefs.getThemeId())
        val quickDevices = prefs.getMonitorQuickDevices()
        val container = binding.layoutQuickControlRow
        container.removeAllViews()

        if (quickDevices.isEmpty()) {
            val addCard = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER
                setPadding(dp(20f), dp(14f), dp(20f), dp(14f))
                background = roundedBox(p.surface, p.border, 1f, 20f)
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.WRAP_CONTENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                )
                setOnClickListener { showQuickDevicesManagerDialog() }
                setOnLongClickListener {
                    showQuickDevicesManagerDialog()
                    true
                }
            }
            val icon = ImageView(this).apply {
                setImageResource(R.drawable.ic_light_off)
                setColorFilter(p.textMuted)
                layoutParams = LinearLayout.LayoutParams(dp(20f), dp(20f))
            }
            val label = TextView(this).apply {
                text = "빠른 제어 기기 추가 (최대 3개)"
                textSize = 13f
                setTextColor(p.textSecondary)
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.WRAP_CONTENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                ).apply { marginStart = dp(8f) }
            }
            addCard.addView(icon)
            addCard.addView(label)
            container.addView(addCard)
            return
        }

        quickDevices.forEachIndexed { idx, dev ->
            val isRoutine = isRoutineQuickSlot(dev)
            val isOn = if (isRoutine) false else (quickDeviceIsOn[dev.deviceId] ?: false)
            val busyLabel = quickDeviceBusyLabel[dev.deviceId]
            val isBusy = busyLabel != null
            val isLight = !isRoutine && dev.deviceName.contains("조명")

            // Icon-style vertical item (Large Circular Icon + Device/Routine Name below)
            val itemLayout = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                gravity = Gravity.CENTER_HORIZONTAL
                isClickable = true
                isFocusable = true
                layoutParams = LinearLayout.LayoutParams(dp(128f), LinearLayout.LayoutParams.WRAP_CONTENT).apply {
                    if (idx > 0) marginStart = dp(18f)
                }
                setOnClickListener { onQuickDeviceClicked(dev) }
                setOnLongClickListener {
                    showQuickDevicesManagerDialog()
                    true
                }
            }

            // Large circular icon container for effortless touch
            val activeAccent = when {
                isRoutine -> p.assistantAccent
                isLight -> p.monitorAccent
                else -> p.smartHomeAccent
            }
            val activeFill = when {
                isRoutine -> p.assistantAccentSoft
                isLight -> p.monitorAccentSoft
                else -> p.surfaceActive
            }
            val iconCircle = LinearLayout(this).apply {
                gravity = Gravity.CENTER
                layoutParams = LinearLayout.LayoutParams(dp(84f), dp(84f))
                background = circleBox(
                    fillColor = if (isRoutine || isOn) activeFill else p.surface,
                    strokeColor = if (isRoutine || isOn) activeAccent else p.border,
                    strokeWidthDp = if (isRoutine || isOn) 2.2f else 1.2f
                )
            }

            if (isBusy) {
                val pb = ProgressBar(this).apply {
                    indeterminateTintList = ColorStateList.valueOf(activeAccent)
                    layoutParams = LinearLayout.LayoutParams(dp(34f), dp(34f))
                }
                iconCircle.addView(pb)
            } else {
                val ivIcon = ImageView(this).apply {
                    setImageResource(
                        if (isRoutine) routineIconRes(dev.deviceName) else quickDeviceIconRes(dev.deviceName, isOn)
                    )
                    setColorFilter(if (isRoutine || isOn) activeAccent else p.textMuted)
                    layoutParams = LinearLayout.LayoutParams(dp(40f), dp(40f))
                }
                iconCircle.addView(ivIcon)
            }
            itemLayout.addView(iconCircle)

            // Device/Routine Name below icon
            val tvName = TextView(this).apply {
                text = if (isBusy) busyLabel else dev.deviceName
                textSize = 15f
                gravity = Gravity.CENTER
                maxLines = 1
                ellipsize = TextUtils.TruncateAt.END
                setTypeface(typeface, if (isRoutine || isOn) Typeface.BOLD else Typeface.NORMAL)
                setTextColor(
                    when {
                        isBusy -> p.monitorAccent
                        isOn -> p.textPrimary
                        else -> p.textSecondary
                    }
                )
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                ).apply { topMargin = dp(10f) }
            }
            itemLayout.addView(tvName)

            container.addView(itemLayout)
        }
    }

    private fun onQuickDeviceClicked(dev: BoundTempSensor) {
        if (dev.deviceId in quickDeviceBusyLabel) return

        if (isRoutineQuickSlot(dev)) {
            val routineId = dev.deviceId.removePrefix(ROUTINE_SLOT_PREFIX)
            val routine = prefs.getRoutines().firstOrNull { it.manual && it.id == routineId }
            if (routine == null) {
                Toast.makeText(this, "삭제된 루틴입니다. 길게 눌러 다른 루틴이나 기기로 변경하세요.", Toast.LENGTH_SHORT).show()
                return
            }
            quickDeviceBusyLabel[dev.deviceId] = "실행 중..."
            renderQuickControlWidgets()
            lifecycleScope.launch {
                val summary = RoutineExecutor.runRoutine(this@MonitorActivity, prefs, routine, smartThingsProvider)
                quickDeviceBusyLabel.remove(dev.deviceId)
                renderQuickControlWidgets()
                val startAt = summary.scheduledStartMillis
                val msg = when {
                    startAt != null -> "'${summary.routineName}' ${formatRoutineStartTime(startAt)} 시작 예정"
                    summary.failCount == 0 -> "'${summary.routineName}' 실행 완료"
                    else -> "'${summary.routineName}' 일부 실패 (성공 ${summary.successCount}, 실패 ${summary.failCount})"
                }
                Toast.makeText(this@MonitorActivity, msg, Toast.LENGTH_SHORT).show()
                if (startAt == null) refreshIndoorSensors()
            }
            return
        }

        val isDemo = prefs.isDemoMode() || dev.deviceId.startsWith("demo-")
        val intervalMs = prefs.getToggleIntervalMs()
        val intervalText = String.format(Locale.US, "%.1f초", intervalMs / 1000.0)
        val smartHomeDevice = toQuickSmartHomeDevice(dev)

        quickDeviceBusyLabel[dev.deviceId] = "상태 확인 중..."
        renderQuickControlWidgets()

        lifecycleScope.launch {
            val stToken = prefs.getSmartThingsToken()
            val result = runCatching {
                smartHomeRepository.syncThenToggle(
                    device = smartHomeDevice,
                    isDemoMode = isDemo,
                    intervalMs = intervalMs,
                    onStatusSynced = { synced ->
                        quickDeviceIsOn[dev.deviceId] = synced.isOn
                        quickDeviceBusyLabel[dev.deviceId] = "대기 ($intervalText)"
                        renderQuickControlWidgets()
                        if (synced.isOn && !isDemo && !stToken.isNullOrBlank()) {
                            lifecycleScope.launch {
                                runCatching {
                                    smartThingsProvider.fetchDeviceControlState(
                                        token = stToken,
                                        deviceId = dev.deviceId,
                                        componentId = dev.componentId,
                                        fallbackName = dev.deviceName
                                    )
                                }.onSuccess { curState ->
                                    prefs.saveLastDeviceOnState(dev.deviceId, curState.toSavedOnState())
                                }
                            }
                        }
                    }
                )
            }
            result.onSuccess { finalSnap ->
                quickDeviceIsOn[dev.deviceId] = finalSnap.isOn
                if (finalSnap.isOn && !isDemo && !stToken.isNullOrBlank()) {
                    val savedOnState = prefs.getLastDeviceOnState(dev.deviceId)
                    if (savedOnState != null) {
                        quickDeviceBusyLabel[dev.deviceId] = "이전 상태 복원 중..."
                        renderQuickControlWidgets()
                        runCatching {
                            smartThingsProvider.restoreSavedOnState(
                                token = stToken,
                                deviceId = dev.deviceId,
                                componentId = dev.componentId,
                                saved = savedOnState
                            )
                        }
                    }
                }
            }.onFailure { err ->
                Toast.makeText(
                    this@MonitorActivity,
                    "${dev.deviceName}: ${err.message ?: "제어 실패"}",
                    Toast.LENGTH_SHORT
                ).show()
            }
            quickDeviceBusyLabel.remove(dev.deviceId)
            renderQuickControlWidgets()
        }
    }

    private fun showQuickDevicesManagerDialog() {
        val dialog = Dialog(this)
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE)
        val dlg = DialogMonitorSettingsBinding.inflate(layoutInflater)
        dialog.setContentView(dlg.root)
        dialog.window?.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        dialog.window?.setLayout(
            (resources.displayMetrics.widthPixels * 0.90f).toInt(),
            ViewGroup.LayoutParams.WRAP_CONTENT
        )

        val p = paletteFor(prefs.getThemeId())
        dlg.dialogRoot.background = roundedBox(p.background, p.border, 1f, 26f)
        dlg.tvMonitorSettingsTitle.text = "빠른 제어 슬롯 설정"
        dlg.tvMonitorSettingsTitle.setTextColor(p.textPrimary)
        dlg.tvMonitorSettingsSub.text = "하단에 표시할 기기 또는 복합 루틴을 최대 3개까지 설정할 수 있습니다"
        dlg.tvMonitorSettingsSub.setTextColor(p.textSecondary)
        dlg.btnCloseMonitorSettings.background = circleBox(p.surface, p.border, 1f)
        dlg.ivCloseMonitorSettings.setColorFilter(p.textPrimary)

        fun renderSlots() {
            val list = prefs.getMonitorQuickDevices().toMutableList()
            dlg.layoutIntervalOptions.removeAllViews()

            for (slotIndex in 0 until AppPreferences.MAX_MONITOR_QUICK_DEVICES) {
                val existing = list.getOrNull(slotIndex)
                val row = LinearLayout(this).apply {
                    orientation = LinearLayout.HORIZONTAL
                    gravity = Gravity.CENTER_VERTICAL
                    setPadding(dp(16f), dp(14f), dp(14f), dp(14f))
                    background = roundedBox(
                        fillColor = if (existing != null) p.surfaceActive else p.surface,
                        strokeColor = if (existing != null) p.smartHomeAccent else p.border,
                        strokeWidthDp = if (existing != null) 1.4f else 1f,
                        radiusDp = 16f
                    )
                    layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.MATCH_PARENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT
                    ).apply {
                        if (slotIndex > 0) topMargin = dp(10f)
                    }
                    setOnClickListener {
                        showQuickSlotPickerDialog(slotIndex, existing) {
                            renderSlots()
                            renderQuickControlWidgets()
                            refreshIndoorSensors()
                        }
                    }
                }

                val col = LinearLayout(this).apply {
                    orientation = LinearLayout.VERTICAL
                    layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
                }
                val tvSlot = TextView(this).apply {
                    text = "슬롯 ${slotIndex + 1}"
                    textSize = 12f
                    setTextColor(p.textSecondary)
                }
                val tvName = TextView(this).apply {
                    text = when {
                        existing == null -> "비어 있음 · 탭하여 기기 또는 루틴 추가"
                        isRoutineQuickSlot(existing) -> "[루틴] ${existing.deviceName}"
                        else -> existing.deviceName
                    }
                    textSize = 15f
                    setTypeface(typeface, if (existing != null) Typeface.BOLD else Typeface.NORMAL)
                    setTextColor(if (existing != null) p.textPrimary else p.textMuted)
                }
                col.addView(tvSlot)
                col.addView(tvName)
                row.addView(col)

                val arrow = ImageView(this).apply {
                    setImageResource(R.drawable.ic_chevron_right)
                    setColorFilter(if (existing != null) p.smartHomeAccent else p.textMuted)
                    layoutParams = LinearLayout.LayoutParams(dp(20f), dp(20f))
                }
                row.addView(arrow)

                dlg.layoutIntervalOptions.addView(row)
            }
        }

        dlg.btnCloseMonitorSettings.setOnClickListener { dialog.dismiss() }
        renderSlots()
        dialog.show()
    }

    private fun showQuickSlotPickerDialog(
        slotIndex: Int,
        currentDevice: BoundTempSensor?,
        onUpdated: () -> Unit
    ) {
        val dialog = Dialog(this)
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE)
        val dlg = DialogTempSensorPickerBinding.inflate(layoutInflater)
        dialog.setContentView(dlg.root)
        dialog.window?.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        dialog.window?.setLayout(
            (resources.displayMetrics.widthPixels * 0.92f).toInt(),
            ViewGroup.LayoutParams.WRAP_CONTENT
        )

        val p = paletteFor(prefs.getThemeId())
        dlg.dialogRoot.background = roundedBox(p.background, p.border, 1f, 26f)
        dlg.tvTempPickerTitle.text = "빠른 제어 슬롯 ${slotIndex + 1} 선택"
        dlg.tvTempPickerTitle.setTextColor(p.textPrimary)
        dlg.tvTempPickerSub.text = "복합 루틴 또는 전원(On/Off) 제어 기기를 선택하세요"
        dlg.tvTempPickerSub.setTextColor(p.textSecondary)
        dlg.btnCloseTempPicker.background = circleBox(p.surface, p.border, 1f)
        dlg.ivCloseTempPicker.setColorFilter(p.textPrimary)
        dlg.tvTempLoadingMsg.text = "루틴 및 기기 목록을 불러오는 중..."
        dlg.tvTempLoadingMsg.setTextColor(p.textSecondary)

        dlg.btnUnbindTempSensor.background = roundedBox(p.surfaceVariant, p.border, 1f, 14f)
        dlg.btnUnbindTempSensor.setTextColor(p.danger)
        dlg.btnUnbindTempSensor.text = "이 슬롯 제거"
        dlg.btnUnbindTempSensor.visibility = if (currentDevice != null) View.VISIBLE else View.GONE
        dlg.btnUnbindTempSensor.setOnClickListener {
            val updated = prefs.getMonitorQuickDevices().toMutableList()
            if (slotIndex in updated.indices) {
                updated.removeAt(slotIndex)
                prefs.setMonitorQuickDevices(updated)
            }
            onUpdated()
            dialog.dismiss()
        }

        dlg.btnCloseTempPicker.setOnClickListener { dialog.dismiss() }
        dialog.show()

        val savedRoutines = prefs.getRoutines().filter { it.manual }
        val token = prefs.getSmartThingsToken()
        val isDemo = prefs.isDemoMode()

        fun bindSlot(item: BoundTempSensor, initialOn: Boolean? = null) {
            val updated = prefs.getMonitorQuickDevices().toMutableList()
            if (slotIndex in updated.indices) {
                updated[slotIndex] = item
            } else {
                updated.add(item)
            }
            if (initialOn != null) {
                quickDeviceIsOn[item.deviceId] = initialOn
            }
            prefs.setMonitorQuickDevices(updated)
            onUpdated()
            dialog.dismiss()
        }

        fun renderPickerSections(devices: List<SmartHomeDevice>) {
            dlg.layoutTempDeviceList.removeAllViews()
            if (savedRoutines.isNotEmpty()) {
                val secHeader = TextView(this).apply {
                    text = "복합 루틴 (터치 시 바로 실행)"
                    textSize = 12f
                    setTypeface(typeface, Typeface.BOLD)
                    setTextColor(p.assistantAccent)
                    setPadding(dp(4f), dp(2f), dp(4f), dp(8f))
                }
                dlg.layoutTempDeviceList.addView(secHeader)

                savedRoutines.forEachIndexed { idx, routine ->
                    val slotId = "$ROUTINE_SLOT_PREFIX${routine.id}"
                    val isCurrent = currentDevice?.deviceId == slotId
                    val row = LinearLayout(this).apply {
                        orientation = LinearLayout.VERTICAL
                        setPadding(dp(14f), dp(12f), dp(14f), dp(12f))
                        background = roundedBox(
                            fillColor = if (isCurrent) p.assistantAccentSoft else p.surface,
                            strokeColor = if (isCurrent) p.assistantAccent else p.border,
                            strokeWidthDp = if (isCurrent) 1.6f else 1f,
                            radiusDp = 14f
                        )
                        layoutParams = LinearLayout.LayoutParams(
                            LinearLayout.LayoutParams.MATCH_PARENT,
                            LinearLayout.LayoutParams.WRAP_CONTENT
                        ).apply {
                            if (idx > 0) topMargin = dp(8f)
                        }
                        setOnClickListener {
                            bindSlot(BoundTempSensor(slotId, ROUTINE_SLOT_COMPONENT, routine.name))
                        }
                    }
                    row.addView(TextView(this).apply {
                        text = "⚡ ${routine.name}"
                        textSize = 15f
                        setTypeface(typeface, Typeface.BOLD)
                        setTextColor(if (isCurrent) p.assistantAccent else p.textPrimary)
                    })
                    row.addView(TextView(this).apply {
                        text = routine.summaryKorean()
                        textSize = 12f
                        setTextColor(p.textSecondary)
                        layoutParams = LinearLayout.LayoutParams(
                            LinearLayout.LayoutParams.MATCH_PARENT,
                            LinearLayout.LayoutParams.WRAP_CONTENT
                        ).apply { topMargin = dp(2f) }
                    })
                    dlg.layoutTempDeviceList.addView(row)
                }
            }

            if (devices.isNotEmpty()) {
                val devHeader = TextView(this).apply {
                    text = "스마트홈 기기 (전원 On/Off)"
                    textSize = 12f
                    setTypeface(typeface, Typeface.BOLD)
                    setTextColor(p.textSecondary)
                    setPadding(dp(4f), if (savedRoutines.isNotEmpty()) dp(16f) else dp(2f), dp(4f), dp(8f))
                }
                dlg.layoutTempDeviceList.addView(devHeader)

                val devContainer = LinearLayout(this).apply {
                    orientation = LinearLayout.VERTICAL
                    layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.MATCH_PARENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT
                    )
                }
                populateControlDeviceList(
                    container = devContainer,
                    devices = devices,
                    currentBound = currentDevice,
                    palette = p,
                    onSelected = { chosen ->
                        bindSlot(
                            BoundTempSensor(chosen.id, chosen.componentId, chosen.name),
                            initialOn = chosen.isOn
                        )
                    }
                )
                dlg.layoutTempDeviceList.addView(devContainer)
            }
        }

        if (token.isNullOrBlank() && !isDemo) {
            if (savedRoutines.isNotEmpty()) {
                dlg.layoutTempLoading.visibility = View.GONE
                dlg.scrollTempDevices.visibility = View.VISIBLE
                renderPickerSections(emptyList())
            } else {
                dlg.pbTempLoading.visibility = View.GONE
                dlg.tvTempLoadingMsg.text =
                    "SmartThings 토큰이 설정되지 않았습니다.\n스마트홈 설정(⚙️)에서 토큰을 입력하거나 데모 모드를 켜주세요."
            }
            return
        }

        lifecycleScope.launch {
            val result = runCatching {
                if (isDemo && token.isNullOrBlank()) {
                    SmartThingsProvider.demoDevices().filter { it.supportsSwitch }
                } else {
                    smartThingsProvider.fetchControllableDevices(token!!)
                }
            }
            result.onSuccess { devices ->
                if (devices.isEmpty() && savedRoutines.isEmpty()) {
                    dlg.pbTempLoading.visibility = View.GONE
                    dlg.tvTempLoadingMsg.text = "선택할 수 있는 루틴이나 기기가 없습니다."
                } else {
                    dlg.layoutTempLoading.visibility = View.GONE
                    dlg.scrollTempDevices.visibility = View.VISIBLE
                    renderPickerSections(devices)
                }
            }.onFailure { err ->
                if (savedRoutines.isNotEmpty()) {
                    dlg.layoutTempLoading.visibility = View.GONE
                    dlg.scrollTempDevices.visibility = View.VISIBLE
                    renderPickerSections(emptyList())
                } else {
                    dlg.pbTempLoading.visibility = View.GONE
                    dlg.tvTempLoadingMsg.text = err.message ?: "기기 목록을 불러오지 못했습니다."
                }
            }
        }
    }

    private fun showWeatherLocationDialog() {
        val dialog = Dialog(this)
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE)
        val dlg = DialogWeatherLocationBinding.inflate(layoutInflater)
        dialog.setContentView(dlg.root)
        dialog.window?.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        dialog.window?.setLayout(
            (resources.displayMetrics.widthPixels * 0.92f).toInt(),
            ViewGroup.LayoutParams.WRAP_CONTENT
        )

        val p = paletteFor(prefs.getThemeId())
        val currentLoc = prefs.getCustomWeatherLocation()

        dlg.dialogRoot.background = roundedBox(p.background, p.border, 1f, 26f)
        dlg.tvWeatherLocTitle.setTextColor(p.textPrimary)
        dlg.tvWeatherLocSub.setTextColor(p.textSecondary)
        dlg.btnCloseWeatherLoc.background = circleBox(p.surface, p.border, 1f)
        dlg.ivCloseWeatherLoc.setColorFilter(p.textPrimary)

        dlg.etLocationQuery.background = roundedBox(p.surfaceVariant, p.border, 1f, 12f)
        dlg.etLocationQuery.setTextColor(p.textPrimary)
        dlg.etLocationQuery.setHintTextColor(p.textMuted)
        dlg.btnSearchLocation.background = roundedBox(p.monitorAccent, radiusDp = 12f)
        dlg.btnSearchLocation.setTextColor(p.chipSelectedText)

        dlg.tvLocationStatus.setTextColor(p.textSecondary)
        dlg.tvLocationStatus.text = if (currentLoc != null) {
            "현재 설정된 지역: ${currentLoc.name}"
        } else {
            "현재 설정: 자동 위치 감지"
        }

        dlg.btnResetAutoLocation.background = roundedBox(p.surfaceVariant, p.border, 1f, 12f)
        dlg.btnResetAutoLocation.setTextColor(p.textPrimary)
        dlg.btnResetAutoLocation.visibility = if (currentLoc != null) View.VISIBLE else View.GONE

        fun performSearch() {
            val query = dlg.etLocationQuery.text.toString().trim()
            if (query.isBlank()) return
            dlg.tvLocationStatus.text = "'$query' 검색 중..."
            dlg.layoutLocationResults.removeAllViews()

            lifecycleScope.launch {
                val result = runCatching { WeatherRepository.searchLocations(query) }
                result.onSuccess { list ->
                    if (list.isEmpty()) {
                        dlg.tvLocationStatus.text = "'$query'에 대한 검색 결과가 없습니다. (예: 수원, 용인, 성남)"
                        return@onSuccess
                    }
                    dlg.tvLocationStatus.text = "검색 결과 ${list.size}건 · 원하는 지역을 선택하세요"
                    dlg.layoutLocationResults.removeAllViews()
                    list.forEachIndexed { idx, loc ->
                        val row = TextView(this@MonitorActivity).apply {
                            text = loc.name
                            textSize = 15f
                            setTextColor(p.textPrimary)
                            setPadding(dp(14f), dp(12f), dp(14f), dp(12f))
                            background = roundedBox(p.surface, p.border, 1f, 14f)
                            layoutParams = LinearLayout.LayoutParams(
                                LinearLayout.LayoutParams.MATCH_PARENT,
                                LinearLayout.LayoutParams.WRAP_CONTENT
                            ).apply {
                                if (idx > 0) topMargin = dp(8f)
                            }
                            setOnClickListener {
                                prefs.setCustomWeatherLocation(loc)
                                WeatherRepository.invalidateCache()
                                loadWeather(forceRefresh = true)
                                Toast.makeText(
                                    this@MonitorActivity,
                                    "날씨 지역이 '${loc.name}'(으)로 설정되었습니다.",
                                    Toast.LENGTH_SHORT
                                ).show()
                                dialog.dismiss()
                            }
                        }
                        dlg.layoutLocationResults.addView(row)
                    }
                }.onFailure { err ->
                    dlg.tvLocationStatus.text = err.message ?: "지역 검색에 실패했습니다."
                }
            }
        }

        dlg.btnSearchLocation.setOnClickListener { performSearch() }
        dlg.etLocationQuery.setOnEditorActionListener { _, actionId, _ ->
            if (actionId == android.view.inputmethod.EditorInfo.IME_ACTION_SEARCH) {
                performSearch()
                true
            } else {
                false
            }
        }

        dlg.btnResetAutoLocation.setOnClickListener {
            prefs.setCustomWeatherLocation(null)
            WeatherRepository.invalidateCache()
            loadWeather(forceRefresh = true)
            Toast.makeText(this, "자동 위치 감지로 되돌렸습니다.", Toast.LENGTH_SHORT).show()
            dialog.dismiss()
        }

        dlg.btnCloseWeatherLoc.setOnClickListener { dialog.dismiss() }
        dialog.show()
    }

    companion object {
        private const val ROOM_LIVING = "living_room"
        private const val ROOM_BEDROOM = "bedroom"
        private const val ROOM_COMPUTER = "computer_room"
        private const val ROOM_GUEST = "guest_room"
        private const val WIDGET_HUMIDITY = "humidity"
        private const val WIDGET_DUST = "dust"
        private const val ROUTINE_SLOT_PREFIX = "routine:"
        private const val ROUTINE_SLOT_COMPONENT = "__routine__"
    }
}
