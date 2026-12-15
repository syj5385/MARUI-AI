package com.home.edjooyyjunmarui.smarthome.ui

import android.app.Dialog
import android.content.Context
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.GradientDrawable
import android.text.TextUtils
import android.view.Gravity
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.view.Window
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import com.home.edjooyyjunmarui.data.AppPreferences
import com.home.edjooyyjunmarui.databinding.DialogDeviceControllerBinding
import com.home.edjooyyjunmarui.smarthome.data.DeviceControlState
import com.home.edjooyyjunmarui.smarthome.data.LgThinQProvider
import com.home.edjooyyjunmarui.smarthome.data.ProviderType
import com.home.edjooyyjunmarui.smarthome.data.SmartHomeDevice
import com.home.edjooyyjunmarui.smarthome.data.SmartThingsProvider
import com.home.edjooyyjunmarui.ui.theme.MaruiPalette
import com.home.edjooyyjunmarui.ui.theme.circleBox
import com.home.edjooyyjunmarui.ui.theme.dp
import com.home.edjooyyjunmarui.ui.theme.paletteFor
import com.home.edjooyyjunmarui.ui.theme.roundedBox
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch
import java.util.Locale

object DeviceControllerDialog {

    fun show(
        context: Context,
        layoutInflater: LayoutInflater,
        scope: CoroutineScope,
        prefs: AppPreferences,
        device: SmartHomeDevice,
        smartThingsProvider: SmartThingsProvider = SmartThingsProvider(),
        lgThinQProvider: LgThinQProvider = LgThinQProvider(),
        isHidden: Boolean = false,
        onToggleHidden: (() -> Unit)? = null,
        onPowerChanged: (deviceId: String, isOn: Boolean) -> Unit = { _, _ -> }
    ) {
        val dialog = Dialog(context)
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE)
        val dlg = DialogDeviceControllerBinding.inflate(layoutInflater)
        dialog.setContentView(dlg.root)
        dialog.window?.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        dialog.window?.setLayout(
            (context.resources.displayMetrics.widthPixels * 0.92f).toInt(),
            ViewGroup.LayoutParams.WRAP_CONTENT
        )

        val p = paletteFor(prefs.getThemeId())
        dlg.dialogRoot.background = context.roundedBox(p.background, p.border, 1f, 26f)
        dlg.tvControlTitle.text = device.name
        dlg.tvControlTitle.setTextColor(p.textPrimary)
        dlg.tvControlSubtitle.setTextColor(p.textSecondary)
        dlg.btnCloseControl.background = context.circleBox(p.surface, p.border, 1f)
        dlg.ivCloseControl.setColorFilter(p.textPrimary)
        dlg.tvControlLoadingMsg.setTextColor(p.textSecondary)

        dlg.layoutSetpointSection.background = context.roundedBox(p.surface, p.border, 1f, 18f)
        dlg.tvSetpointLabel.setTextColor(p.textSecondary)
        dlg.tvSetpointValue.setTextColor(p.textPrimary)
        dlg.btnTempMinus.background = context.roundedBox(p.surfaceVariant, p.border, 1f, 14f)
        dlg.btnTempMinus.setTextColor(p.textPrimary)
        dlg.btnTempPlus.background = context.roundedBox(p.surfaceVariant, p.border, 1f, 14f)
        dlg.btnTempPlus.setTextColor(p.textPrimary)

        dlg.layoutModeSection.background = context.roundedBox(p.surface, p.border, 1f, 18f)
        dlg.tvModeLabel.setTextColor(p.textSecondary)

        dlg.layoutFanSection.background = context.roundedBox(p.surface, p.border, 1f, 18f)
        dlg.tvFanLabel.setTextColor(p.textSecondary)

        dlg.layoutSensorOnlyInfo.background = context.roundedBox(p.surface, p.border, 1f, 18f)
        dlg.tvSensorOnlyNotice.setTextColor(p.textSecondary)
        dlg.tvSensorOnlyReadings.setTextColor(p.textPrimary)

        if (onToggleHidden != null) {
            dlg.btnControlHideDevice.visibility = View.VISIBLE
            dlg.btnControlHideDevice.background = context.roundedBox(p.surfaceVariant, p.border, 1f, 14f)
            dlg.btnControlHideDevice.text = if (isHidden) "숨김 해제 (목록으로 복원)" else "이 기기 숨기기"
            dlg.btnControlHideDevice.setTextColor(if (isHidden) p.smartHomeAccent else p.danger)
            dlg.btnControlHideDevice.setOnClickListener {
                onToggleHidden()
                dialog.dismiss()
            }
        } else {
            dlg.btnControlHideDevice.visibility = View.GONE
        }

