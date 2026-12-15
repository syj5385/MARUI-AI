// Requires OkHttp 4.x. Run off the main thread with a CA trusted by the app.
// baseUrl must be reachable from the device and match the certificate hostname.
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.util.concurrent.TimeUnit

class GatewayClient(private val baseUrl: String, private val key: String) {
    private val http = OkHttpClient.Builder()
        .readTimeout(330, TimeUnit.SECONDS)
        .build()

    fun models(): JSONObject {
        val request = Request.Builder().url("$baseUrl/v1/models")
            .header("Authorization", "Bearer $key").build()
        return http.newCall(request).execute().use {
            check(it.isSuccessful) { "HTTP ${it.code}" }
            JSONObject(it.body!!.string())
        }
    }

    private fun post(path: String, body: JSONObject): Request =
        Request.Builder().url(baseUrl + path)
            .header("Authorization", "Bearer $key")
            .post(body.toString().toRequestBody("application/json".toMediaType())).build()

    fun createSession(name: String): String =
        http.newCall(post("/v1/sessions", JSONObject().put("name", name))).execute().use {
            check(it.isSuccessful) { "HTTP ${it.code}" }
            JSONObject(it.body!!.string()).getString("session_id")
        }

    fun chat(sessionId: String, message: String, onEvent: (String) -> Unit) {
        val body = JSONObject().put("message", message).put("stream", true)
        http.newCall(post("/v1/sessions/$sessionId/chat", body)).execute().use { response ->
            check(response.isSuccessful) { "HTTP ${response.code}" }
            val source = response.body!!.source()
            val frame = StringBuilder()
            while (true) {
                val line = source.readUtf8Line() ?: break
                if (line.isEmpty()) {
                    if (frame.isNotEmpty()) onEvent(frame.toString())
                    frame.clear()
                } else {
                    frame.appendLine(line)
                }
            }
        }
    }
}
