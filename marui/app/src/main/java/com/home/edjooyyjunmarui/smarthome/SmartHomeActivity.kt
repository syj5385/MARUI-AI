package com.home.edjooyyjunmarui.smarthome

import android.animation.ObjectAnimator
import android.animation.ValueAnimator
import android.app.Dialog
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.ColorDrawable
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.Window
import android.view.animation.LinearInterpolator
import android.widget.LinearLayout
import android.widget.SeekBar
import android.widget.TextView
import android.widget.Toast
import androidx.activity.viewModels
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import androidx.recyclerview.widget.GridLayoutManager
import androidx.recyclerview.widget.ItemTouchHelper
import androidx.recyclerview.widget.RecyclerView
import com.home.edjooyyjunmarui.R
import com.home.edjooyyjunmarui.data.AppPreferences
import com.home.edjooyyjunmarui.databinding.ActivitySmartHomeBinding
import com.home.edjooyyjunmarui.databinding.DialogRoomPickerBinding
import com.home.edjooyyjunmarui.databinding.DialogSmartHomeSettingsBinding
import com.home.edjooyyjunmarui.routine.RoutineListDialog
import com.home.edjooyyjunmarui.smarthome.data.SmartHomeDevice
import com.home.edjooyyjunmarui.smarthome.ui.DeviceControllerDialog
import com.home.edjooyyjunmarui.ui.common.BaseMaruiActivity
import com.home.edjooyyjunmarui.ui.common.applyFadeTransition
import com.home.edjooyyjunmarui.ui.common.enableImmersiveFullscreen
import com.home.edjooyyjunmarui.ui.theme.MaruiPalette
import com.home.edjooyyjunmarui.ui.theme.circleBox
import com.home.edjooyyjunmarui.ui.theme.dp
import com.home.edjooyyjunmarui.ui.theme.paletteFor
import com.home.edjooyyjunmarui.ui.theme.roundedBox
import kotlinx.coroutines.launch

class SmartHomeActivity : BaseMaruiActivity() {

    private lateinit var binding: ActivitySmartHomeBinding
    private lateinit var prefs: AppPreferences
    private val viewModel: SmartHomeViewModel by viewModels()

    private lateinit var adapter: DeviceCardAdapter
    private lateinit var itemTouchHelper: ItemTouchHelper
    private var isDraggingCard: Boolean = false
    private var currentPalette: MaruiPalette = paletteFor(com.home.edjooyyjunmarui.ui.theme.MaruiThemeId.IOS_DARK)
    private var refreshSpinnerAnimator: ObjectAnimator? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableImmersiveFullscreen()
        binding = ActivitySmartHomeBinding.inflate(layoutInflater)
        setContentView(binding.root)

        prefs = AppPreferences(this)
        currentPalette = paletteFor(prefs.getThemeId())