        dlg.btnCloseControl.setOnClickListener { dialog.dismiss() }
        dialog.show()

        val isDemo = prefs.isDemoMode() || device.id.startsWith("demo-")
        val stToken = prefs.getSmartThingsToken()
        val lgToken = prefs.getLgThinQToken()

        if (!isDemo) {
            if (device.provider == ProviderType.SMARTTHINGS && stToken.isNullOrBlank()) {
                dlg.pbControlLoading.visibility = View.GONE
                dlg.tvControlLoadingMsg.text = "SmartThings 토큰이 설정되지 않았습니다."
                return
            }
            if (device.provider == ProviderType.LG_THINQ && lgToken.isNullOrBlank()) {
                dlg.pbControlLoading.visibility = View.GONE
                dlg.tvControlLoadingMsg.text = "LG ThinQ 토큰이 설정되지 않았습니다."
                return
            }
        }

        var currentState: DeviceControlState? = null
        var isSending = false

        fun renderControlState(st: DeviceControlState) {
            currentState = st
            dlg.tvControlTitle.text = st.deviceName

            val summaryParts = mutableListOf<String>()
            if (device.roomName.isNotBlank()) summaryParts.add(device.roomName)
            st.temperatureC?.let { summaryParts.add(String.format(Locale.US, "%.1f°C", it)) }
            st.humidityPercent?.let { summaryParts.add("$it%") }
            st.dustText?.let { summaryParts.add(it) }
            if (st.supportsSwitch) {
                summaryParts.add(if (st.isOn) "켜짐" else "꺼짐")
            } else {
                st.currentMode?.let { summaryParts.add(localizeModeLabel(it)) }
            }
            st.fanMode?.takeIf { it.isNotBlank() && it != "0" }?.let {
                summaryParts.add("바람 ${localizeFanLabel(it)}")
            }
            dlg.tvControlSubtitle.text = summaryParts.joinToString(" · ").ifBlank { "연결됨" }

            // 1. Power toggle
            if (st.supportsSwitch) {
                dlg.btnControlPower.visibility = View.VISIBLE
                val bg = if (st.isOn) p.smartHomeAccent else p.surface
                val fg = if (st.isOn) p.chipSelectedText else p.textPrimary
                dlg.btnControlPower.background = context.roundedBox(bg, if (st.isOn) p.smartHomeAccent else p.border, 1.2f, 18f)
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

            // 3. Operating mode table
            if (st.supportedModes.isNotEmpty() && st.modeCapabilityId != null && st.modeCommandName != null) {
                dlg.layoutModeSection.visibility = View.VISIBLE
                dlg.tvModeLabel.text = when (st.modeCapabilityId) {
                    "robotCleanerMovement", "robotCleanerCleaningMode" -> "청소 제어"
                    else -> "운전 모드"
                }
                populateOptionTable(
                    context = context,
                    container = dlg.layoutModeChips,
                    options = st.supportedModes,
                    selectedOption = st.currentMode,
                    labelMapper = ::localizeModeLabel,
                    palette = p
                ) { mode ->
                    if (isSending) return@populateOptionTable
                    isSending = true
                    scope.launch {
                        val res = runCatching {
                            if (!isDemo && device.provider == ProviderType.SMARTTHINGS) {
                                smartThingsProvider.sendDeviceCommand(
                                    token = stToken!!,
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
                            Toast.makeText(context, err.message ?: "모드 변경 실패", Toast.LENGTH_SHORT).show()
                        }
                    }
                }
            } else {
                dlg.layoutModeSection.visibility = View.GONE
            }

            // 4. Fan speed / Suction table
            if (st.supportedFanModes.isNotEmpty() && st.fanCapabilityId != null && st.fanCommandName != null) {
                dlg.layoutFanSection.visibility = View.VISIBLE
                val isRobotTurbo = st.fanCapabilityId == "robotCleanerTurboMode"
                dlg.tvFanLabel.text = if (isRobotTurbo) "흡입력" else "바람 세기"
                populateOptionTable(
                    context = context,
                    container = dlg.layoutFanChips,
                    options = st.supportedFanModes,
                    selectedOption = st.fanMode,
                    labelMapper = { opt ->
                        if (isRobotTurbo) localizeRobotTurboLabel(opt) else localizeFanLabel(opt)
                    },
                    palette = p
                ) { fan ->
                    if (isSending) return@populateOptionTable
                    isSending = true
                    scope.launch {
                        val res = runCatching {
                            if (!isDemo && device.provider == ProviderType.SMARTTHINGS) {
                                val argValue: Any = if (st.fanArgIsInt) (fan.toIntOrNull() ?: fan) else fan
                                smartThingsProvider.sendDeviceCommand(
                                    token = stToken!!,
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
                            Toast.makeText(context, err.message ?: "풍량 변경 실패", Toast.LENGTH_SHORT).show()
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
                st.temperatureC?.let { lines.add("온도: ${String.format(Locale.US, "%.1f°C", it)}") }
                st.humidityPercent?.let { lines.add("습도: $it%") }
                st.dustText?.let { lines.add("미세먼지: $it") }
                st.batteryPercent?.let { lines.add("배터리: $it%") }
                dlg.tvSensorOnlyReadings.text = lines.joinToString("\n").ifBlank { "측정값 없음" }
            } else {
                dlg.layoutSensorOnlyInfo.visibility = View.GONE
            }
        }

        // Power toggle click
        dlg.btnControlPower.setOnClickListener {
            val st = currentState ?: return@setOnClickListener
            if (isSending) return@setOnClickListener
            isSending = true
            val nextOn = !st.isOn
            if (!nextOn) {
                prefs.saveLastDeviceOnState(st.deviceId, st.toSavedOnState())
            }
            scope.launch {
                val res = runCatching {
                    if (!isDemo) {
                        when (device.provider) {
                            ProviderType.SMARTTHINGS -> smartThingsProvider.sendDeviceCommand(
                                token = stToken!!,
                                deviceId = st.deviceId,
                                componentId = st.componentId,
                                capability = "switch",
                                command = if (nextOn) "on" else "off"
                            )
                            ProviderType.LG_THINQ -> lgThinQProvider.setPower(
                                token = lgToken!!,
                                device = device,
                                turnOn = nextOn
                            )
                        }
                    }
                }
                isSending = false
                res.onSuccess {
                    renderControlState(st.copy(isOn = nextOn))
                    onPowerChanged(device.id, nextOn)
                }.onFailure { err ->
                    Toast.makeText(context, err.message ?: "전원 제어 실패", Toast.LENGTH_SHORT).show()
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
            scope.launch {
                val res = runCatching {
                    if (!isDemo && device.provider == ProviderType.SMARTTHINGS) {
                        smartThingsProvider.sendDeviceCommand(
                            token = stToken!!,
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
                    Toast.makeText(context, err.message ?: "희망 온도 변경 실패", Toast.LENGTH_SHORT).show()
                }
            }
        }

        dlg.btnTempMinus.setOnClickListener { stepSetpoint(-1) }
        dlg.btnTempPlus.setOnClickListener { stepSetpoint(+1) }

        // Fetch initial control state
        scope.launch {
            val result = runCatching {
                when {
                    isDemo -> SmartThingsProvider.demoControlState(device.id, device.name)
                        .copy(isOn = device.isOn, supportsSwitch = device.supportsSwitch)
                    device.provider == ProviderType.SMARTTHINGS -> smartThingsProvider.fetchDeviceControlState(
                        token = stToken!!,
                        deviceId = device.id,
                        componentId = device.componentId,
                        fallbackName = device.name
                    )
                    device.provider == ProviderType.LG_THINQ -> {
                        val snap = lgThinQProvider.fetchDeviceStatus(lgToken!!, device)
                        DeviceControlState(
                            deviceId = device.id,
                            componentId = device.componentId,
                            deviceName = device.name,
                            supportsSwitch = device.supportsSwitch,
                            isOn = snap.isOn
                        )
                    }
                    else -> DeviceControlState(device.id, device.componentId, device.name)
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

    private fun populateOptionTable(
        context: Context,
        container: LinearLayout,
        options: List<String>,
        selectedOption: String?,
        labelMapper: (String) -> String,
        palette: MaruiPalette,
        onOptionClick: (String) -> Unit
    ) {
        container.removeAllViews()
        if (options.isEmpty()) return

        val outerRadiusPx = context.dp(12f).toFloat()
        val strokePx = context.dp(1f).coerceAtLeast(1)

        container.background = context.roundedBox(palette.border, palette.border, 1f, 12f)
        container.setPadding(strokePx, strokePx, strokePx, strokePx)

        val rows = if (options.size <= 4) listOf(options) else options.chunked(3)
        val lastRowIndex = rows.lastIndex

        rows.forEachIndexed { rowIndex, rowItems ->
            if (rowIndex > 0) {
                container.addView(View(context).apply {
                    layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, strokePx)
                    setBackgroundColor(palette.border)
                })
            }
            val rowLayout = LinearLayout(context).apply {
                orientation = LinearLayout.HORIZONTAL
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                )
            }
            val lastColIndex = rowItems.lastIndex
            rowItems.forEachIndexed { colIndex, option ->
                if (colIndex > 0) {
                    rowLayout.addView(View(context).apply {
                        layoutParams = LinearLayout.LayoutParams(strokePx, LinearLayout.LayoutParams.MATCH_PARENT)
                        setBackgroundColor(palette.border)
                    })
                }
                val selected = option.equals(selectedOption, ignoreCase = true)
                val tl = if (rowIndex == 0 && colIndex == 0) outerRadiusPx else 0f
                val tr = if (rowIndex == 0 && colIndex == lastColIndex) outerRadiusPx else 0f
                val br = if (rowIndex == lastRowIndex && colIndex == lastColIndex) outerRadiusPx else 0f
                val bl = if (rowIndex == lastRowIndex && colIndex == 0) outerRadiusPx else 0f

                val cellBg = GradientDrawable().apply {
                    shape = GradientDrawable.RECTANGLE
                    cornerRadii = floatArrayOf(tl, tl, tr, tr, br, br, bl, bl)
                    setColor(if (selected) palette.chipSelectedBg else palette.surfaceVariant)
                }

                val cell = TextView(context).apply {
                    text = labelMapper(option)
                    textSize = 14f
                    gravity = Gravity.CENTER
                    maxLines = 1
                    ellipsize = TextUtils.TruncateAt.END
                    setTypeface(typeface, if (selected) Typeface.BOLD else Typeface.NORMAL)
                    setTextColor(if (selected) palette.chipSelectedText else palette.textPrimary)
                    background = cellBg
                    layoutParams = LinearLayout.LayoutParams(0, context.dp(46f), 1f)
                    setPadding(context.dp(6f), 0, context.dp(6f), 0)
                    setOnClickListener { onOptionClick(option) }
                }
                rowLayout.addView(cell)
            }
            container.addView(rowLayout)
        }
    }

    private fun localizeModeLabel(raw: String): String = when (raw.lowercase().trim()) {
        "cleaning" -> "청소 시작"
        "homing" -> "충전 복귀"
        "idle", "pause" -> "일시정지"
        "charging" -> "충전 중"
        "part" -> "부분 청소"
        "repeat" -> "반복 청소"
        "stop" -> "정지"
        "auto" -> "자동"
        "cool" -> "냉방"
        "dry" -> "제습"
        "wind", "fanonly" -> "송풍"
        "heat" -> "난방"
        "off" -> "꺼짐"
        "normal", "general" -> "일반"
        "ventilation", "vent" -> "환기"
        "bypass" -> "바이패스"
        "airclean", "purify" -> "공기청정"
        "sleep" -> "취침"
        "turbo", "power" -> "터보"
        "away", "eco", "energysaveheat", "energy save heat", "asleep" -> "외출"
        "rush hour", "emergency heat" -> "급속 난방"
        "aicomfort" -> "AI 쾌적"
        else -> raw
    }

    private fun localizeRobotTurboLabel(raw: String): String = when (raw.lowercase().trim()) {
        "silence", "extrasilence" -> "조용히"
        "off" -> "일반"
        "on" -> "터보"
        else -> raw
    }

    private fun localizeFanLabel(raw: String): String = when (raw.lowercase().trim()) {
        "0", "off" -> "꺼짐"
        "1", "33", "low", "weak" -> "약"
        "2", "66", "medium", "med", "mid", "normal" -> "중"
        "3", "100", "high", "strong" -> "강"
        "4" -> "최강"
        "auto" -> "자동"
        "on" -> "켜짐"
        "circulate" -> "순환"
        "followschedule" -> "예약"
        "turbo", "max", "power" -> "터보"
        "sleep" -> "취침"
        "quiet", "windfree", "silent" -> "무풍/저소음"
        "smart" -> "스마트"
        else -> raw
    }
}
