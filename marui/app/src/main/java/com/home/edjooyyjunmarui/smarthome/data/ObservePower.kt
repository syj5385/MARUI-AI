package com.home.edjooyyjunmarui.smarthome.data

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay

/** Only retry reads. An inferred default power value is not a device report. */
internal suspend fun SmartHomeProvider.observeAfterOff(token: String, device: SmartHomeDevice): String {
    var observed: Boolean? = null
    for (pause in listOf(350L, 1000L, 2000L)) {
        delay(pause)
        val power = try {
            fetchDeviceStatus(token, device).reportedPower
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            null
        }
        if (power != null) observed = power
        if (observed == false) break
    }
    return when (observed) { true -> "on"; false -> "off"; null -> "unknown" }
}
