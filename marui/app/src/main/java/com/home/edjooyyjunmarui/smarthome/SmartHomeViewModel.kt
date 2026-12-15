package com.home.edjooyyjunmarui.smarthome

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.home.edjooyyjunmarui.data.AppPreferences
import com.home.edjooyyjunmarui.smarthome.data.ROOM_OTHERS
import com.home.edjooyyjunmarui.smarthome.data.SmartHomeApiException
import com.home.edjooyyjunmarui.smarthome.data.SmartHomeDevice
import com.home.edjooyyjunmarui.smarthome.data.SmartHomeRepository
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

const val TAB_FAVORITES = "즐겨찾기"
const val TAB_ALL = "모든 기기"
const val TAB_HIDDEN = "숨김"

data class SmartHomeUiState(
    val devices: List<SmartHomeDevice> = emptyList(),
    val selectedTab: String = TAB_FAVORITES,
    val favoriteIds: Set<String> = emptySet(),
    val hiddenIds: Set<String> = emptySet(),
    val deviceOrderByTab: Map<String, List<String>> = emptyMap(),
    val customRoomOverrides: Map<String, String> = emptyMap(),
    val customRoomNames: Set<String> = emptySet(),
    val busyPhaseByDeviceId: Map<String, String> = emptyMap(),
    val isEditMode: Boolean = false,
    val isLoading: Boolean = false,
    val isDemoMode: Boolean = false,
    val hasSmartThingsToken: Boolean = false,
    val hasLgThinQToken: Boolean = false,
    val toggleIntervalMs: Long = AppPreferences.DEFAULT_TOGGLE_INTERVAL_MS,
    val toastMessage: String? = null
) {
    val hasAnyProviderToken: Boolean
        get() = hasSmartThingsToken || hasLgThinQToken
    val tabs: List<String>
        get() {
            val activeDevices = devices.filter { it.id !in hiddenIds }
            val roomSet = linkedSetOf<String>()
            activeDevices.map { it.roomName }
                .filter { it != ROOM_OTHERS }
                .sorted()
                .forEach { roomSet.add(it) }
            customRoomNames
                .filter { it != ROOM_OTHERS }
                .sorted()
                .forEach { roomSet.add(it) }

            val hasOthers = activeDevices.any { it.roomName == ROOM_OTHERS }
            val hasHidden = devices.any { it.id in hiddenIds }
            val result = mutableListOf(TAB_FAVORITES, TAB_ALL)
            result.addAll(roomSet)
            if (hasOthers) {
                result.add(ROOM_OTHERS)
            }
            if (hasHidden) {
                result.add(TAB_HIDDEN)
            }
            return result
        }

    val assignableRooms: List<String>
        get() {
            val rooms = linkedSetOf<String>()
            devices.map { it.roomName }
                .filter { it != ROOM_OTHERS }
                .sorted()
                .forEach { rooms.add(it) }
            customRoomNames
                .filter { it != ROOM_OTHERS }
                .sorted()
                .forEach { rooms.add(it) }
            rooms.add(ROOM_OTHERS)
            return rooms.toList()
        }

    val visibleDevices: List<SmartHomeDevice>
        get() {
            val filtered = when (selectedTab) {
                TAB_HIDDEN -> devices.filter { it.id in hiddenIds }
                TAB_FAVORITES -> devices.filter { it.id in favoriteIds && it.id !in hiddenIds }
                TAB_ALL -> devices.filter { it.id !in hiddenIds }
                else -> devices.filter { it.roomName == selectedTab && it.id !in hiddenIds }
            }
            val savedOrder = deviceOrderByTab[selectedTab] ?: return filtered
            if (savedOrder.isEmpty()) return filtered
            val orderIndex = savedOrder.withIndex().associate { (idx, id) -> id to idx }
            return filtered.sortedBy { orderIndex[it.id] ?: Int.MAX_VALUE }
        }
}

class SmartHomeViewModel(application: Application) : AndroidViewModel(application) {
    private val prefs = AppPreferences(application)
    private val repository = SmartHomeRepository(prefs)

