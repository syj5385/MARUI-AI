package com.home.edjooyyjunmarui.data

data class ServiceModelSettings(val backend: String, val model: String?, val effort: String?)

data class MaruiServiceConnection(
    val connectionId: String,
    val sessionId: String,
    val settings: ServiceModelSettings
)
