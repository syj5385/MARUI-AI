package com.home.edjooyyjunmarui.assistant

import android.annotation.SuppressLint
import android.content.Intent
import android.net.Uri
import android.webkit.JavascriptInterface
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import com.home.edjooyyjunmarui.ai.AiGatewayClient
import com.home.edjooyyjunmarui.data.AppPreferences
import com.home.edjooyyjunmarui.ui.theme.MaruiPalette
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import org.json.JSONObject

/** Only the packaged template runs here. Neither credentials nor a selectable URL enter the page. */
@SuppressLint("SetJavaScriptEnabled")
internal class DevelopmentCard(
    private val host: AssistantActivity,
    private val prefs: AppPreferences,
    private val path: String,
    palette: MaruiPalette
) : WebView(host) {
    private val client = AiGatewayClient()
    private var released = false
    private var verifiedPr = ""
    private var revision = 0
    private var lastReport = ""
    private var showReport: ((String) -> Unit)? = null

    fun bindReport(show: (String) -> Unit) {
        showReport = show
        show(lastReport)
    }

    init {
        require(PATH.matches(path))
        settings.apply {
            javaScriptEnabled = true
            blockNetworkLoads = true
            allowFileAccess = false
            allowContentAccess = false
        }
        setBackgroundColor(palette.surface)
        webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: android.webkit.WebResourceRequest) = true
        }
        addJavascriptInterface(object {
            @JavascriptInterface fun request(payload: String) {
                if (payload.length < 1024) post { dispatch(payload) }
            }
        }, "JobHost")
        fun color(value: Int) = "#%06x".format(value and 0xffffff)
        val bridge = """
            <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
            <style>:root{--marui-bg:${color(palette.background)};--marui-surface:${color(palette.surface)};
            --marui-text:${color(palette.textPrimary)};--marui-muted:${color(palette.textSecondary)};
            --marui-border:${color(palette.border)};--marui-accent:${color(palette.assistantAccent)};
            --marui-accentSoft:${color(palette.assistantAccentSoft)};--marui-danger:${color(palette.danger)};
            --marui-font:serif}</style>
            <script>
            let pending;
            function send(data){return new Promise((resolve,reject)=>{
              if(pending)return reject();
              pending={resolve,reject};JobHost.request(JSON.stringify(data))
            })}
            function receive(x){const p=pending;pending=null;if(x)p.resolve(x);else p.reject()}
            window.marui={loadState:()=>send({action:"load"}),saveState:send}
            </script>
        """.trimIndent()
        val page = context.assets.open("development.html").bufferedReader().use { it.readText() }
        loadDataWithBaseURL("https://development.invalid/", page.replace("<!--BRIDGE-->",bridge),"text/html","UTF-8",null)
    }

    fun applyPalette(p: MaruiPalette) {
        val tokens = mapOf("bg" to p.background, "surface" to p.surface, "text" to p.textPrimary,
            "muted" to p.textSecondary, "border" to p.border, "accent" to p.assistantAccent,
            "accentSoft" to p.assistantAccentSoft, "danger" to p.danger)
        setBackgroundColor(p.surface)
        evaluateJavascript(tokens.entries.joinToString(";") { (key, value) ->
            val color = "#%06x".format(value and 0xffffff)
            "document.documentElement.style.setProperty('--marui-$key','$color')"
        }, null)
    }

    private fun dispatch(payload: String) {
        if (released) return
        host.lifecycleScope.launch {
            val result = try {
                val data = JSONObject(payload)
                val action = data.getString("action")
                val sid = requireNotNull(prefs.getAiSessionId(AppPreferences.AI_CHANNEL_ASSISTANT))
                require(path.startsWith("/v1/sessions/$sid/"))
                if (action == "open_pr") {
                    require(host.lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED))
                    require(verifiedPr == data.getString("url") && PR.matches(verifiedPr))
                    host.startActivity(Intent(Intent.ACTION_VIEW,Uri.parse(verifiedPr)))
                    "true"
                } else {
                    require(action == "load" || action == "cancel")
                    if (action == "cancel") require(host.lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED))
                    val body = if (action == "cancel") JSONObject().put("revision",revision).put("state",data) else null
                    val reply = client.developmentState(prefs.getAiGatewayUrl(),requireNotNull(prefs.getAiGatewayKey()),path,body)
                    revision = reply.getInt("revision")
                    if (body == null) {
                        val state = reply.getJSONObject("state")
                        verifiedPr = state.optJSONObject("result")?.optString("url").orEmpty()
                        val result = state.optJSONObject("result")
                        val report = state.optString("report").ifBlank {
                            result?.takeIf { it.optBoolean("reported_in_chat") }?.optString("summary").orEmpty()
                        }
                        if (!released && lastReport != report) {
                            lastReport = report
                            showReport?.invoke(lastReport)
                        }
                        state.toString()
                    } else "true"
                }
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) { "null" }
            if (!released) evaluateJavascript("receive($result)",null)
        }
    }

    fun release() {
        released = true
        showReport = null
        removeJavascriptInterface("JobHost")
        destroy()
    }

    companion object {
        val PATH = Regex("/v1/sessions/sess_[a-f0-9]{32}/turns/turn_[a-f0-9]{32}/artifacts/1000000000")
        val PR = Regex("https://github[.]com/[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+/pull/[0-9]+")
    }
}
