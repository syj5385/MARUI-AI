package com.home.edjooyyjunmarui.assistant

import android.app.AlertDialog
import android.graphics.Typeface
import android.view.View
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.lifecycle.lifecycleScope
import com.home.edjooyyjunmarui.ai.AiGatewayClient
import com.home.edjooyyjunmarui.ui.theme.MaruiPalette
import com.home.edjooyyjunmarui.ui.theme.dp
import com.home.edjooyyjunmarui.ui.theme.roundedBox
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import org.json.JSONObject

internal class DevelopmentModels(
    private val host: AssistantActivity,
    private val box: LinearLayout,
    private val client: AiGatewayClient,
    private val palette: MaruiPalette
) {
    private var generation = 0
    private var saving = false

    fun clear() {
        generation++
        saving = false
        box.removeAllViews()
        box.visibility = View.GONE
    }

    fun load(url: String, key: String) {
        clear()
        val request = generation
        host.lifecycleScope.launch {
            try {
                val state = client.developmentModels(url, key)
                if (request == generation) render(state, url, key, request)
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                // Older gateways have no development worker.
            }
        }
    }

    private fun render(state: JSONObject, url: String, key: String, request: Int) {
        val profiles = state.optJSONArray("profiles") ?: return
        val models = state.getJSONArray("models")
        val options = (0 until models.length()).associate { i ->
            val row = models.getJSONObject(i)
            val levels = row.getJSONArray("efforts")
            row.getString("id") to (0 until levels.length()).map { levels.getString(it) }
        }
        box.removeAllViews()
        box.visibility = View.VISIBLE
        box.background = host.roundedBox(palette.surface, palette.border, 1f, 18f)

        fun save(change: JSONObject) {
            if (saving || request != generation || !box.isAttachedToWindow) return
            saving = true
            host.lifecycleScope.launch {
                try {
                    val saved = client.developmentModels(url, key, change.put("revision", state.getString("revision")))
                    if (request == generation) {
                        render(saved, url, key, request)
                        Toast.makeText(host,"다음 실행부터 적용됩니다.",Toast.LENGTH_SHORT).show()
                    }
                } catch (e: CancellationException) {
                    throw e
                } catch (_: Exception) {
                    if (request == generation) {
                        Toast.makeText(host,"저장하지 못했습니다. 설정을 다시 불러옵니다.",Toast.LENGTH_SHORT).show()
                        load(url,key)
                    }
                } finally {
                    if (request == generation) saving = false
                }
            }
        }
        fun row(title: String, click: (() -> Unit)? = null) {
            val text = TextView(host).apply {
                text = title
                textSize = 14f
                setTextColor(if (click == null) palette.textPrimary else palette.assistantAccent)
                setPadding(0,host.dp(9f),0,host.dp(9f))
                if (click != null) {
                    minimumHeight = host.dp(44f)
                    isFocusable = true
                    setOnClickListener { if (!saving) click() }
                } else setTypeface(typeface, Typeface.BOLD)
            }
            box.addView(text, -1, -2)
        }
        fun choose(label: String, values: List<String>, selected: String, pick: (String) -> Unit) {
            AlertDialog.Builder(host).setTitle(label)
                .setSingleChoiceItems(values.toTypedArray(), values.indexOf(selected)) { dlg, i ->
                    dlg.dismiss()
                    if (values[i] != selected) pick(values[i])
                }.setNegativeButton("닫기",null).show()
        }
        row("개발 작업 모델")
        row("다음 시작·재개부터 적용합니다. 테스트는 수정 작업의 모델을 따릅니다.")
        for (i in 0 until profiles.length()) {
            val profile = profiles.getJSONObject(i)
            val label = profile.getString("label")
            val role = profile.getString("role")
            val model = profile.getString("model")
            val effort = profile.getString("effort")
            row(label)
            row("모델   $model") {
                choose("$label 모델",options.keys.toList(),model) { next ->
                    val levels = options.getValue(next)
                    save(JSONObject().put("role",role).put("model",next)
                        .put("effort",if (effort in levels) effort else levels.first()))
                }
            }
            options[model]?.let { levels ->
                row("추론 강도   $effort") {
                    choose("$label 추론 강도",levels,effort) { next ->
                        save(JSONObject().put("role",role).put("effort",next))
                    }
                }
            }
        }
        row("추천값 복원") { save(JSONObject().put("reset",true)) }
    }
}
