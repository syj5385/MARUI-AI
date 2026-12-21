package com.home.edjooyyjunmarui.ai

import com.home.edjooyyjunmarui.smarthome.data.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext
import org.json.JSONObject
import kotlin.coroutines.coroutineContext

/** An explicit, short on-then-off request. No second model turn or durable routine. */
internal suspend fun timedPower(
    device: SmartHomeDevice,
    seconds: Int,
    provider: SmartHomeProvider,
    token: String
): JSONObject {
    require(seconds in 1..59 && token.isNotBlank()) { "초 단위 제어 시간과 계정 연결을 확인해 주세요." }
    require(device.supportsSwitch && device.category != DeviceCategory.ROBOT_VACUUM &&
            device.provider == provider.providerType) { "이 기기는 초 단위 전원 제어를 지원하지 않습니다." }
    coroutineContext.ensureActive()
    var onAccepted = false
    val offAccepted: Boolean
    try {
        // A lost response can still mean the ON reached the device. Never retry either write.
        try {
            provider.setPower(token, device, true)
            onAccepted = true
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            // The request explicitly includes OFF even if ON cannot be confirmed.
        }
        delay(seconds * 1000L)
    } finally {
        // On cancellation end the pulse early. Keep the exact original device, component and account.
        offAccepted = withContext(NonCancellable) {
            runCatching { provider.setPower(token, device, false) }.isSuccess
        }
    }

    val state = provider.observeAfterOff(token, device)
    return JSONObject().put("device_name", device.name).put("duration_seconds", seconds)
        .put("on_accepted", onAccepted).put("off_accepted", offAccepted)
        .put("observed_power", state).put("attempted", true)
        .put("ok", onAccepted && offAccepted && state == "off")
}
