package com.home.edjooyyjunmarui.routine

import android.app.Dialog
import com.home.edjooyyjunmarui.schedule.DeviceSchedule
import android.app.AlertDialog
import android.widget.CheckBox
import com.home.edjooyyjunmarui.smarthome.data.DeviceCategory
import android.content.Context
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.GradientDrawable
import android.text.TextUtils
import android.view.Gravity
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.view.Window
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import com.home.edjooyyjunmarui.data.AppPreferences
import com.home.edjooyyjunmarui.databinding.DialogRoutineListBinding
import com.home.edjooyyjunmarui.databinding.FieldRoutineStartDelayBinding
import com.home.edjooyyjunmarui.smarthome.data.DeviceControlState
import com.home.edjooyyjunmarui.smarthome.data.ProviderType
import com.home.edjooyyjunmarui.smarthome.data.SmartHomeDevice
import com.home.edjooyyjunmarui.smarthome.data.SmartHomeRepository
import com.home.edjooyyjunmarui.smarthome.data.SmartThingsProvider
import com.home.edjooyyjunmarui.ui.theme.MaruiPalette
import com.home.edjooyyjunmarui.ui.theme.circleBox
import com.home.edjooyyjunmarui.ui.theme.dp
import com.home.edjooyyjunmarui.ui.theme.paletteFor
import com.home.edjooyyjunmarui.ui.theme.roundedBox
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch
import java.util.UUID

object RoutineListDialog {

    fun show(
        context: Context,
        layoutInflater: LayoutInflater,
        scope: CoroutineScope,
        prefs: AppPreferences,
        onRoutineExecuted: () -> Unit = {}
    ) {
        val dialog = Dialog(context)
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE)
        val dlg = DialogRoutineListBinding.inflate(layoutInflater)
        dialog.setContentView(dlg.root)
        dialog.window?.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        dialog.window?.setLayout(
            (context.resources.displayMetrics.widthPixels * 0.92f).toInt(),
            ViewGroup.LayoutParams.WRAP_CONTENT
        )

        val p = paletteFor(prefs.getThemeId())
        dlg.dialogRoot.background = context.roundedBox(p.background, p.border, 1f, 26f)
        dlg.tvRoutineListTitle.setTextColor(p.textPrimary)
        dlg.tvRoutineListSub.setTextColor(p.textSecondary)
        dlg.btnCloseRoutineList.background = context.circleBox(p.surface, p.border, 1f)
        dlg.ivCloseRoutineList.setColorFilter(p.textPrimary)
        dlg.btnAddRoutine.background = context.roundedBox(p.smartHomeAccent, radiusDp = 14f)
        dlg.btnAddRoutine.setTextColor(p.chipSelectedText)
        dlg.tvRoutineEmpty.setTextColor(p.textSecondary)

        val runningIds = mutableSetOf<String>()

        var filter = 0
        fun renderList() {
            val plans = RoutineStore.plans(context)
            val routines = plans.filter {
                when(filter) {
                    1 -> it.routine.manual
                    2 -> it.times.isNotEmpty()
                    else -> true
                }
            }.map { it.routine }
            dlg.routineFilters.removeAllViews()
            listOf("전체", "수동", "자동", "기록").forEachIndexed { index, label ->
                dlg.routineFilters.addView(TextView(context).apply {
                    text = label
                    gravity = Gravity.CENTER
                    setTextColor(if (filter == index) p.chipSelectedText else p.textSecondary)
                    if (filter == index) background = context.roundedBox(p.smartHomeAccent, radiusDp = 12f)
                    layoutParams = LinearLayout.LayoutParams(0, context.dp(42f), 1f)
                    setOnClickListener {
                        if (index == 3) RoutineHistory.show(context)
                        else { filter = index; renderList() }
                    }
                })
            }
            dlg.tvRoutineEmpty.text = "표시할 루틴이 없습니다."

            dlg.layoutRoutineItems.removeAllViews()
            if (routines.isEmpty()) {
                dlg.tvRoutineEmpty.visibility = View.VISIBLE
                dlg.scrollRoutineList.visibility = View.GONE
                return
            }
            dlg.tvRoutineEmpty.visibility = View.GONE
            dlg.scrollRoutineList.visibility = View.VISIBLE

            routines.forEachIndexed { idx, routine ->
                val plan = plans.first { it.routine.id == routine.id }
                val isRunning = routine.id in runningIds
                val card = LinearLayout(context).apply {
                    orientation = LinearLayout.VERTICAL
                    setPadding(context.dp(14f), context.dp(14f), context.dp(14f), context.dp(14f))
                    background = context.roundedBox(p.surface, p.border, 1f, 16f)
                    layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.MATCH_PARENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT
                    ).apply {
                        if (idx > 0) topMargin = context.dp(10f)
                    }
                }

                // Top row: Name + One-Touch Run button
                val topRow = LinearLayout(context).apply {
                    orientation = LinearLayout.HORIZONTAL
                    gravity = Gravity.CENTER_VERTICAL
                    layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.MATCH_PARENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT
                    )
                }