    private val _uiState = MutableStateFlow(
        SmartHomeUiState(
            favoriteIds = prefs.getFavoriteIds(),
            hiddenIds = prefs.getHiddenDeviceIds(),
            deviceOrderByTab = prefs.getDeviceOrderByTab(),
            customRoomOverrides = prefs.getCustomRoomOverrides(),
            customRoomNames = prefs.getCustomRoomNames(),
            isDemoMode = prefs.isDemoMode(),
            hasSmartThingsToken = prefs.getSmartThingsToken() != null,
            hasLgThinQToken = prefs.getLgThinQToken() != null,
            toggleIntervalMs = prefs.getToggleIntervalMs()
        )
    )
    val uiState: StateFlow<SmartHomeUiState> = _uiState.asStateFlow()

    init {
        loadInitial()
    }

    private fun loadInitial() {
        val state = _uiState.value
        when {
            state.hasAnyProviderToken && !state.isDemoMode -> refreshDevices()
            state.isDemoMode -> loadDemoDevices(showToast = false)
            else -> Unit
        }
    }

    fun getSavedSmartThingsToken(): String = prefs.getSmartThingsToken().orEmpty()

    fun getSavedLgThinQToken(): String = prefs.getLgThinQToken().orEmpty()

    fun selectTab(tab: String) {
        _uiState.update { it.copy(selectedTab = tab) }
    }

    fun toggleEditMode(forceState: Boolean? = null) {
        _uiState.update {
            it.copy(isEditMode = forceState ?: !it.isEditMode)
        }
    }

    fun enterFavoritesSelectionFlow() {
        _uiState.update {
            it.copy(
                selectedTab = TAB_ALL,
                isEditMode = true
            )
        }
    }

    fun toggleFavorite(deviceId: String) {
        val current = _uiState.value.favoriteIds
        val updated = if (deviceId in current) current - deviceId else current + deviceId
        prefs.saveFavoriteIds(updated)
        _uiState.update { it.copy(favoriteIds = updated) }
    }

    fun toggleDeviceHidden(deviceId: String) {
        val current = _uiState.value.hiddenIds
        val willHide = deviceId !in current
        val updated = if (willHide) current + deviceId else current - deviceId
        prefs.saveHiddenDeviceIds(updated)
        _uiState.update { state ->
            val nextState = state.copy(hiddenIds = updated)
            val nextSelected = if (state.selectedTab in nextState.tabs) state.selectedTab else TAB_ALL
            nextState.copy(
                selectedTab = nextSelected,
                toastMessage = if (willHide) "기기를 '숨김' 탭으로 이동했습니다." else "기기 숨김을 해제했습니다."
            )
        }
    }

    fun updateTabDeviceOrder(tabName: String, orderedIds: List<String>) {
        prefs.saveDeviceOrderForTab(tabName, orderedIds)
        _uiState.update { state ->
            val updatedMap = state.deviceOrderByTab.toMutableMap()
            updatedMap[tabName] = orderedIds
            state.copy(deviceOrderByTab = updatedMap)
        }
    }

    fun setToggleIntervalMs(intervalMs: Long) {
        val clamped = intervalMs.coerceIn(
            AppPreferences.MIN_TOGGLE_INTERVAL_MS,
            AppPreferences.MAX_TOGGLE_INTERVAL_MS
        )
        prefs.setToggleIntervalMs(clamped)
        _uiState.update { it.copy(toggleIntervalMs = clamped) }
    }