        setupRecyclerView()
        setupClicks()
        applyTheme()
        observeState()
    }

    override fun onResume() {
        super.onResume()
        enableImmersiveFullscreen()
        currentPalette = paletteFor(prefs.getThemeId())
        applyTheme()
        renderState(viewModel.uiState.value)
    }

    private fun setupRecyclerView() {
        adapter = DeviceCardAdapter(
            onDeviceClick = { device -> viewModel.onDeviceClicked(device) },
            onDeviceLongClick = { device ->
                val isHidden = device.id in viewModel.uiState.value.hiddenIds
                DeviceControllerDialog.show(
                    context = this,
                    layoutInflater = layoutInflater,
                    scope = lifecycleScope,
                    prefs = prefs,
                    device = device,
                    isHidden = isHidden,
                    onToggleHidden = {
                        viewModel.toggleDeviceHidden(device.id)
                    },
                    onPowerChanged = { devId, isOn ->
                        viewModel.syncLocalPowerState(devId, isOn)
                    }
                )
            },
            onRoomBadgeClick = { device -> showRoomPickerDialog(device) },
            onStartDrag = { holder ->
                if (viewModel.uiState.value.isEditMode) {
                    itemTouchHelper.startDrag(holder)
                }
            }
        )

        binding.rvDevices.layoutManager = GridLayoutManager(this, 2)
        binding.rvDevices.adapter = adapter
        binding.rvDevices.itemAnimator = null

        val touchCallback = object : ItemTouchHelper.SimpleCallback(
            ItemTouchHelper.UP or ItemTouchHelper.DOWN or ItemTouchHelper.LEFT or ItemTouchHelper.RIGHT,
            0
        ) {
            override fun isLongPressDragEnabled(): Boolean = false

            override fun onMove(
                recyclerView: RecyclerView,
                viewHolder: RecyclerView.ViewHolder,
                target: RecyclerView.ViewHolder
            ): Boolean {
                val from = viewHolder.bindingAdapterPosition
                val to = target.bindingAdapterPosition
                return adapter.moveItem(from, to)
            }

            override fun onSwiped(viewHolder: RecyclerView.ViewHolder, direction: Int) = Unit

            override fun onSelectedChanged(viewHolder: RecyclerView.ViewHolder?, actionState: Int) {
                super.onSelectedChanged(viewHolder, actionState)
                if (actionState == ItemTouchHelper.ACTION_STATE_DRAG && viewHolder != null) {
                    isDraggingCard = true
                    viewHolder.itemView.animate().scaleX(1.04f).scaleY(1.04f).alpha(0.92f).setDuration(120L).start()
                    viewHolder.itemView.elevation = dp(8f).toFloat()
                }
            }

            override fun clearView(recyclerView: RecyclerView, viewHolder: RecyclerView.ViewHolder) {
                super.clearView(recyclerView, viewHolder)
                viewHolder.itemView.animate().scaleX(1f).scaleY(1f).alpha(1f).setDuration(120L).start()
                viewHolder.itemView.elevation = 0f
                if (isDraggingCard) {
                    isDraggingCard = false
                    val currentTab = viewModel.uiState.value.selectedTab
                    viewModel.updateTabDeviceOrder(currentTab, adapter.getCurrentOrderedIds())
                }
            }
        }
        itemTouchHelper = ItemTouchHelper(touchCallback)
        itemTouchHelper.attachToRecyclerView(binding.rvDevices)

        // Dynamically size cards so exactly 2 columns x 3 rows (6 items) fit without scrolling
        binding.rvDevices.addOnLayoutChangeListener { v, _, top, _, bottom, _, _, _, _ ->
            val availableHeight = bottom - top
            if (availableHeight > 0) {
                val verticalMarginPerCard = dp(12f) // 6dp top + 6dp bottom
                val cardHeight = ((availableHeight / 3) - verticalMarginPerCard).coerceAtLeast(dp(110f))
                v.post { adapter.updateCardHeight(cardHeight) }
            }
        }
    }

    override fun onPause() {
        super.onPause()
        stopRefreshSpinner()
    }

    override fun finish() {
        super.finish()
        applyFadeTransition(isClosing = true)
    }

    private fun startRefreshSpinner(oneShot: Boolean = false) {
        if (refreshSpinnerAnimator?.isRunning == true) return
        refreshSpinnerAnimator = ObjectAnimator.ofFloat(binding.ivRefresh, View.ROTATION, 0f, 360f).apply {
            duration = 700L
            interpolator = LinearInterpolator()
            repeatCount = if (oneShot) 0 else ValueAnimator.INFINITE
            start()
        }
    }

    private fun stopRefreshSpinner() {
        refreshSpinnerAnimator?.cancel()
        refreshSpinnerAnimator = null
        binding.ivRefresh.rotation = 0f
    }

    private fun setupClicks() {
        binding.btnBack.setOnClickListener { finish() }
        binding.btnGoHome.setOnClickListener { finish() }
        binding.btnRefresh.setOnClickListener {
            startRefreshSpinner(oneShot = viewModel.uiState.value.isDemoMode)
            viewModel.refreshDevices()
        }
        binding.btnEditFavorites.setOnClickListener { viewModel.toggleEditMode() }
        binding.btnFinishEdit.setOnClickListener { viewModel.toggleEditMode(false) }
        binding.btnRoutines.setOnClickListener {
            RoutineListDialog.show(
                context = this,
                layoutInflater = layoutInflater,
                scope = lifecycleScope,
                prefs = prefs,
                onRoutineExecuted = { viewModel.refreshDevices() }
            )
        }
        binding.btnSmartHomeSettings.setOnClickListener { showSmartHomeSettingsDialog() }
    }

    private fun observeState() {
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                viewModel.uiState.collect { state ->
                    renderState(state)
                    state.toastMessage?.let { msg ->
                        Toast.makeText(this@SmartHomeActivity, msg, Toast.LENGTH_SHORT).show()
                        viewModel.clearToast()
                    }
                }
            }
        }
    }

    private fun applyTheme() {
        val p = currentPalette
        binding.rootLayout.setBackgroundColor(p.background)

        binding.btnBack.background = circleBox(p.surface, p.border, 1f)
        binding.ivBack.setColorFilter(p.textPrimary)
        binding.tvHeaderSubtitle.setTextColor(p.textSecondary)

        binding.btnRefresh.background = circleBox(p.surface, p.border, 1f)
        binding.ivRefresh.setColorFilter(p.textPrimary)

        binding.btnRoutines.background = circleBox(p.surface, p.border, 1f)
        binding.ivRoutines.setColorFilter(p.textPrimary)


        binding.btnSmartHomeSettings.background = circleBox(p.surface, p.border, 1f)
        binding.ivSmartHomeSettings.setColorFilter(p.textPrimary)

        binding.layoutEditBanner.background = roundedBox(p.smartHomeAccentSoft, p.smartHomeAccent, 1f, 14f)
        binding.tvEditBanner.setTextColor(p.textPrimary)
        binding.btnFinishEdit.background = roundedBox(p.smartHomeAccent, radiusDp = 10f)
        binding.btnFinishEdit.setTextColor(p.chipSelectedText)

        binding.tvEmptyTitle.setTextColor(p.textPrimary)
        binding.tvEmptyDesc.setTextColor(p.textSecondary)
        binding.btnEmptyPrimary.background = roundedBox(p.smartHomeAccent, radiusDp = 14f)
        binding.btnEmptyPrimary.setTextColor(p.chipSelectedText)
        binding.btnEmptySecondary.background = roundedBox(p.surface, p.border, 1f, 14f)
        binding.btnEmptySecondary.setTextColor(p.textPrimary)

        binding.btnGoHome.background = roundedBox(p.surface, p.border, 1f, 20f)
        binding.ivBottomHome.setColorFilter(p.smartHomeAccent)
        binding.tvBottomHome.setTextColor(p.textPrimary)
        binding.tvBottomBrand.setTextColor(p.textMuted)
    }

    private fun renderState(state: SmartHomeUiState) {
        val p = currentPalette

        if (state.isLoading) {
            startRefreshSpinner(oneShot = false)
        } else if (refreshSpinnerAnimator?.repeatCount == ValueAnimator.INFINITE) {
            stopRefreshSpinner()
        }

        // Subtitle
        val modeTag = if (state.isDemoMode) " · 데모" else ""
        binding.tvHeaderSubtitle.text = if (state.isEditMode) {
            "편집 모드 · 즐겨찾기 ${state.favoriteIds.size}개"
        } else {
            "${state.selectedTab} · 기기 ${state.visibleDevices.size}개$modeTag"
        }

        // Edit mode button styling
        binding.btnEditFavorites.background = circleBox(
            fillColor = if (state.isEditMode) p.smartHomeAccent else p.surface,
            strokeColor = if (state.isEditMode) p.smartHomeAccent else p.border,
            strokeWidthDp = 1f
        )
        binding.ivEditFavorites.setImageResource(
            if (state.isEditMode) R.drawable.ic_star_filled else R.drawable.ic_star_outline
        )
        binding.ivEditFavorites.setColorFilter(
            if (state.isEditMode) p.chipSelectedText else p.textPrimary
        )
        binding.layoutEditBanner.visibility = if (state.isEditMode) View.VISIBLE else View.GONE

        // Render tabs
        renderTabs(state)

        // Content area
        val visible = state.visibleDevices
        when {
            state.isLoading && state.devices.isEmpty() -> {
                binding.rvDevices.visibility = View.GONE
                binding.layoutEmptyState.visibility = View.VISIBLE
                binding.pbLoading.visibility = View.VISIBLE
                binding.tvEmptyTitle.text = "기기를 불러오는 중..."
                binding.tvEmptyDesc.text = "SmartThings 서버에서 기기 및 방 정보를 가져오고 있습니다."
                binding.btnEmptyPrimary.visibility = View.GONE
                binding.btnEmptySecondary.visibility = View.GONE
            }
            !state.hasAnyProviderToken && !state.isDemoMode -> {
                binding.rvDevices.visibility = View.GONE
                binding.layoutEmptyState.visibility = View.VISIBLE
                binding.pbLoading.visibility = View.GONE
                binding.tvEmptyTitle.text = "스마트홈을 연결해주세요"
                binding.tvEmptyDesc.text = "우측 상단 설정(⚙️)에서 SmartThings 또는 LG ThinQ 토큰을 입력하거나\n데모 모드로 먼저 화면을 확인해볼 수 있습니다."
                binding.btnEmptyPrimary.visibility = View.VISIBLE
                binding.btnEmptyPrimary.text = "설정 열기"
                binding.btnEmptyPrimary.setOnClickListener { showSmartHomeSettingsDialog() }
                binding.btnEmptySecondary.visibility = View.VISIBLE
                binding.btnEmptySecondary.text = "데모 모드"
                binding.btnEmptySecondary.setOnClickListener { viewModel.loadDemoDevices() }
            }
            visible.isEmpty() && state.selectedTab == TAB_FAVORITES -> {
                binding.rvDevices.visibility = View.GONE
                binding.layoutEmptyState.visibility = View.VISIBLE
                binding.pbLoading.visibility = View.GONE
                binding.tvEmptyTitle.text = "즐겨찾는 기기가 없습니다"
                binding.tvEmptyDesc.text = "자주 쓰는 기기를 즐겨찾기에 등록하면\n스마트홈 진입 시 바로 제어할 수 있어요."
                binding.btnEmptyPrimary.visibility = View.VISIBLE
                binding.btnEmptyPrimary.text = "즐겨찾기 기기 선택하기"
                binding.btnEmptyPrimary.setOnClickListener { viewModel.enterFavoritesSelectionFlow() }
                binding.btnEmptySecondary.visibility = View.GONE
            }
            visible.isEmpty() -> {
                binding.rvDevices.visibility = View.GONE
                binding.layoutEmptyState.visibility = View.VISIBLE
                binding.pbLoading.visibility = View.GONE
                binding.tvEmptyTitle.text = "표시할 기기가 없습니다"
                binding.tvEmptyDesc.text = "선택한 탭에 등록된 기기가 없습니다."
                binding.btnEmptyPrimary.visibility = View.VISIBLE
                binding.btnEmptyPrimary.text = "모든 기기 보기"
                binding.btnEmptyPrimary.setOnClickListener { viewModel.selectTab(TAB_ALL) }
                binding.btnEmptySecondary.visibility = View.GONE
            }
            else -> {
                binding.rvDevices.visibility = View.VISIBLE
                binding.layoutEmptyState.visibility = View.GONE
                adapter.submit(
                    devices = visible,
                    favorites = state.favoriteIds,
                    busyMap = state.busyPhaseByDeviceId,
                    editMode = state.isEditMode,
                    themePalette = p
                )
            }
        }
    }

    private fun renderTabs(state: SmartHomeUiState) {
        val p = currentPalette
        binding.layoutTabs.removeAllViews()
        state.tabs.forEachIndexed { idx, tabName ->
            val selected = tabName == state.selectedTab
            val chip = TextView(this).apply {
                text = tabName
                textSize = 14f
                setTypeface(typeface, if (selected) Typeface.BOLD else Typeface.NORMAL)
                setTextColor(if (selected) p.chipSelectedText else p.chipUnselectedText)
                setPadding(dp(16f), dp(9f), dp(16f), dp(9f))
                background = roundedBox(
                    fillColor = if (selected) p.chipSelectedBg else p.chipUnselectedBg,
                    strokeColor = if (selected) null else p.border,
                    strokeWidthDp = 1f,
                    radiusDp = 20f
                )
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.WRAP_CONTENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                ).apply {
                    if (idx > 0) marginStart = dp(8f)
                }
                setOnClickListener { viewModel.selectTab(tabName) }
            }
            binding.layoutTabs.addView(chip)
        }
    }

    private fun showSmartHomeSettingsDialog() {
        val dialog = Dialog(this)
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE)
        val dlg = DialogSmartHomeSettingsBinding.inflate(layoutInflater)
        dialog.setContentView(dlg.root)
        dialog.window?.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        dialog.window?.setLayout(
            (resources.displayMetrics.widthPixels * 0.92f).toInt(),
            ViewGroup.LayoutParams.WRAP_CONTENT
        )

        val p = currentPalette
        dlg.dialogRoot.background = roundedBox(p.background, p.border, 1f, 26f)
        dlg.tvSettingsTitle.setTextColor(p.textPrimary)
        dlg.tvSettingsSub.setTextColor(p.textSecondary)
        dlg.btnCloseSettings.background = circleBox(p.surface, p.border, 1f)
        dlg.ivCloseSettings.setColorFilter(p.textPrimary)

        // Card 1: SmartThings
        dlg.cardSmartThings.background = roundedBox(p.surface, p.border, 1f, 20f)
        dlg.tvStTitle.setTextColor(p.textPrimary)
        dlg.tvStDesc.setTextColor(p.textSecondary)
        dlg.etSmartThingsToken.background = roundedBox(p.surfaceVariant, p.border, 1f, 12f)
        dlg.etSmartThingsToken.setTextColor(p.textPrimary)
        dlg.etSmartThingsToken.setHintTextColor(p.textMuted)
        dlg.etSmartThingsToken.setText(viewModel.getSavedSmartThingsToken())

        dlg.btnSaveToken.background = roundedBox(p.smartHomeAccent, radiusDp = 12f)
        dlg.btnSaveToken.setTextColor(p.chipSelectedText)
        dlg.btnClearToken.background = roundedBox(p.surfaceVariant, p.border, 1f, 12f)
        dlg.btnClearToken.setTextColor(p.danger)
        dlg.btnDemoMode.background = roundedBox(p.surfaceVariant, p.border, 1f, 12f)
        dlg.btnDemoMode.setTextColor(p.textPrimary)

        // Card 2: Interval (500ms ~ 3000ms, 500ms step)
        dlg.cardInterval.background = roundedBox(p.surface, p.border, 1f, 20f)
        dlg.tvIntervalTitle.setTextColor(p.textPrimary)
        dlg.tvIntervalDesc.setTextColor(p.textSecondary)
        dlg.tvIntervalValue.background = roundedBox(p.smartHomeAccentSoft, radiusDp = 10f)
        dlg.tvIntervalValue.setTextColor(p.smartHomeAccent)
        dlg.btnIntervalMinus.background = circleBox(p.surfaceVariant, p.border, 1f)
        dlg.btnIntervalMinus.setTextColor(p.textPrimary)
        dlg.btnIntervalPlus.background = circleBox(p.surfaceVariant, p.border, 1f)
        dlg.btnIntervalPlus.setTextColor(p.textPrimary)
        dlg.tvIntervalMin.setTextColor(p.textMuted)
        dlg.tvIntervalMax.setTextColor(p.textMuted)

        fun updateIntervalUi(intervalMs: Long) {
            val step = ((intervalMs - AppPreferences.MIN_TOGGLE_INTERVAL_MS) / AppPreferences.STEP_TOGGLE_INTERVAL_MS)
                .toInt().coerceIn(0, 5)
            if (dlg.seekInterval.progress != step) {
                dlg.seekInterval.progress = step
            }
            val sec = intervalMs / 1000.0
            dlg.tvIntervalValue.text = String.format("%.1f초 (%dms)", sec, intervalMs)
        }

        var selectedIntervalMs = viewModel.uiState.value.toggleIntervalMs
        updateIntervalUi(selectedIntervalMs)

        dlg.seekInterval.setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
            override fun onProgressChanged(seekBar: SeekBar?, progress: Int, fromUser: Boolean) {
                val ms = AppPreferences.MIN_TOGGLE_INTERVAL_MS + (progress * AppPreferences.STEP_TOGGLE_INTERVAL_MS)
                selectedIntervalMs = ms
                updateIntervalUi(ms)
                if (fromUser) {
                    viewModel.setToggleIntervalMs(ms)
                }
            }
            override fun onStartTrackingTouch(seekBar: SeekBar?) = Unit
            override fun onStopTrackingTouch(seekBar: SeekBar?) = Unit
        })

        dlg.btnIntervalMinus.setOnClickListener {
            val next = (selectedIntervalMs - AppPreferences.STEP_TOGGLE_INTERVAL_MS)
                .coerceAtLeast(AppPreferences.MIN_TOGGLE_INTERVAL_MS)
            selectedIntervalMs = next
            viewModel.setToggleIntervalMs(next)
            updateIntervalUi(next)
        }

        dlg.btnIntervalPlus.setOnClickListener {
            val next = (selectedIntervalMs + AppPreferences.STEP_TOGGLE_INTERVAL_MS)
                .coerceAtMost(AppPreferences.MAX_TOGGLE_INTERVAL_MS)
            selectedIntervalMs = next
            viewModel.setToggleIntervalMs(next)
            updateIntervalUi(next)
        }

        // Card 2: LG ThinQ Integration
        dlg.cardLgThinQ.background = roundedBox(p.surface, p.border, 1f, 20f)
        dlg.tvLgTitle.setTextColor(p.textPrimary)
        dlg.tvLgDesc.setTextColor(p.textSecondary)
        dlg.tvLgBadge.background = roundedBox(p.smartHomeAccentSoft, radiusDp = 10f)
        dlg.tvLgBadge.setTextColor(p.smartHomeAccent)
        dlg.etLgThinQToken.background = roundedBox(p.surfaceVariant, p.border, 1f, 12f)
        dlg.etLgThinQToken.setTextColor(p.textPrimary)
        dlg.etLgThinQToken.setHintTextColor(p.textMuted)
        dlg.etLgThinQToken.setText(viewModel.getSavedLgThinQToken())
        dlg.btnSaveLgToken.background = roundedBox(p.smartHomeAccent, radiusDp = 12f)
        dlg.btnSaveLgToken.setTextColor(p.chipSelectedText)
        dlg.btnClearLgToken.background = roundedBox(p.surfaceVariant, p.border, 1f, 12f)
        dlg.btnClearLgToken.setTextColor(p.danger)

        // Button actions
        dlg.btnCloseSettings.setOnClickListener { dialog.dismiss() }
        dlg.btnSaveToken.setOnClickListener {
            viewModel.saveAndConnectSmartThings(dlg.etSmartThingsToken.text.toString()) {
                dialog.dismiss()
            }
        }
        dlg.btnClearToken.setOnClickListener {
            viewModel.clearSmartThingsToken()
            dlg.etSmartThingsToken.setText("")
        }
        dlg.btnSaveLgToken.setOnClickListener {
            viewModel.saveAndConnectLgThinQ(dlg.etLgThinQToken.text.toString()) {
                dialog.dismiss()
            }
        }
        dlg.btnClearLgToken.setOnClickListener {
            viewModel.clearLgThinQToken()
            dlg.etLgThinQToken.setText("")
        }
        dlg.btnDemoMode.setOnClickListener {
            viewModel.loadDemoDevices(showToast = true)
            dialog.dismiss()
        }

        dialog.show()
    }

    private fun showRoomPickerDialog(device: SmartHomeDevice) {
        val dialog = Dialog(this)
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE)
        val dlg = DialogRoomPickerBinding.inflate(layoutInflater)
        dialog.setContentView(dlg.root)
        dialog.window?.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        dialog.window?.setLayout(
            (resources.displayMetrics.widthPixels * 0.90f).toInt(),
            ViewGroup.LayoutParams.WRAP_CONTENT
        )

        val p = currentPalette
        dlg.dialogRoot.background = roundedBox(p.background, p.border, 1f, 26f)
        dlg.tvRoomDialogTitle.setTextColor(p.textPrimary)
        dlg.tvRoomDialogDevice.text = "${device.name} · 현재: ${device.roomName}"
        dlg.tvRoomDialogDevice.setTextColor(p.textSecondary)
        dlg.btnCloseRoom.background = circleBox(p.surface, p.border, 1f)
        dlg.ivCloseRoom.setColorFilter(p.textPrimary)

        dlg.tvExistingRoomsLabel.setTextColor(p.textSecondary)
        dlg.tvNewRoomLabel.setTextColor(p.textSecondary)

        dlg.etNewRoomName.background = roundedBox(p.surfaceVariant, p.border, 1f, 12f)
        dlg.etNewRoomName.setTextColor(p.textPrimary)
        dlg.etNewRoomName.setHintTextColor(p.textMuted)
        dlg.btnAddNewRoom.background = roundedBox(p.smartHomeAccent, radiusDp = 12f)
        dlg.btnAddNewRoom.setTextColor(p.chipSelectedText)

        val rooms = viewModel.uiState.value.assignableRooms
        dlg.layoutRoomOptions.removeAllViews()
        rooms.forEachIndexed { idx, roomName ->
            val isCurrent = roomName == device.roomName
            val row = TextView(this).apply {
                text = if (isCurrent) "$roomName (현재 위치)" else roomName
                textSize = 15f
                gravity = Gravity.CENTER_VERTICAL
                setTypeface(typeface, if (isCurrent) Typeface.BOLD else Typeface.NORMAL)
                setTextColor(if (isCurrent) p.smartHomeAccent else p.textPrimary)
                setPadding(dp(16f), dp(12f), dp(16f), dp(12f))
                background = roundedBox(
                    fillColor = if (isCurrent) p.surfaceActive else p.surface,
                    strokeColor = if (isCurrent) p.smartHomeAccent else p.border,
                    strokeWidthDp = if (isCurrent) 1.5f else 1f,
                    radiusDp = 14f
                )
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                ).apply {
                    if (idx > 0) topMargin = dp(8f)
                }
                setOnClickListener {
                    viewModel.assignDeviceRoom(device.id, roomName)
                    dialog.dismiss()
                }
            }
            dlg.layoutRoomOptions.addView(row)
        }

        dlg.btnCloseRoom.setOnClickListener { dialog.dismiss() }
        dlg.btnAddNewRoom.setOnClickListener {
            val newRoom = dlg.etNewRoomName.text.toString().trim()
            if (newRoom.isBlank()) {
                Toast.makeText(this, "새 장소 이름을 입력해주세요.", Toast.LENGTH_SHORT).show()
            } else {
                viewModel.assignDeviceRoom(device.id, newRoom)
                dialog.dismiss()
            }
        }

        val isHidden = device.id in viewModel.uiState.value.hiddenIds
        dlg.btnToggleHideDevice.background = roundedBox(p.surfaceVariant, p.border, 1f, 14f)
        dlg.btnToggleHideDevice.text = if (isHidden) "숨김 해제 (목록으로 복원)" else "이 기기 숨기기"
        dlg.btnToggleHideDevice.setTextColor(if (isHidden) p.smartHomeAccent else p.danger)
        dlg.btnToggleHideDevice.setOnClickListener {
            viewModel.toggleDeviceHidden(device.id)
            dialog.dismiss()
        }

        dialog.show()
    }
}
