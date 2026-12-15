package com.home.edjooyyjunmarui.smarthome

import android.content.res.ColorStateList
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import androidx.recyclerview.widget.RecyclerView
import com.home.edjooyyjunmarui.R
import com.home.edjooyyjunmarui.databinding.ItemDeviceCardBinding
import com.home.edjooyyjunmarui.smarthome.data.ROOM_OTHERS
import com.home.edjooyyjunmarui.smarthome.data.SmartHomeDevice
import com.home.edjooyyjunmarui.ui.common.deviceIconRes
import com.home.edjooyyjunmarui.ui.theme.MaruiPalette
import com.home.edjooyyjunmarui.ui.theme.circleBox
import com.home.edjooyyjunmarui.ui.theme.roundedBox

class DeviceCardAdapter(
    private val onDeviceClick: (SmartHomeDevice) -> Unit,
    private val onDeviceLongClick: (SmartHomeDevice) -> Unit,
    private val onRoomBadgeClick: (SmartHomeDevice) -> Unit,
    private val onStartDrag: (RecyclerView.ViewHolder) -> Unit = {}
) : RecyclerView.Adapter<DeviceCardAdapter.DeviceViewHolder>() {

    private var items: MutableList<SmartHomeDevice> = mutableListOf()
    private var favoriteIds: Set<String> = emptySet()
    private var busyPhaseMap: Map<String, String> = emptyMap()
    private var isEditMode: Boolean = false
    private var palette: MaruiPalette? = null
    private var cardHeightPx: Int = 0

    fun submit(
        devices: List<SmartHomeDevice>,
        favorites: Set<String>,
        busyMap: Map<String, String>,
        editMode: Boolean,
        themePalette: MaruiPalette
    ) {
        items = devices.toMutableList()
        favoriteIds = favorites
        busyPhaseMap = busyMap
        isEditMode = editMode
        palette = themePalette
        notifyDataSetChanged()
    }

    fun moveItem(fromPosition: Int, toPosition: Int): Boolean {
        if (fromPosition !in items.indices || toPosition !in items.indices || fromPosition == toPosition) {
            return false
        }
        val moved = items.removeAt(fromPosition)
        items.add(toPosition, moved)
        notifyItemMoved(fromPosition, toPosition)
        return true
    }

    fun getCurrentOrderedIds(): List<String> = items.map { it.id }

    fun updateCardHeight(heightPx: Int) {
        if (heightPx > 0 && heightPx != cardHeightPx) {
            cardHeightPx = heightPx
            notifyDataSetChanged()
        }
    }

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): DeviceViewHolder {
        val binding = ItemDeviceCardBinding.inflate(
            LayoutInflater.from(parent.context),
            parent,
            false
        )
        return DeviceViewHolder(binding)
    }

    override fun onBindViewHolder(holder: DeviceViewHolder, position: Int) {
        val device = items[position]
        val p = palette ?: return
        holder.bind(
            device = device,
            isFavorite = device.id in favoriteIds,
            busyLabel = busyPhaseMap[device.id],
            isEditMode = isEditMode,
            palette = p,
            heightPx = cardHeightPx
        )
    }

    override fun getItemCount(): Int = items.size

    inner class DeviceViewHolder(
        private val binding: ItemDeviceCardBinding
    ) : RecyclerView.ViewHolder(binding.root) {

        fun bind(
            device: SmartHomeDevice,
            isFavorite: Boolean,
            busyLabel: String?,
            isEditMode: Boolean,
            palette: MaruiPalette,
            heightPx: Int
        ) {
            val ctx = binding.root.context
            if (heightPx > 0) {
                val lp = binding.cardRoot.layoutParams
                if (lp.height != heightPx) {
                    lp.height = heightPx
                    binding.cardRoot.layoutParams = lp
                }
            }

            val isOn = device.isOn && device.supportsSwitch
            val isBusy = busyLabel != null

            val cardFill = when {
                isEditMode && isFavorite -> palette.surfaceActive
                isOn -> palette.surfaceActive
                else -> palette.surface
            }
            val cardStroke = when {
                isEditMode && isFavorite -> palette.smartHomeAccent
                isOn -> palette.borderActive
                else -> palette.border
            }
            val strokeWidth = if ((isEditMode && isFavorite) || isOn) 1.6f else 1f

            binding.cardRoot.background = ctx.roundedBox(cardFill, cardStroke, strokeWidth, 22f)

            binding.ivDeviceIcon.setImageResource(deviceIconRes(device.category))
            binding.ivDeviceIcon.setColorFilter(
                if (isOn) palette.smartHomeAccent else palette.textSecondary
            )

            binding.tvDeviceName.text = device.name
            binding.tvDeviceName.setTextColor(palette.textPrimary)

            // Top-right indicator: busy spinner vs favorite star (edit mode) vs status dot
            when {
                isBusy -> {
                    binding.pbBusy.visibility = View.VISIBLE
                    binding.pbBusy.indeterminateTintList = ColorStateList.valueOf(palette.smartHomeAccent)
                    binding.ivFavoriteBadge.visibility = View.GONE
                    binding.viewStatusDot.visibility = View.GONE
                }
                isEditMode -> {
                    binding.pbBusy.visibility = View.GONE
                    binding.ivFavoriteBadge.visibility = View.VISIBLE
                    binding.ivFavoriteBadge.setImageResource(
                        if (isFavorite) R.drawable.ic_star_filled else R.drawable.ic_star_outline
                    )
                    binding.ivFavoriteBadge.setColorFilter(
                        if (isFavorite) palette.monitorAccent else palette.textMuted
                    )
                    binding.viewStatusDot.visibility = View.GONE
                }
                else -> {
                    binding.pbBusy.visibility = View.GONE
                    binding.ivFavoriteBadge.visibility = View.GONE
                    binding.viewStatusDot.visibility = View.VISIBLE
                    binding.viewStatusDot.background = ctx.circleBox(
                        if (isOn) palette.smartHomeAccent else palette.textMuted
                    )
                }
            }

            // Bottom status text
            binding.tvDeviceStatus.text = when {
                busyLabel != null -> busyLabel
                !device.supportsSwitch -> device.statusDetail ?: "모니터링"
                isOn -> device.statusDetail ?: "켜짐"
                else -> "꺼짐"
            }
            binding.tvDeviceStatus.setTextColor(
                when {
                    busyLabel != null -> palette.monitorAccent
                    isOn -> palette.smartHomeAccent
                    else -> palette.textSecondary
                }
            )

            // Room badge (tappable to change room, especially helpful for "기타")
            val isUnassigned = device.roomName == ROOM_OTHERS
            binding.tvRoomBadge.text = if (isEditMode || isUnassigned) "${device.roomName} ✎" else device.roomName
            binding.tvRoomBadge.background = ctx.roundedBox(
                fillColor = if (isUnassigned) palette.monitorAccentSoft else palette.surfaceVariant,
                strokeColor = if (isUnassigned) palette.monitorAccent else null,
                strokeWidthDp = 0.8f,
                radiusDp = 10f
            )
            binding.tvRoomBadge.setTextColor(
                if (isUnassigned) palette.monitorAccent else palette.textSecondary
            )

            binding.cardRoot.setOnClickListener { onDeviceClick(device) }
            binding.cardRoot.setOnLongClickListener {
                if (isEditMode) {
                    onStartDrag(this)
                } else {
                    onDeviceLongClick(device)
                }
                true
            }
            binding.tvRoomBadge.setOnClickListener { onRoomBadgeClick(device) }
        }
    }
}