    fun assignDeviceRoom(deviceId: String, newRoomName: String) {
        val trimmed = newRoomName.trim()
        if (trimmed.isBlank()) return

        val updatedOverrides = _uiState.value.customRoomOverrides.toMutableMap()
        updatedOverrides[deviceId] = trimmed
        prefs.saveCustomRoomOverrides(updatedOverrides)

        val updatedRoomNames = _uiState.value.customRoomNames.toMutableSet()
        if (trimmed != ROOM_OTHERS) {
            prefs.addCustomRoomName(trimmed)
            updatedRoomNames.add(trimmed)
        }

        _uiState.update { state ->
            val remapped = repository.applyRoomOverrides(state.devices, updatedOverrides)
            val nextTabs = state.copy(
                devices = remapped,
                customRoomOverrides = updatedOverrides,
                customRoomNames = updatedRoomNames
            ).tabs
            val nextSelected = if (state.selectedTab in nextTabs) state.selectedTab else TAB_FAVORITES
            state.copy(
                devices = remapped,
                customRoomOverrides = updatedOverrides,
                customRoomNames = updatedRoomNames,
                selectedTab = nextSelected,
                toastMessage = "기기 위치를 '$trimmed'(으)로 변경했습니다."
            )
        }
    }

    fun saveAndConnectSmartThings(token: String, onSuccess: () -> Unit = {}) {
        val trimmed = token.trim()
        if (trimmed.isBlank()) {
            _uiState.update { it.copy(toastMessage = "SmartThings 토큰을 입력해주세요.") }
            return
        }

        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true) }
            try {
                repository.testSmartThingsToken(trimmed)
                prefs.saveSmartThingsToken(trimmed)
                prefs.setDemoMode(false)
                val allDevices = repository.fetchAllDevices()
                _uiState.update { state ->
                    state.copy(
                        isLoading = false,
                        isDemoMode = false,
                        hasSmartThingsToken = true,
                        devices = allDevices,
                        toastMessage = "SmartThings 연결 완료 (총 ${allDevices.size}개 기기)"
                    )
                }
                onSuccess()
            } catch (e: Exception) {
                _uiState.update {
                    it.copy(
                        isLoading = false,
                        toastMessage = e.message ?: "SmartThings 연결에 실패했습니다."
                    )
                }
            }
        }
    }

    fun clearSmartThingsToken() {
        prefs.clearSmartThingsToken()
        prefs.setDemoMode(false)
        _uiState.update {
            it.copy(
                hasSmartThingsToken = false,
                isDemoMode = false,
                toastMessage = "SmartThings 토큰이 초기화되었습니다."
            )
        }
        if (_uiState.value.hasLgThinQToken) {
            refreshDevices()
        } else {
            _uiState.update { it.copy(devices = emptyList(), selectedTab = TAB_FAVORITES) }
        }
    }

    fun saveAndConnectLgThinQ(token: String, onSuccess: () -> Unit = {}) {
        val trimmed = token.trim()
        if (trimmed.isBlank()) {
            _uiState.update { it.copy(toastMessage = "LG ThinQ PAT 토큰을 입력해주세요.") }
            return
        }

        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true) }
            try {
                val lgDevices = repository.testLgThinQToken(trimmed)
                prefs.saveLgThinQToken(trimmed)
                prefs.setDemoMode(false)
                val allDevices = repository.fetchAllDevices()
                _uiState.update { state ->
                    state.copy(
                        isLoading = false,
                        isDemoMode = false,
                        hasLgThinQToken = true,
                        devices = allDevices,
                        toastMessage = "LG ThinQ 연결 완료 (${lgDevices.size}개 기기)"
                    )
                }
                onSuccess()
            } catch (e: Exception) {
                _uiState.update {
                    it.copy(
                        isLoading = false,
                        toastMessage = e.message ?: "LG ThinQ 연결에 실패했습니다."
                    )
                }
            }
        }
    }

    fun clearLgThinQToken() {
        prefs.clearLgThinQToken()
        prefs.setDemoMode(false)
        _uiState.update {
            it.copy(
                hasLgThinQToken = false,
                isDemoMode = false,
                toastMessage = "LG ThinQ 토큰이 초기화되었습니다."
            )
        }
        if (_uiState.value.hasSmartThingsToken) {
            refreshDevices()
        } else {
            _uiState.update { it.copy(devices = emptyList(), selectedTab = TAB_FAVORITES) }
        }
    }

    fun loadDemoDevices(showToast: Boolean = true) {
        prefs.setDemoMode(true)
        val demo = repository.demoDevices()
        val favs = _uiState.value.favoriteIds.ifEmpty {
            val defaults = demo.take(6).map { it.id }.toSet()
            prefs.saveFavoriteIds(defaults)
            defaults
        }
        _uiState.update {
            it.copy(
                isDemoMode = true,
                isLoading = false,
                devices = demo,
                favoriteIds = favs,
                toastMessage = if (showToast) "데모 모드로 전환했습니다." else null
            )
        }
    }

    fun refreshDevices() {
        val state = _uiState.value
        if (state.isDemoMode) {
            loadDemoDevices(showToast = false)
            return
        }
        if (!state.hasAnyProviderToken) {
            _uiState.update { it.copy(toastMessage = "우측 상단 설정에서 SmartThings 또는 LG ThinQ 토큰을 입력해주세요.") }
            return
        }

        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true) }
            try {
                val devices = repository.fetchAllDevices()
                _uiState.update { current ->
                    val updated = current.copy(isLoading = false, devices = devices)
                    val nextTab = if (current.selectedTab in updated.tabs) current.selectedTab else TAB_FAVORITES
                    updated.copy(selectedTab = nextTab)
                }
            } catch (e: SmartHomeApiException) {
                _uiState.update {
                    it.copy(isLoading = false, toastMessage = e.message)
                }
            } catch (e: Exception) {
                _uiState.update {
                    it.copy(isLoading = false, toastMessage = "기기 목록을 불러오지 못했습니다. 네트워크를 확인해주세요.")
                }
            }
        }
    }

    fun onDeviceClicked(device: SmartHomeDevice) {
        val state = _uiState.value
        if (state.isEditMode) {
            toggleFavorite(device.id)
            return
        }

        if (!device.supportsSwitch) {
            _uiState.update {
                it.copy(toastMessage = "'${device.name}'은(는) 전원 토글을 지원하지 않는 기기입니다.")
            }
            return
        }

        if (device.id in state.busyPhaseByDeviceId) {
            return
        }

        val intervalMs = state.toggleIntervalMs
        val intervalText = String.format("%.1f초", intervalMs / 1000.0)

        viewModelScope.launch {
            setDeviceBusy(device.id, "상태 확인 중...")
            try {
                val finalSnapshot = repository.syncThenToggle(
                    device = device,
                    isDemoMode = state.isDemoMode,
                    intervalMs = intervalMs,
                    onStatusSynced = { synced ->
                        updateLocalDevice(device.id) {
                            it.copy(isOn = synced.isOn, statusDetail = synced.statusDetail)
                        }
                        setDeviceBusy(device.id, "전환 대기 ($intervalText)")
                    }
                )
                updateLocalDevice(device.id) {
                    it.copy(isOn = finalSnapshot.isOn, statusDetail = finalSnapshot.statusDetail)
                }
            } catch (e: SmartHomeApiException) {
                _uiState.update { it.copy(toastMessage = "${device.name}: ${e.message}") }
            } catch (e: Exception) {
                _uiState.update { it.copy(toastMessage = "${device.name} 제어에 실패했습니다.") }
            } finally {
                clearDeviceBusy(device.id)
            }
        }
    }

    fun clearToast() {
        _uiState.update { it.copy(toastMessage = null) }
    }

    fun syncLocalPowerState(deviceId: String, isOn: Boolean) {
        updateLocalDevice(deviceId) {
            it.copy(
                isOn = isOn,
                statusDetail = if (isOn) "켜짐" else "꺼짐"
            )
        }
    }

    private fun setDeviceBusy(deviceId: String, label: String) {
        _uiState.update {
            it.copy(busyPhaseByDeviceId = it.busyPhaseByDeviceId + (deviceId to label))
        }
    }

    private fun clearDeviceBusy(deviceId: String) {
        _uiState.update {
            it.copy(busyPhaseByDeviceId = it.busyPhaseByDeviceId - deviceId)
        }
    }

    private fun updateLocalDevice(deviceId: String, transform: (SmartHomeDevice) -> SmartHomeDevice) {
        _uiState.update { current ->
            current.copy(
                devices = current.devices.map { if (it.id == deviceId) transform(it) else it }
            )
        }
    }
}
