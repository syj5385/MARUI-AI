package com.home.edjooyyjunmarui.smarthome.data

import com.home.edjooyyjunmarui.data.AppPreferences
import kotlinx.coroutines.delay

class SmartHomeRepository(
    private val prefs: AppPreferences,
    private val smartThingsProvider: SmartThingsProvider = SmartThingsProvider(),
    private val lgThinQProvider: LgThinQProvider = LgThinQProvider()
) {
    private val providers: Map<ProviderType, SmartHomeProvider> = mapOf(
        ProviderType.SMARTTHINGS to smartThingsProvider,
        ProviderType.LG_THINQ to lgThinQProvider
    )

    suspend fun fetchAllDevices(): List<SmartHomeDevice> {
        val overrides = prefs.getCustomRoomOverrides()
        val combined = mutableListOf<SmartHomeDevice>()

        val stToken = prefs.getSmartThingsToken()
        if (stToken != null) {
            combined += smartThingsProvider.fetchDevices(stToken)
        }

        val lgToken = prefs.getLgThinQToken()
        if (lgToken != null) {
            combined += lgThinQProvider.fetchDevices(lgToken)
        }

        return applyRoomOverrides(combined, overrides)
    }

    suspend fun testSmartThingsToken(token: String): List<SmartHomeDevice> {
        val overrides = prefs.getCustomRoomOverrides()
        val devices = smartThingsProvider.fetchDevices(token.trim())
        return applyRoomOverrides(devices, overrides)
    }

    suspend fun testLgThinQToken(token: String): List<SmartHomeDevice> {
        val overrides = prefs.getCustomRoomOverrides()
        val devices = lgThinQProvider.fetchDevices(token.trim())
        return applyRoomOverrides(devices, overrides)
    }

    fun demoDevices(): List<SmartHomeDevice> {
        val overrides = prefs.getCustomRoomOverrides()
        return applyRoomOverrides(SmartThingsProvider.demoDevices(), overrides)
    }

    fun applyRoomOverrides(
        devices: List<SmartHomeDevice>,
        overrides: Map<String, String>
    ): List<SmartHomeDevice> {
        return devices.map { device ->
            val customRoom = overrides[device.id]?.takeIf { it.isNotBlank() }
            val effectiveRoom = customRoom ?: device.originalRoomName ?: ROOM_OTHERS
            device.copy(roomName = effectiveRoom)
        }.sortedWith(
            compareBy<SmartHomeDevice> { it.roomName == ROOM_OTHERS }
                .thenBy { it.roomName }
                .thenBy { it.name }
        )
    }

    /**
     * 2-step safe toggle:
     * 1) Fetch actual device status from server and notify UI via [onStatusSynced]
     * 2) Wait [intervalMs] (default 1000ms, configurable 500ms..3000ms)
     * 3) Send toggle command (!actualIsOn) to server and return the new target state
     */
    suspend fun syncThenToggle(
        device: SmartHomeDevice,
        isDemoMode: Boolean,
        intervalMs: Long,
        onStatusSynced: (DeviceStatusSnapshot) -> Unit
    ): DeviceStatusSnapshot {
        if (isDemoMode) {
            val synced = DeviceStatusSnapshot(
                isOn = device.isOn,
                statusDetail = if (device.isOn) "켜짐" else "꺼짐"
            )
            onStatusSynced(synced)
            delay(intervalMs)
            val nextOn = !synced.isOn
            return DeviceStatusSnapshot(
                isOn = nextOn,
                statusDetail = if (nextOn) "켜짐" else "꺼짐"
            )
        }

        val provider = providers[device.provider]
            ?: throw SmartHomeApiException(device.provider, 500, "지원하지 않는 플랫폼입니다.")
        val token = tokenFor(device.provider)
            ?: throw SmartHomeApiException(device.provider, 401, "${device.provider.displayName} 토큰이 설정되지 않았습니다.")

        // Step 1: Query real status
        val synced = provider.fetchDeviceStatus(token, device)
        onStatusSynced(synced)

        // Step 2: Wait configured interval before sending toggle command
        delay(intervalMs)

        // Step 3: Toggle based on actual server state
        val targetOn = !synced.isOn
        provider.setPower(token, device, targetOn)
        return DeviceStatusSnapshot(
            isOn = targetOn,
            statusDetail = if (targetOn) "켜짐" else "꺼짐"
        )
    }

    private fun tokenFor(providerType: ProviderType): String? = when (providerType) {
        ProviderType.SMARTTHINGS -> prefs.getSmartThingsToken()
        ProviderType.LG_THINQ -> prefs.getLgThinQToken()
    }
}
