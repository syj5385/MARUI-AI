package com.home.edjooyyjunmarui.routine

import android.app.AlertDialog
import android.app.DatePickerDialog
import android.app.TimePickerDialog
import android.content.Context
import android.widget.*
import com.home.edjooyyjunmarui.schedule.DeviceSchedule
import com.home.edjooyyjunmarui.schedule.ScheduleManager
import com.home.edjooyyjunmarui.ui.theme.dp
import java.time.*

internal fun DeviceSchedule.nextTime(): Long? =
    if (enabled) ScheduleManager.computeNextTriggerMillis(this) else null

internal fun editTime(context: Context, routine: SmartRoutine, old: DeviceSchedule?, save: (DeviceSchedule) -> Unit) {
    val base = old ?: DeviceSchedule.forRoutine(routine, 8, 0, emptySet())
    val zone = ZoneId.systemDefault()
    var time = LocalTime.of(base.hour, base.minute)
    var date = base.oneShotEpochMillis?.let { Instant.ofEpochMilli(it).atZone(zone).toLocalDate() }
        ?: LocalDate.now().plusDays(if (time <= LocalTime.now()) 1L else 0L)
    val days = base.repeatDays.toMutableSet()
    val box = LinearLayout(context).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(context.dp(16f), 0, context.dp(16f), 0)
    }
    fun button() = Button(context).also { box.addView(it) }
    val clock = button()
    val repeat = button()
    val calendar = button()
    val relative = EditText(context).apply {
        hint = "지금부터 몇 분 뒤 (선택)"
        inputType = android.text.InputType.TYPE_CLASS_NUMBER
        box.addView(this)
    }
    val enabled = CheckBox(context).apply {
        text = "자동 실행 켜기"
        isChecked = base.enabled
        box.addView(this)
    }
    fun render() {
        clock.text = "실행 시각  " + time.toString()
        repeat.text = "반복  " + base.copy(repeatDays = days, oneShotEpochMillis = null).formatRepeatKorean()
        calendar.text = "실행 날짜  " + date.toString()
        calendar.visibility = if (days.isEmpty()) 0 else 8
        relative.visibility = calendar.visibility
    }
    clock.setOnClickListener {
        TimePickerDialog(context, { _,h,m -> time = LocalTime.of(h,m); relative.text.clear(); render() },
            time.hour, time.minute, true).show()
    }
    calendar.setOnClickListener {
        DatePickerDialog(context, { _,y,m,d -> date = LocalDate.of(y,m+1,d); relative.text.clear(); render() },
            date.year,date.monthValue-1,date.dayOfMonth).show()
    }
    repeat.setOnClickListener {
        AlertDialog.Builder(context).setTitle("반복 설정")
            .setItems(arrayOf("1회","매일","평일","주말","요일 선택")) { _,i ->
                if (i == 4) {
                    val selected = BooleanArray(7) { it + 1 in days }
                    AlertDialog.Builder(context).setMultiChoiceItems(arrayOf("월","화","수","목","금","토","일"), selected)
                        { _,index,on -> selected[index] = on }
                        .setPositiveButton("확인") { _,_ ->
                            days.clear()
                            selected.forEachIndexed { index,on -> if (on) days.add(index+1) }
                            render()
                        }.setNegativeButton("취소",null).show()
                } else {
                    days.clear()
                    days.addAll(listOf(IntRange.EMPTY,1..7,1..5,6..7)[i])
                    render()
                }
            }.show()
    }
    render()
    val dialog = AlertDialog.Builder(context).setTitle("자동 실행 시각")
        .setView(ScrollView(context).apply { addView(box) })
        .setPositiveButton("적용",null).setNegativeButton("취소",null).show()
    dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
        val delay = if (days.isEmpty()) relative.text.toString() else ""
        val target = when {
            delay.isBlank() -> date.atTime(time).atZone(zone)
            delay.toIntOrNull()?.let { it > 0 } == true -> ZonedDateTime.now().plusMinutes(delay.toLong())
            else -> { relative.error = "1분 이상 입력해 주세요."; return@setOnClickListener }
        }
        val epoch = if (days.isEmpty()) target.toInstant().toEpochMilli() else null
        if (enabled.isChecked && epoch != null && epoch <= System.currentTimeMillis()) {
            Toast.makeText(context,"미래 날짜와 시각을 선택해 주세요.",Toast.LENGTH_SHORT).show()
            return@setOnClickListener
        }
        save(base.copy(hour = target.hour, minute = target.minute, repeatDays = days.toSet(),
            oneShotEpochMillis = epoch, enabled = enabled.isChecked,
            skippedDates = if (days == base.repeatDays) base.skippedDates else emptySet()))
        dialog.dismiss()
    }
}
