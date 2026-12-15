package com.home.edjooyyjunmarui.smarthome.data

interface SmartHomeProvider {
    val providerType: ProviderType

    suspend fun fetchDevices(token: String): List<SmartHomeDevice>

    suspend fun fetchDeviceStatus(token: String, device: SmartHomeDevice): DeviceStatusSnapshot

    suspend fun setPower(token: String, device: SmartHomeDevice, turnOn: Boolean)
}
