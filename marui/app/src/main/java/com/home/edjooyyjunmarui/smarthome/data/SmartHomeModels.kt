package com.home.edjooyyjunmarui.smarthome.data

enum class ProviderType(val displayName: String) {
    SMARTTHINGS("SmartThings"),
    LG_THINQ("LG ThinQ")
}

enum class DeviceCategory {
    LIGHT,
    SWITCH,
    AIR_CONDITIONER,
    AIR_PURIFIER,
    VENTILATION,
    DEHUMIDIFIER,
    ROBOT_VACUUM,
    PLUG,
    TV,
    SENSOR,
    OTHER
}

const val ROOM_OTHERS = "기타"

data class SmartHomeDevice(
    val id: String,
    val provider: ProviderType,
    val name: String,
    val originalRoomId: String?,
    val originalRoomName: String?,
    val roomName: String,
    val category: DeviceCategory,
    val supportsSwitch: Boolean,
    val isOn: Boolean,
    val statusDetail: String? = null,
    val componentId: String = "main"
)

data class DeviceStatusSnapshot(
    val isOn: Boolean,
    val statusDetail: String? = null,
    // Display defaults and fallback components are not evidence of a completed command.
    val reportedPower: Boolean? = null
)

data class TemperatureDeviceInfo(
    val deviceId: String,
    val componentId: String,
    val name: String,
    val roomName: String,
    val currentTemperatureC: Double?
)

data class HumidityDeviceInfo(
    val deviceId: String,
    val componentId: String,
    val name: String,
    val roomName: String,
    val currentHumidityPercent: Int?
)

data class DustDeviceInfo(
    val deviceId: String,
    val componentId: String,
    val name: String,
    val roomName: String,
    val currentDustText: String?
)

data class DeviceControlState(
    val deviceId: String,
    val componentId: String,
    val deviceName: String,
    val supportsSwitch: Boolean = false,
    val isOn: Boolean = false,
    val supportsCoolingSetpoint: Boolean = false,
    val coolingSetpoint: Int? = null,
    val coolingMin: Int = 16,
    val coolingMax: Int = 30,
    val supportsHeatingSetpoint: Boolean = false,
    val heatingSetpoint: Int? = null,
    val heatingMin: Int = 5,
    val heatingMax: Int = 40,
    val modeCapabilityId: String? = null,
    val modeCommandName: String? = null,
    val currentMode: String? = null,
    val supportedModes: List<String> = emptyList(),
    val fanCapabilityId: String? = null,
    val fanCommandName: String? = null,
    val fanMode: String? = null,
    val supportedFanModes: List<String> = emptyList(),
    val fanArgIsInt: Boolean = false,
    val levelPercent: Int? = null,
    val temperatureC: Double? = null,
    val humidityPercent: Int? = null,
    val dustText: String? = null,
    val batteryPercent: Int? = null
) {
    val hasAnyControl: Boolean
        get() = supportsSwitch || supportsCoolingSetpoint || supportsHeatingSetpoint ||
            supportedModes.isNotEmpty() || supportedFanModes.isNotEmpty()

    fun toSavedOnState(): SavedDeviceOnState = SavedDeviceOnState(
        coolingSetpoint = if (supportsCoolingSetpoint) coolingSetpoint else null,
        heatingSetpoint = if (supportsHeatingSetpoint) heatingSetpoint else null,
        modeCapabilityId = modeCapabilityId,
        modeCommandName = modeCommandName,
        currentMode = currentMode?.takeIf { it.isNotBlank() && !it.equals("off", ignoreCase = true) },
        fanCapabilityId = fanCapabilityId,
        fanCommandName = fanCommandName,
        fanMode = fanMode?.takeIf { it.isNotBlank() && it != "0" && !it.equals("off", ignoreCase = true) },
        fanArgIsInt = fanArgIsInt,
        levelPercent = levelPercent?.takeIf { it in 1..100 }
    )
}

data class SavedDeviceOnState(
    val coolingSetpoint: Int? = null,
    val heatingSetpoint: Int? = null,
    val modeCapabilityId: String? = null,
    val modeCommandName: String? = null,
    val currentMode: String? = null,
    val fanCapabilityId: String? = null,
    val fanCommandName: String? = null,
    val fanMode: String? = null,
    val fanArgIsInt: Boolean = false,
    val levelPercent: Int? = null
) {
    val hasRestorableState: Boolean
        get() = coolingSetpoint != null ||
            heatingSetpoint != null ||
            (!modeCapabilityId.isNullOrBlank() && !modeCommandName.isNullOrBlank() && !currentMode.isNullOrBlank()) ||
            (!fanCapabilityId.isNullOrBlank() && !fanCommandName.isNullOrBlank() && !fanMode.isNullOrBlank()) ||
            (levelPercent != null && levelPercent in 1..100)
}

class SmartHomeApiException(
    val provider: ProviderType,
    val statusCode: Int,
    override val message: String
) : Exception(message)