                val nameCol = LinearLayout(context).apply {
                    orientation = LinearLayout.VERTICAL
                    layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
                }
                val tvName = TextView(context).apply {
                    text = routine.name
                    textSize = 17f
                    setTypeface(typeface, Typeface.BOLD)
                    setTextColor(p.textPrimary)
                }
                val tvSummary = TextView(context).apply {
                    text = routine.summaryKorean()
                    textSize = 12f
                    maxLines = 2
                    ellipsize = TextUtils.TruncateAt.END
                    setTextColor(p.textSecondary)
                    layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.MATCH_PARENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT
                    ).apply {
                        topMargin = context.dp(3f)
                    }
                }
                nameCol.addView(tvName)
                nameCol.addView(tvSummary)
                val scheduledAt = routine.pendingStartMillis
                nameCol.addView(TextView(context).apply {
                    text = if (scheduledAt == null) {
                        if (routine.manual) "수동 · " + routine.startDelayLabel() else if (plan.times.isEmpty()) "실행 방법 없음" else "자동 전용"
                    } else {
                        "${formatRoutineStartTime(scheduledAt)} 시작 예정"
                    }
                    textSize = 12f
                    setTextColor(p.textSecondary)
                    setPadding(0, context.dp(3f), 0, 0)
                })

                val btnRun = TextView(context).apply {
                    text = when {
                        isRunning -> "실행 중..."
                        scheduledAt != null -> "지연 취소"
                        routine.startDelayMinutes > 0 -> "▶ 지연 시작"
                        else -> "▶ 실행"
                    }
                    textSize = 13f
                    setTypeface(typeface, Typeface.BOLD)
                    setTextColor(if (isRunning) p.textSecondary else p.chipSelectedText)
                    setPadding(context.dp(16f), context.dp(9f), context.dp(16f), context.dp(9f))
                    background = context.roundedBox(
                        fillColor = if (isRunning) p.surfaceVariant else p.smartHomeAccent,
                        strokeColor = if (isRunning) p.border else null,
                        strokeWidthDp = 1f,
                        radiusDp = 12f
                    )
                    layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.WRAP_CONTENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT
                    ).apply {
                        marginStart = context.dp(10f)
                    }
                    isEnabled = !isRunning
                    setOnClickListener {
                        if (routine.id in runningIds) return@setOnClickListener
                        if (scheduledAt != null) {
                            RoutineStartScheduler.cancelStart(context, routine.id, scheduledAt)
                            return@setOnClickListener
                        }
                        runningIds.add(routine.id)
                        renderList()
                        scope.launch {
                            val summary = RoutineExecutor.runRoutine(context, prefs, routine)
                            runningIds.remove(routine.id)
                            renderList()
                            val startAt = summary.scheduledStartMillis
                            if (startAt == null) onRoutineExecuted()
                            val msg = when {
                                startAt != null -> "'${summary.routineName}' ${formatRoutineStartTime(startAt)} 시작 예정"
                                summary.failCount == 0 -> "'${summary.routineName}' 실행 완료 (${summary.successCount}개 기기)"
                                else -> "'${summary.routineName}' 일부 실패 (성공 ${summary.successCount}, 실패 ${summary.failCount})"
                            }
                            Toast.makeText(context, msg, Toast.LENGTH_SHORT).show()
                        }
                    }
                }

                topRow.addView(nameCol)
                if (routine.manual) topRow.addView(btnRun)
                if (plan.times.isNotEmpty()) {
                    val next = plan.times.mapNotNull { it.nextTime() }.minOrNull()
                    nameCol.addView(TextView(context).apply {
                        text = plan.times.joinToString("\n") {
                            it.formatRepeatKorean() + " " + it.formatTimeKorean() +
                                (if (!it.enabled) " · 꺼짐" else "")
                        } + (next?.let { "\n다음 실행  " + formatRoutineStartTime(it) } ?: "")
                        textSize = 12f
                        setTextColor(p.smartHomeAccent)
                    })
                }

                // Bottom row: Edit / Delete
                val bottomRow = LinearLayout(context).apply {
                    orientation = LinearLayout.HORIZONTAL
                    gravity = Gravity.END
                    layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.MATCH_PARENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT
                    ).apply {
                        topMargin = context.dp(10f)
                    }
                }

                val btnEdit = TextView(context).apply {
                    text = "편집"
                    textSize = 12f
                    setTypeface(typeface, Typeface.BOLD)
                    setTextColor(p.textPrimary)
                    setPadding(context.dp(12f), context.dp(5f), context.dp(12f), context.dp(5f))
                    background = context.roundedBox(p.surfaceVariant, p.border, 1f, 10f)
                    setOnClickListener {
                        showRoutineEditorDialog(context, scope, prefs, routine, p)
                    }
                }

                val btnDelete = TextView(context).apply {
                    text = "삭제"
                    textSize = 12f
                    setTypeface(typeface, Typeface.BOLD)
                    setTextColor(p.danger)
                    setPadding(context.dp(12f), context.dp(5f), context.dp(12f), context.dp(5f))
                    background = context.roundedBox(p.surfaceVariant, p.border, 1f, 10f)
                    layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.WRAP_CONTENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT
                    ).apply {
                        marginStart = context.dp(8f)
                    }
                    setOnClickListener {
                        AlertDialog.Builder(context).setTitle("루틴 삭제")
                            .setMessage("‘${routine.name}’ 루틴과 연결된 실행 시각을 모두 삭제할까요?")
                            .setNegativeButton("취소", null).setPositiveButton("삭제") { _,_ ->
                                runCatching { RoutineStore.save(context, plan, null) }.onFailure {
                                    Toast.makeText(context,it.message,Toast.LENGTH_LONG).show()
                                }
                            }.show()
                    }
                }

                if (plan.times.isNotEmpty()) {
                    val enabled = plan.times.any { it.enabled }
                    bottomRow.addView(TextView(context).apply {
                        text = if (enabled) "자동 중지" else "자동 재개"
                        setTextColor(p.smartHomeAccent)
                        setPadding(context.dp(8f),context.dp(6f),context.dp(12f),context.dp(6f))
                        setOnClickListener {
                            val times = plan.times.map {
                                if (!enabled && !it.isRepeating && (it.oneShotEpochMillis ?: 0L) <= System.currentTimeMillis()) it
                                else it.copy(enabled = !enabled)
                            }
                            if (times == plan.times) {
                                Toast.makeText(context, "편집에서 새 실행 날짜를 선택해 주세요.", Toast.LENGTH_LONG).show()
                                return@setOnClickListener
                            }
                            runCatching { RoutineStore.save(context, plan, plan.copy(times = times)) }.onFailure {
                                Toast.makeText(context,it.message,Toast.LENGTH_LONG).show()
                            }
                        }
                    })
                }
                bottomRow.addView(btnEdit)
                bottomRow.addView(btnDelete)

                card.addView(topRow)
                card.addView(bottomRow)
                dlg.layoutRoutineItems.addView(card)
            }
        }

        dlg.btnCloseRoutineList.setOnClickListener { dialog.dismiss() }
        dlg.btnAddRoutine.setOnClickListener {
            showRoutineEditorDialog(context, scope, prefs, null, p)
        }

        val stopObserving = prefs.observeRoutines { renderList() }
        val stopTimes = prefs.observeSchedules { renderList() }
        dialog.setOnDismissListener { stopObserving(); stopTimes() }
        renderList()
        dialog.show()
    }

    private fun showRoutineEditorDialog(
        context: Context,
        scope: CoroutineScope,
        prefs: AppPreferences,
        existing: SmartRoutine?,
        p: MaruiPalette
    ) {
        val editor = Dialog(context)
        editor.requestWindowFeature(Window.FEATURE_NO_TITLE)
        val stProvider = SmartThingsProvider()
        val repository = SmartHomeRepository(prefs, stProvider)
        val previous = RoutineStore.plans(context).find { it.routine.id == existing?.id }
        if (existing != previous?.routine) return
        val draft = existing ?: SmartRoutine(UUID.randomUUID().toString(), "", emptyList())
        val times = previous?.times.orEmpty().toMutableList()
        val actions = (existing?.actions ?: emptyList()).toMutableList()

        val root = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(context.dp(22f), context.dp(22f), context.dp(22f), context.dp(22f))
            background = context.roundedBox(p.background, p.border, 1f, 26f)
        }

        val tvTitle = TextView(context).apply {
            text = if (existing == null) "새 루틴 만들기" else "루틴 편집"
            textSize = 20f
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(p.textPrimary)
        }
        val etName = EditText(context).apply {
            hint = "루틴 이름 (예: 외출 모드, 취침 모드, 환기 타임)"
            setText(existing?.name.orEmpty())
            textSize = 14f
            isSingleLine = true
            setTextColor(p.textPrimary)
            setHintTextColor(p.textMuted)
            setPadding(context.dp(14f), context.dp(10f), context.dp(14f), context.dp(10f))
            background = context.roundedBox(p.surfaceVariant, p.border, 1f, 12f)
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                context.dp(46f)
            ).apply {
                topMargin = context.dp(12f)
            }
        }

        val delayField = FieldRoutineStartDelayBinding.inflate(LayoutInflater.from(context), root, false)
        delayField.tvRoutineStartDelay.setTextColor(p.textPrimary)
        val etStartDelay = delayField.etRoutineStartDelay.apply {
            setText(existing?.startDelayMinutes?.takeIf { it > 0 }?.toString().orEmpty())
            setTextColor(p.textPrimary)
            setHintTextColor(p.textMuted)
            background = context.roundedBox(p.surfaceVariant, p.border, 1f, 12f)
        }

        val btnAddAction = TextView(context).apply {
            text = "+ 기기 동작 추가"
            textSize = 13f
            gravity = Gravity.CENTER
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(p.smartHomeAccent)
            background = context.roundedBox(p.surface, p.smartHomeAccent, 1.2f, 12f)
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                context.dp(42f)
            ).apply {
                topMargin = context.dp(12f)
            }
        }

        val actionsListLayout = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
        }
        val manual = CheckBox(context).apply {
            text = "직접 실행 허용"
            isChecked = draft.manual
            setTextColor(p.textPrimary)
            delayField.root.visibility = if (isChecked) View.VISIBLE else View.GONE
            setOnCheckedChangeListener { _, checked -> delayField.root.visibility = if (checked) View.VISIBLE else View.GONE }
        }
        val timeRows = LinearLayout(context).apply { orientation = LinearLayout.VERTICAL }
        fun renderTimes() {
            timeRows.removeAllViews()
            times.forEachIndexed { index, time ->
                val row = LinearLayout(context).apply { gravity = Gravity.CENTER_VERTICAL }
                row.addView(CheckBox(context).apply {
                    isChecked = time.enabled
                    contentDescription = "자동 실행"
                    setOnCheckedChangeListener { _,on -> times[index] = times[index].copy(enabled = on) }
                })
                row.addView(TextView(context).apply {
                    text = time.formatRepeatKorean() + " " + time.formatTimeKorean() + "  ›" +
                        (if (time.skippedDates.isEmpty()) "" else "\n제외 " + time.skippedDates.sorted().joinToString())
                    setTextColor(p.textPrimary)
                    layoutParams = LinearLayout.LayoutParams(0, -2, 1f)
                    setOnClickListener {
                        editTime(context, draft, times[index]) { times[index] = it; renderTimes() }
                    }
                })
                row.addView(TextView(context).apply {
                    text = "삭제"
                    setTextColor(p.danger)
                    setPadding(12,22,12,22)
                    setOnClickListener { times.removeAt(index); renderTimes() }
                })
                timeRows.addView(row)
            }
        }
        val addTime = TextView(context).apply {
            text = "＋ 자동 실행 시각 추가"
            gravity = Gravity.CENTER
            setTextColor(p.smartHomeAccent)
            background = context.roundedBox(p.smartHomeAccentSoft, radiusDp = 12f)
            layoutParams = LinearLayout.LayoutParams(-1, context.dp(44f))
            setOnClickListener { editTime(context, draft, null) { times.add(it); renderTimes() } }
        }
        renderTimes()

        fun renderActions() {
            actionsListLayout.removeAllViews()
            if (actions.isEmpty()) {
                actionsListLayout.addView(TextView(context).apply {
                    text = "아직 추가된 기기 동작이 없습니다."
                    textSize = 13f
                    gravity = Gravity.CENTER
                    setTextColor(p.textMuted)
                    setPadding(0, context.dp(32f), 0, context.dp(32f))
                })
                return
            }
            actions.forEachIndexed { idx, act ->
                val row = LinearLayout(context).apply {
                    orientation = LinearLayout.HORIZONTAL
                    gravity = Gravity.CENTER_VERTICAL
                    setPadding(context.dp(12f), context.dp(10f), context.dp(12f), context.dp(10f))
                    background = context.roundedBox(p.surface, p.border, 1f, 12f)
                    layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.MATCH_PARENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT
                    ).apply {
                        if (idx > 0) topMargin = context.dp(8f)
                    }
                }
                val tvInfo = TextView(context).apply {
                    text = "${act.deviceName}  ·  ${act.formatActionKorean()}"
                    textSize = 13f
                    setTextColor(p.textPrimary)
                    layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
                }
                val btnDel = TextView(context).apply {
                    text = "삭제"
                    textSize = 12f
                    setTypeface(typeface, Typeface.BOLD)
                    setTextColor(p.danger)
                    setPadding(context.dp(10f), context.dp(4f), context.dp(10f), context.dp(4f))
                    setOnClickListener {
                        actions.removeAt(idx)
                        renderActions()
                    }
                }
                tvInfo.setOnClickListener {
                    val dev = SmartHomeDevice(act.deviceId, act.provider, act.deviceName, null, null, "",
                        DeviceCategory.OTHER, true, act.turnOn, componentId = act.componentId)
                    showActionOptionsDialog(context, scope, prefs, stProvider, dev, p, { edited ->
                        actions[idx] = edited.copy(actionId = act.actionId)
                        renderActions()
                    }, act)
                }
                if (idx > 0) row.addView(TextView(context).apply {
                    text = "↑ "
                    contentDescription = "위로 이동"
                    setTextColor(p.smartHomeAccent)
                    setPadding(12,16,12,16)
                    setOnClickListener { actions.add(idx-1, actions.removeAt(idx)); renderActions() }
                })
                row.addView(tvInfo)
                row.addView(btnDel)
                actionsListLayout.addView(row)
            }
        }

        btnAddAction.setOnClickListener {
            showActionBuilderDialog(context, scope, prefs, repository, stProvider, p) { newAct ->
                actions.add(newAct)
                renderActions()
            }
        }

        val btnRow = LinearLayout(context).apply {
            orientation = LinearLayout.HORIZONTAL
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            ).apply {
                topMargin = context.dp(14f)
            }
        }
        val btnCancel = TextView(context).apply {
            text = "취소"
            textSize = 14f
            gravity = Gravity.CENTER
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(p.textPrimary)
            background = context.roundedBox(p.surfaceVariant, p.border, 1f, 14f)
            layoutParams = LinearLayout.LayoutParams(0, context.dp(46f), 1f)
            setOnClickListener { editor.dismiss() }
        }
        val btnSave = TextView(context).apply {
            text = "루틴 저장"
            textSize = 14f
            gravity = Gravity.CENTER
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(p.chipSelectedText)
            background = context.roundedBox(p.smartHomeAccent, radiusDp = 14f)
            layoutParams = LinearLayout.LayoutParams(0, context.dp(46f), 2f).apply {
                marginStart = context.dp(10f)
            }
            setOnClickListener {
                val name = etName.text.toString().trim()
                if (name.isBlank()) {
                    Toast.makeText(context, "루틴 이름을 입력해주세요.", Toast.LENGTH_SHORT).show()
                    return@setOnClickListener
                }
                if (actions.isEmpty()) {
                    Toast.makeText(context, "기기 동작을 1개 이상 추가해주세요.", Toast.LENGTH_SHORT).show()
                    return@setOnClickListener
                }
                val delayText = etStartDelay.text.toString().trim()
                val startDelay = delayText.ifEmpty { "0" }.toIntOrNull()
                if (startDelay == null || startDelay !in 0..SmartRoutine.MAX_START_DELAY_MINUTES) {
                    etStartDelay.error = "0~${SmartRoutine.MAX_START_DELAY_MINUTES}분 사이로 입력해주세요."
                    etStartDelay.requestFocus()
                    return@setOnClickListener
                }
                val routine = SmartRoutine(
                    id = draft.id,
                    manual = manual.isChecked,
                    pendingStartMillis = draft.pendingStartMillis,
                    name = name,
                    actions = actions.toList(),
                    startDelayMinutes = startDelay
                )
                if (!routine.manual && times.isEmpty() && existing == null) {
                    Toast.makeText(context, "직접 실행 또는 실행 시각을 설정해 주세요.", Toast.LENGTH_SHORT).show()
                    return@setOnClickListener
                }
                try {
                    RoutineStore.save(context, previous, RoutinePlan(routine, times))
                } catch (error: Exception) {
                    Toast.makeText(context,error.message,Toast.LENGTH_LONG).show()
                    return@setOnClickListener
                }
                editor.dismiss()
            }
        }
        btnRow.addView(btnCancel)
        btnRow.addView(btnSave)

        root.addView(tvTitle)
        val fields = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            addView(etName)
            addView(manual)
            addView(delayField.root)
            addView(timeRows)
            addView(addTime)
            addView(btnAddAction)
            addView(actionsListLayout)
        }
        root.addView(ScrollView(context).apply {
            addView(fields)
            layoutParams = LinearLayout.LayoutParams(-1,0,1f)
        })
        root.addView(btnRow)

        editor.setContentView(root)
        editor.window?.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        editor.window?.setLayout(
            (context.resources.displayMetrics.widthPixels * 0.92f).toInt(),
            (context.resources.displayMetrics.heightPixels * 0.85f).toInt()
        )
        renderActions()
        editor.show()
    }

    private fun showActionBuilderDialog(
        context: Context,
        scope: CoroutineScope,
        prefs: AppPreferences,
        repository: SmartHomeRepository,
        stProvider: SmartThingsProvider,
        p: MaruiPalette,
        onActionCreated: (RoutineAction) -> Unit
    ) {
        val picker = Dialog(context)
        picker.requestWindowFeature(Window.FEATURE_NO_TITLE)
        val root = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(context.dp(20f), context.dp(20f), context.dp(20f), context.dp(20f))
            background = context.roundedBox(p.background, p.border, 1f, 24f)
        }
        val title = TextView(context).apply {
            text = "추가할 기기 선택"
            textSize = 18f
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(p.textPrimary)
        }
        val statusTv = TextView(context).apply {
            text = "기기 목록을 불러오는 중..."
            textSize = 13f
            setTextColor(p.textSecondary)
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            ).apply {
                topMargin = context.dp(10f)
            }
        }
        val listLayout = LinearLayout(context).apply { orientation = LinearLayout.VERTICAL }
        val scroll = ScrollView(context).apply {
            isVerticalScrollBarEnabled = false
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                context.dp(320f)
            ).apply {
                topMargin = context.dp(10f)
            }
            addView(listLayout)
        }

        root.addView(title)
        root.addView(statusTv)
        root.addView(scroll)
        picker.setContentView(root)
        picker.window?.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        picker.window?.setLayout(
            (context.resources.displayMetrics.widthPixels * 0.88f).toInt(),
            ViewGroup.LayoutParams.WRAP_CONTENT
        )
        picker.show()

        scope.launch {
            val isDemo = prefs.isDemoMode()
            val hasToken = !prefs.getSmartThingsToken().isNullOrBlank() || !prefs.getLgThinQToken().isNullOrBlank()
            val res = runCatching {
                val all = if (isDemo && !hasToken) repository.demoDevices() else repository.fetchAllDevices()
                all.filter { it.supportsSwitch }
            }
            res.onSuccess { devices ->
                if (devices.isEmpty()) {
                    statusTv.text = "제어 가능한 기기가 없습니다."
                    return@onSuccess
                }
                statusTv.visibility = View.GONE
                listLayout.removeAllViews()
                devices.forEachIndexed { idx, dev ->
                    val row = LinearLayout(context).apply {
                        orientation = LinearLayout.VERTICAL
                        setPadding(context.dp(14f), context.dp(11f), context.dp(14f), context.dp(11f))
                        background = context.roundedBox(p.surface, p.border, 1f, 12f)
                        layoutParams = LinearLayout.LayoutParams(
                            LinearLayout.LayoutParams.MATCH_PARENT,
                            LinearLayout.LayoutParams.WRAP_CONTENT
                        ).apply {
                            if (idx > 0) topMargin = context.dp(8f)
                        }
                        setOnClickListener {
                            picker.dismiss()
                            showActionOptionsDialog(context, scope, prefs, stProvider, dev, p, onActionCreated)
                        }
                    }
                    row.addView(TextView(context).apply {
                        text = dev.name
                        textSize = 14f
                        setTypeface(typeface, Typeface.BOLD)
                        setTextColor(p.textPrimary)
                    })
                    row.addView(TextView(context).apply {
                        text = "${dev.roomName} · ${dev.provider.displayName}"
                        textSize = 12f
                        setTextColor(p.textSecondary)
                    })
                    listLayout.addView(row)
                }
            }.onFailure { err ->
                statusTv.text = err.message ?: "기기 목록을 불러오지 못했습니다."
            }
        }
    }

    private fun showActionOptionsDialog(
        context: Context,
        scope: CoroutineScope,
        prefs: AppPreferences,
        stProvider: SmartThingsProvider,
        device: SmartHomeDevice,
        p: MaruiPalette,
        onActionCreated: (RoutineAction) -> Unit,
        initial: RoutineAction? = null
    ) {
        val dlg = Dialog(context)
        dlg.requestWindowFeature(Window.FEATURE_NO_TITLE)

        var turnOn = initial?.turnOn ?: true
        var selectedMode: String? = initial?.modeValue
        var selectedFan: String? = initial?.fanValue
        var selectedTemp: Int? = initial?.setpointC
        var durationMinutes: Int? = initial?.durationMinutes
        var condStartHour: Int? = initial?.conditionStartHour
        var condEndHour: Int? = initial?.conditionEndHour
        var ctrlState: DeviceControlState? = null

        val root = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(context.dp(20f), context.dp(20f), context.dp(20f), context.dp(20f))
            background = context.roundedBox(p.background, p.border, 1f, 24f)
        }
        val tvTitle = TextView(context).apply {
            text = "${device.name} 동작 설정"
            textSize = 18f
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(p.textPrimary)
        }
        val powerRow = LinearLayout(context).apply {
            orientation = LinearLayout.HORIZONTAL
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            ).apply {
                topMargin = context.dp(14f)
            }
        }
        val detailsContainer = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            ).apply {
                topMargin = context.dp(12f)
            }
        }

        fun renderDetails() {
            detailsContainer.removeAllViews()

            // Time condition selector (available for BOTH turn ON and turn OFF!)
            detailsContainer.addView(TextView(context).apply {
                text = "실행 시간 조건"
                textSize = 12f
                setTypeface(typeface, Typeface.BOLD)
                setTextColor(p.textSecondary)
            })
            val condBox = LinearLayout(context).apply {
                orientation = LinearLayout.VERTICAL
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                ).apply { topMargin = context.dp(6f) }
            }
            val curCondKey = when {
                condStartHour == null || condEndHour == null -> "always"
                condStartHour == 18 && condEndHour == 6 -> "night"
                condStartHour == 6 && condEndHour == 18 -> "day"
                else -> "custom"
            }
            val condPresets = listOf(
                "always" to "항상",
                "night" to "야간 18~06시",
                "day" to "주간 06~18시",
                "custom" to "직접 지정"
            )
            populateMiniTable(context, condBox, condPresets, curCondKey, p) { chosen ->
                when (chosen) {
                    "always" -> { condStartHour = null; condEndHour = null }
                    "night" -> { condStartHour = 18; condEndHour = 6 }
                    "day" -> { condStartHour = 6; condEndHour = 18 }
                    "custom" -> {
                        if (condStartHour == null || condEndHour == null) {
                            condStartHour = 18
                            condEndHour = 6
                        }
                    }
                }
                renderDetails()
            }
            detailsContainer.addView(condBox)

            if (condStartHour != null && condEndHour != null) {
                val rangeRow = LinearLayout(context).apply {
                    orientation = LinearLayout.HORIZONTAL
                    gravity = Gravity.CENTER_VERTICAL
                    layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.MATCH_PARENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT
                    ).apply { topMargin = context.dp(8f) }
                }
                val btnStartMinus = TextView(context).apply {
                    text = "-"
                    textSize = 16f
                    gravity = Gravity.CENTER
                    setTextColor(p.textPrimary)
                    background = context.roundedBox(p.surfaceVariant, p.border, 1f, 8f)
                    layoutParams = LinearLayout.LayoutParams(context.dp(34f), context.dp(34f))
                    setOnClickListener {
                        condStartHour = ((condStartHour ?: 18) + 23) % 24
                        renderDetails()
                    }
                }
                val tvStart = TextView(context).apply {
                    text = String.format(java.util.Locale.KOREA, "%02d시", condStartHour)
                    textSize = 13f
                    gravity = Gravity.CENTER
                    setTypeface(typeface, Typeface.BOLD)
                    setTextColor(p.textPrimary)
                    layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
                }
                val btnStartPlus = TextView(context).apply {
                    text = "+"
                    textSize = 16f
                    gravity = Gravity.CENTER
                    setTextColor(p.textPrimary)
                    background = context.roundedBox(p.surfaceVariant, p.border, 1f, 8f)
                    layoutParams = LinearLayout.LayoutParams(context.dp(34f), context.dp(34f))
                    setOnClickListener {
                        condStartHour = ((condStartHour ?: 18) + 1) % 24
                        renderDetails()
                    }
                }
                val tvTilde = TextView(context).apply {
                    text = " ~ "
                    textSize = 14f
                    setTextColor(p.textSecondary)
                }
                val btnEndMinus = TextView(context).apply {
                    text = "-"
                    textSize = 16f
                    gravity = Gravity.CENTER
                    setTextColor(p.textPrimary)
                    background = context.roundedBox(p.surfaceVariant, p.border, 1f, 8f)
                    layoutParams = LinearLayout.LayoutParams(context.dp(34f), context.dp(34f))
                    setOnClickListener {
                        condEndHour = ((condEndHour ?: 6) + 23) % 24
                        renderDetails()
                    }
                }
                val tvEnd = TextView(context).apply {
                    text = String.format(java.util.Locale.KOREA, "%02d시", condEndHour)
                    textSize = 13f
                    gravity = Gravity.CENTER
                    setTypeface(typeface, Typeface.BOLD)
                    setTextColor(p.textPrimary)
                    layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
                }
                val btnEndPlus = TextView(context).apply {
                    text = "+"
                    textSize = 16f
                    gravity = Gravity.CENTER
                    setTextColor(p.textPrimary)
                    background = context.roundedBox(p.surfaceVariant, p.border, 1f, 8f)
                    layoutParams = LinearLayout.LayoutParams(context.dp(34f), context.dp(34f))
                    setOnClickListener {
                        condEndHour = ((condEndHour ?: 6) + 1) % 24
                        renderDetails()
                    }
                }
                rangeRow.addView(btnStartMinus)
                rangeRow.addView(tvStart)
                rangeRow.addView(btnStartPlus)
                rangeRow.addView(tvTilde)
                rangeRow.addView(btnEndMinus)
                rangeRow.addView(tvEnd)
                rangeRow.addView(btnEndPlus)
                detailsContainer.addView(rangeRow)
            }

            if (!turnOn) return

            // Auto-off duration selector (available for any controllable device when turning ON)
            detailsContainer.addView(TextView(context).apply {
                text = "유지 시간 (자동 꺼짐)"
                textSize = 12f
                setTypeface(typeface, Typeface.BOLD)
                setTextColor(p.textSecondary)
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.WRAP_CONTENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                ).apply { topMargin = context.dp(10f) }
            })
            val durBox = LinearLayout(context).apply {
                orientation = LinearLayout.VERTICAL
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                ).apply { topMargin = context.dp(6f) }
            }
            val durPresets = listOf(
                "" to "계속 켜짐",
                "10" to "10분",
                "30" to "30분",
                "60" to "1시간",
                "120" to "2시간"
            )
            populateMiniTable(context, durBox, durPresets, durationMinutes?.toString() ?: "", p) { chosen ->
                durationMinutes = chosen.toIntOrNull()
                renderDetails()
            }
            detailsContainer.addView(durBox)

            val st = ctrlState ?: return

            if (st.supportedModes.isNotEmpty()) {
                detailsContainer.addView(TextView(context).apply {
                    text = "운전 모드"
                    textSize = 12f
                    setTypeface(typeface, Typeface.BOLD)
                    setTextColor(p.textSecondary)
                    layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.WRAP_CONTENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT
                    ).apply { topMargin = context.dp(10f) }
                })
                val box = LinearLayout(context).apply {
                    orientation = LinearLayout.VERTICAL
                    layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.MATCH_PARENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT
                    ).apply { topMargin = context.dp(6f) }
                }
                val opts = listOf("" to "이전 상태") + st.supportedModes.map { it to DeviceSchedule.localizeScheduleMode(it) }
                populateMiniTable(context, box, opts, selectedMode ?: "", p) { chosen ->
                    selectedMode = chosen.takeIf { it.isNotBlank() }
                    renderDetails()
                }
                detailsContainer.addView(box)
            }

            if (st.supportedFanModes.isNotEmpty()) {
                detailsContainer.addView(TextView(context).apply {
                    text = "바람 세기"
                    textSize = 12f
                    setTypeface(typeface, Typeface.BOLD)
                    setTextColor(p.textSecondary)
                    layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.WRAP_CONTENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT
                    ).apply { topMargin = context.dp(10f) }
                })
                val box = LinearLayout(context).apply {
                    orientation = LinearLayout.VERTICAL
                    layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.MATCH_PARENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT
                    ).apply { topMargin = context.dp(6f) }
                }
                val opts = listOf("" to "이전 상태") + st.supportedFanModes.map { it to DeviceSchedule.localizeScheduleFan(it) }
                populateMiniTable(context, box, opts, selectedFan ?: "", p) { chosen ->
                    selectedFan = chosen.takeIf { it.isNotBlank() }
                    renderDetails()
                }
                detailsContainer.addView(box)
            }

            if (st.supportsCoolingSetpoint || st.supportsHeatingSetpoint) {
                val tempRow = LinearLayout(context).apply {
                    orientation = LinearLayout.HORIZONTAL
                    gravity = Gravity.CENTER_VERTICAL
                    layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.MATCH_PARENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT
                    ).apply { topMargin = context.dp(10f) }
                }
                val label = TextView(context).apply {
                    text = if (selectedTemp != null) "희망 온도: ${selectedTemp}°C" else "희망 온도: 이전 상태"
                    textSize = 13f
                    setTypeface(typeface, Typeface.BOLD)
                    setTextColor(p.textPrimary)
                    layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
                }
                val btnMinus = TextView(context).apply {
                    text = "-"
                    textSize = 18f
                    gravity = Gravity.CENTER
                    setTextColor(p.textPrimary)
                    background = context.roundedBox(p.surfaceVariant, p.border, 1f, 10f)
                    layoutParams = LinearLayout.LayoutParams(context.dp(38f), context.dp(36f))
                    setOnClickListener {
                        val min = if (st.supportsCoolingSetpoint) st.coolingMin else st.heatingMin
                        selectedTemp = ((selectedTemp ?: st.coolingSetpoint ?: st.heatingSetpoint ?: 24) - 1).coerceAtLeast(min)
                        renderDetails()
                    }
                }
                val btnPlus = TextView(context).apply {
                    text = "+"
                    textSize = 18f
                    gravity = Gravity.CENTER
                    setTextColor(p.textPrimary)
                    background = context.roundedBox(p.surfaceVariant, p.border, 1f, 10f)
                    layoutParams = LinearLayout.LayoutParams(context.dp(38f), context.dp(36f)).apply {
                        marginStart = context.dp(6f)
                    }
                    setOnClickListener {
                        val max = if (st.supportsCoolingSetpoint) st.coolingMax else st.heatingMax
                        selectedTemp = ((selectedTemp ?: st.coolingSetpoint ?: st.heatingSetpoint ?: 24) + 1).coerceAtMost(max)
                        renderDetails()
                    }
                }
                tempRow.addView(label)
                tempRow.addView(btnMinus)
                tempRow.addView(btnPlus)
                detailsContainer.addView(tempRow)
            }
        }

        fun renderPower() {
            powerRow.removeAllViews()
            listOf(true to "전원 켜기", false to "전원 끄기").forEachIndexed { idx, (onVal, label) ->
                val active = turnOn == onVal
                powerRow.addView(TextView(context).apply {
                    text = label
                    textSize = 14f
                    gravity = Gravity.CENTER
                    setTypeface(typeface, if (active) Typeface.BOLD else Typeface.NORMAL)
                    setTextColor(if (active) p.chipSelectedText else p.textPrimary)
                    background = context.roundedBox(
                        fillColor = if (active) p.smartHomeAccent else p.surfaceVariant,
                        strokeColor = if (active) null else p.border,
                        strokeWidthDp = 1f,
                        radiusDp = 12f
                    )
                    layoutParams = LinearLayout.LayoutParams(0, context.dp(42f), 1f).apply {
                        if (idx > 0) marginStart = context.dp(8f)
                    }
                    setOnClickListener {
                        turnOn = onVal
                        renderPower()
                        renderDetails()
                    }
                })
            }
        }

        val btnConfirm = TextView(context).apply {
            text = "동작 추가"
            textSize = 14f
            gravity = Gravity.CENTER
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(p.chipSelectedText)
            background = context.roundedBox(p.smartHomeAccent, radiusDp = 14f)
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                context.dp(46f)
            ).apply {
                topMargin = context.dp(16f)
            }
            setOnClickListener {
                onActionCreated(
                    RoutineAction(
                        deviceId = device.id,
                        componentId = device.componentId,
                        provider = device.provider,
                        deviceName = device.name,
                        turnOn = turnOn,
                        restoreLastState = initial?.restoreLastState ?: true,
                        levelPercent = if (turnOn) initial?.levelPercent else null,
                        modeValue = if (turnOn) selectedMode else null,
                        fanValue = if (turnOn) selectedFan else null,
                        setpointC = if (turnOn) selectedTemp else null,
                        durationMinutes = if (turnOn) durationMinutes else null,
                        conditionStartHour = condStartHour,
                        conditionEndHour = condEndHour
                    )
                )
                dlg.dismiss()
            }
        }

        root.addView(tvTitle)
        root.addView(powerRow)
        root.addView(detailsContainer)
        root.addView(btnConfirm)

        dlg.setContentView(root)
        dlg.window?.setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        dlg.window?.setLayout(
            (context.resources.displayMetrics.widthPixels * 0.88f).toInt(),
            ViewGroup.LayoutParams.WRAP_CONTENT
        )
        renderPower()
        renderDetails()
        dlg.show()

        if (device.provider == ProviderType.SMARTTHINGS) {
            val isDemo = prefs.isDemoMode() || device.id.startsWith("demo-")
            val stToken = prefs.getSmartThingsToken()
            if (isDemo || !stToken.isNullOrBlank()) {
                scope.launch {
                    val res = runCatching {
                        if (isDemo) SmartThingsProvider.demoControlState(device.id, device.name)
                        else stProvider.fetchDeviceControlState(stToken!!, device.id, device.componentId, device.name)
                    }
                    res.onSuccess { st ->
                        ctrlState = st
                        renderDetails()
                    }
                }
            }
        }
    }

    private fun populateMiniTable(
        context: Context,
        container: LinearLayout,
        options: List<Pair<String, String>>,
        selectedValue: String,
        palette: MaruiPalette,
        onClick: (String) -> Unit
    ) {
        container.removeAllViews()
        if (options.isEmpty()) return

        val outerRadiusPx = context.dp(10f).toFloat()
        val strokePx = context.dp(1f).coerceAtLeast(1)
        container.background = context.roundedBox(palette.border, palette.border, 1f, 10f)
        container.setPadding(strokePx, strokePx, strokePx, strokePx)

        val rows = if (options.size <= 4) listOf(options) else options.chunked(3)
        val lastRowIndex = rows.lastIndex

        rows.forEachIndexed { rowIndex, rowItems ->
            if (rowIndex > 0) {
                container.addView(View(context).apply {
                    layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, strokePx)
                    setBackgroundColor(palette.border)
                })
            }
            val rowLayout = LinearLayout(context).apply {
                orientation = LinearLayout.HORIZONTAL
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                )
            }
            val lastColIndex = rowItems.lastIndex
            rowItems.forEachIndexed { colIndex, (value, label) ->
                if (colIndex > 0) {
                    rowLayout.addView(View(context).apply {
                        layoutParams = LinearLayout.LayoutParams(strokePx, LinearLayout.LayoutParams.MATCH_PARENT)
                        setBackgroundColor(palette.border)
                    })
                }
                val selected = value.equals(selectedValue, ignoreCase = true)
                val tl = if (rowIndex == 0 && colIndex == 0) outerRadiusPx else 0f
                val tr = if (rowIndex == 0 && colIndex == lastColIndex) outerRadiusPx else 0f
                val br = if (rowIndex == lastRowIndex && colIndex == lastColIndex) outerRadiusPx else 0f
                val bl = if (rowIndex == lastRowIndex && colIndex == 0) outerRadiusPx else 0f

                val cellBg = GradientDrawable().apply {
                    shape = GradientDrawable.RECTANGLE
                    cornerRadii = floatArrayOf(tl, tl, tr, tr, br, br, bl, bl)
                    setColor(if (selected) palette.smartHomeAccent else palette.surfaceVariant)
                }

                rowLayout.addView(TextView(context).apply {
                    text = label
                    textSize = 12f
                    gravity = Gravity.CENTER
                    maxLines = 1
                    ellipsize = TextUtils.TruncateAt.END
                    setTypeface(typeface, if (selected) Typeface.BOLD else Typeface.NORMAL)
                    setTextColor(if (selected) palette.chipSelectedText else palette.textPrimary)
                    background = cellBg
                    layoutParams = LinearLayout.LayoutParams(0, context.dp(36f), 1f)
                    setPadding(context.dp(4f), 0, context.dp(4f), 0)
                    setOnClickListener { onClick(value) }
                })
            }
            container.addView(rowLayout)
        }
    }
}
