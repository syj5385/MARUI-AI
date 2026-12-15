package com.home.edjooyyjunmarui.ui.common

import android.app.Activity
import android.os.Build
import androidx.annotation.DrawableRes
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import com.home.edjooyyjunmarui.R
import com.home.edjooyyjunmarui.data.WeatherConditionType
import com.home.edjooyyjunmarui.smarthome.data.DeviceCategory

fun Activity.enableImmersiveFullscreen() {
    WindowCompat.setDecorFitsSystemWindows(window, false)
    val controller = WindowCompat.getInsetsController(window, window.decorView)
    controller.systemBarsBehavior =
        WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
    controller.hide(WindowInsetsCompat.Type.systemBars())
}

@Suppress("DEPRECATION")
fun Activity.applyFadeTransition(isClosing: Boolean = false) {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
        val type = if (isClosing) Activity.OVERRIDE_TRANSITION_CLOSE else Activity.OVERRIDE_TRANSITION_OPEN
        overrideActivityTransition(type, R.anim.marui_fade_in, R.anim.marui_fade_out)
    } else {
        overridePendingTransition(R.anim.marui_fade_in, R.anim.marui_fade_out)
    }
}

@DrawableRes
fun weatherIconRes(type: WeatherConditionType): Int = when (type) {
    WeatherConditionType.CLEAR -> R.drawable.ic_sun
    WeatherConditionType.PARTLY_CLOUDY,
    WeatherConditionType.CLOUDY,
    WeatherConditionType.FOG -> R.drawable.ic_cloud
    WeatherConditionType.RAIN,
    WeatherConditionType.THUNDERSTORM -> R.drawable.ic_rain
    WeatherConditionType.SNOW -> R.drawable.ic_snow
}

@DrawableRes
fun deviceIconRes(category: DeviceCategory): Int = when (category) {
    DeviceCategory.LIGHT -> R.drawable.ic_lightbulb
    DeviceCategory.SWITCH -> R.drawable.ic_power
    DeviceCategory.AIR_CONDITIONER,
    DeviceCategory.AIR_PURIFIER -> R.drawable.ic_wind
    DeviceCategory.VENTILATION -> R.drawable.ic_ventilation
    DeviceCategory.DEHUMIDIFIER -> R.drawable.ic_drop
    DeviceCategory.ROBOT_VACUUM -> R.drawable.ic_robot_vacuum
    DeviceCategory.PLUG -> R.drawable.ic_plug
    DeviceCategory.TV -> R.drawable.ic_tv
    DeviceCategory.SENSOR -> R.drawable.ic_sensor
    DeviceCategory.OTHER -> R.drawable.ic_power
}

@DrawableRes
fun routineIconRes(routineName: String): Int {
    val lower = routineName.lowercase()
    return when {
        listOf("외출", "나감", "나갈", "출근", "away", "leave").any { lower.contains(it) } ->
            R.drawable.ic_routine_away
        listOf("도착", "귀가", "집에", "들어", "퇴근", "arrive", "home").any { lower.contains(it) } ->
            R.drawable.ic_routine_arrive
        listOf("환기", "공기").any { lower.contains(it) } ->
            R.drawable.ic_ventilation
        listOf("조명", "불").any { lower.contains(it) } ->
            R.drawable.ic_light_on
        else -> R.drawable.ic_play_scene
    }
}
