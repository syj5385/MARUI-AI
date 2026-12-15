package com.home.edjooyyjunmarui.data

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.location.Geocoder
import android.location.Location
import android.location.LocationManager
import androidx.core.content.ContextCompat
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import java.net.URLEncoder
import java.util.Locale
import java.util.concurrent.TimeUnit
import kotlin.math.roundToInt

enum class WeatherConditionType {
    CLEAR,
    PARTLY_CLOUDY,
    CLOUDY,
    FOG,
    RAIN,
    SNOW,
    THUNDERSTORM
}

data class WeatherInfo(
    val temperatureC: Int,
    val maxTempC: Int,
    val minTempC: Int,
    val conditionText: String,
    val conditionType: WeatherConditionType,
    val locationName: String,
    val isLive: Boolean,
    val updatedAtMs: Long = System.currentTimeMillis()
)

object WeatherRepository {
    private val client = OkHttpClient.Builder()
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(12, TimeUnit.SECONDS)
        .build()

    @Volatile
    private var cachedWeather: WeatherInfo? = null

    private const val CACHE_TTL_MS = 10 * 60 * 1000L

    fun getCachedOrDefault(): WeatherInfo = cachedWeather ?: defaultWeather()

    fun invalidateCache() {
        cachedWeather = null
    }

    suspend fun searchLocations(query: String): List<SavedWeatherLocation> = withContext(Dispatchers.IO) {
        val trimmed = query.trim()
        if (trimmed.isBlank()) return@withContext emptyList()
        val encoded = URLEncoder.encode(trimmed, "UTF-8")
        val url = "https://geocoding-api.open-meteo.com/v1/search?name=$encoded&count=8&language=ko&format=json"
        val req = Request.Builder()
            .url(url)
            .header("Accept", "application/json")
            .build()

        client.newCall(req).execute().use { resp ->
            if (!resp.isSuccessful) {
                throw IllegalStateException("지역 검색 오류 (${resp.code})")
            }
            val root = JSONObject(resp.body?.string().orEmpty())
            val results = root.optJSONArray("results") ?: return@withContext emptyList()
            val list = mutableListOf<SavedWeatherLocation>()
            for (i in 0 until results.length()) {
                val item = results.optJSONObject(i) ?: continue
                val name = item.optString("name").takeIf { it.isNotBlank() } ?: continue
                val admin1 = item.optString("admin1").takeIf { it.isNotBlank() }
                val country = item.optString("country").takeIf { it.isNotBlank() }
                val lat = item.optDouble("latitude", Double.NaN)
                val lon = item.optDouble("longitude", Double.NaN)
                if (lat.isNaN() || lon.isNaN()) continue
                val detail = listOfNotNull(admin1, country).distinct().joinToString(", ")
                val displayName = if (detail.isNotBlank() && detail != name) "$name ($detail)" else name
                list.add(SavedWeatherLocation(displayName, lat, lon))
            }
            list
        }
    }

    suspend fun fetchCurrentWeather(
        context: Context,
        forceRefresh: Boolean = false
    ): WeatherInfo = withContext(Dispatchers.IO) {
        val currentCache = cachedWeather
        if (!forceRefresh && currentCache != null &&
            (System.currentTimeMillis() - currentCache.updatedAtMs) < CACHE_TTL_MS
        ) {
            return@withContext currentCache
        }

        val resolved = resolveLocation(context)
        val weather = runCatching {
            queryOpenMeteo(resolved.lat, resolved.lon, resolved.cityName)
        }.getOrElse {
            cachedWeather ?: defaultWeather(resolved.cityName)
        }

        cachedWeather = weather
        weather
    }

    private data class ResolvedLocation(
        val lat: Double,
        val lon: Double,
        val cityName: String
    )

    @SuppressLint("MissingPermission")
    private fun resolveLocation(context: Context): ResolvedLocation {
        // 1) User-configured custom weather location takes highest priority
        val custom = AppPreferences(context).getCustomWeatherLocation()
        if (custom != null) {
            val shortName = custom.name.substringBefore(" (").trim().ifBlank { custom.name }
            return ResolvedLocation(custom.latitude, custom.longitude, shortName)
        }

        val hasFine = ContextCompat.checkSelfPermission(
            context, Manifest.permission.ACCESS_FINE_LOCATION
        ) == PackageManager.PERMISSION_GRANTED
        val hasCoarse = ContextCompat.checkSelfPermission(
            context, Manifest.permission.ACCESS_COARSE_LOCATION
        ) == PackageManager.PERMISSION_GRANTED

        if (hasFine || hasCoarse) {
            val location = runCatching {
                val lm = context.getSystemService(Context.LOCATION_SERVICE) as? LocationManager
                val providers = lm?.getProviders(true).orEmpty()
                var best: Location? = null
                for (provider in providers) {
                    val l = lm?.getLastKnownLocation(provider) ?: continue
                    if (best == null || l.accuracy < best.accuracy) {
                        best = l
                    }
                }
                best
            }.getOrNull()

            if (location != null) {
                val city = reverseGeocodeCity(context, location.latitude, location.longitude)
                    ?: "현재 위치"
                return ResolvedLocation(location.latitude, location.longitude, city)
            }
        }

        // Fallback to IP-based geolocation (works indoors on Wi-Fi devices without GPS)
        val ipLoc = runCatching { fetchIpLocation() }.getOrNull()
        if (ipLoc != null) {
            return ipLoc
        }

        return ResolvedLocation(37.5665, 126.9780, "서울")
    }

    @Suppress("DEPRECATION")
    private fun reverseGeocodeCity(context: Context, lat: Double, lon: Double): String? {
        return runCatching {
            val geocoder = Geocoder(context, Locale.KOREA)
            val addresses = geocoder.getFromLocation(lat, lon, 1)
            val addr = addresses?.firstOrNull() ?: return null
            addr.subLocality?.takeIf { it.isNotBlank() }
                ?: addr.locality?.takeIf { it.isNotBlank() }
                ?: addr.adminArea?.takeIf { it.isNotBlank() }
        }.getOrNull()
    }

    private fun fetchIpLocation(): ResolvedLocation? {
        // Primary: ipwho.is (HTTPS, free, supports Korean)
        runCatching {
            val req = Request.Builder()
                .url("https://ipwho.is/")
                .header("Accept", "application/json")
                .build()
            client.newCall(req).execute().use { resp ->
                if (resp.isSuccessful) {
                    val obj = JSONObject(resp.body?.string().orEmpty())
                    if (obj.optBoolean("success", false)) {
                        val lat = obj.optDouble("latitude", Double.NaN)
                        val lon = obj.optDouble("longitude", Double.NaN)
                        val city = obj.optString("city").takeIf { it.isNotBlank() }
                            ?: obj.optString("region").takeIf { it.isNotBlank() }
                            ?: "현재 위치"
                        if (!lat.isNaN() && !lon.isNaN()) {
                            return ResolvedLocation(lat, lon, localizeCityName(city))
                        }
                    }
                }
            }
        }

        // Secondary: ip-api.com (supports Korean lang=ko)
        runCatching {
            val req = Request.Builder()
                .url("http://ip-api.com/json/?lang=ko")
                .header("Accept", "application/json")
                .build()
            client.newCall(req).execute().use { resp ->
                if (resp.isSuccessful) {
                    val obj = JSONObject(resp.body?.string().orEmpty())
                    if (obj.optString("status") == "success") {
                        val lat = obj.optDouble("lat", Double.NaN)
                        val lon = obj.optDouble("lon", Double.NaN)
                        val city = obj.optString("city").takeIf { it.isNotBlank() }
                            ?: obj.optString("regionName").takeIf { it.isNotBlank() }
                            ?: "현재 위치"
                        if (!lat.isNaN() && !lon.isNaN()) {
                            return ResolvedLocation(lat, lon, localizeCityName(city))
                        }
                    }
                }
            }
        }
        return null
    }

    private fun localizeCityName(raw: String): String {
        val map = mapOf(
            "seoul" to "서울",
            "suwon" to "수원",
            "suwon-si" to "수원",
            "incheon" to "인천",
            "busan" to "부산",
            "daegu" to "대구",
            "daejeon" to "대전",
            "gwangju" to "광주",
            "ulsan" to "울산",
            "seongnam" to "성남",
            "seongnam-si" to "성남",
            "yongin" to "용인",
            "yongin-si" to "용인",
            "goyang" to "고양",
            "hwaseong" to "화성",
            "bucheon" to "부천",
            "anyang" to "안양",
            "pyeongtaek" to "평택",
            "jeju" to "제주"
        )
        return map[raw.trim().lowercase()] ?: raw.trim()
    }

    private fun queryOpenMeteo(lat: Double, lon: Double, locationName: String): WeatherInfo {
        val url = "https://api.open-meteo.com/v1/forecast" +
            "?latitude=$lat&longitude=$lon" +
            "&current=temperature_2m,weather_code" +
            "&daily=temperature_2m_max,temperature_2m_min" +
            "&timezone=auto&forecast_days=1"

        val req = Request.Builder()
            .url(url)
            .header("Accept", "application/json")
            .build()

        client.newCall(req).execute().use { resp ->
            if (!resp.isSuccessful) {
                throw IllegalStateException("Open-Meteo HTTP ${resp.code}")
            }
            val root = JSONObject(resp.body?.string().orEmpty())
            val current = root.getJSONObject("current")
            val temp = current.getDouble("temperature_2m").roundToInt()
            val code = current.optInt("weather_code", 0)

            val daily = root.optJSONObject("daily")
            val maxArr = daily?.optJSONArray("temperature_2m_max")
            val minArr = daily?.optJSONArray("temperature_2m_min")
            val maxTemp = if (maxArr != null && maxArr.length() > 0) maxArr.getDouble(0).roundToInt() else temp + 3
            val minTemp = if (minArr != null && minArr.length() > 0) minArr.getDouble(0).roundToInt() else temp - 3

            val (condText, condType) = mapWeatherCode(code)
            return WeatherInfo(
                temperatureC = temp,
                maxTempC = maxTemp,
                minTempC = minTemp,
                conditionText = condText,
                conditionType = condType,
                locationName = locationName,
                isLive = true
            )
        }
    }

    private fun mapWeatherCode(code: Int): Pair<String, WeatherConditionType> = when (code) {
        0 -> "맑음" to WeatherConditionType.CLEAR
        1 -> "대체로 맑음" to WeatherConditionType.CLEAR
        2 -> "구름 조금" to WeatherConditionType.PARTLY_CLOUDY
        3 -> "흐림" to WeatherConditionType.CLOUDY
        45, 48 -> "안개" to WeatherConditionType.FOG
        51, 53, 55, 56, 57 -> "이슬비" to WeatherConditionType.RAIN
        61, 63, 65, 66, 67, 80, 81, 82 -> "비" to WeatherConditionType.RAIN
        71, 73, 75, 77, 85, 86 -> "눈" to WeatherConditionType.SNOW
        95, 96, 99 -> "뇌우" to WeatherConditionType.THUNDERSTORM
        else -> "맑음" to WeatherConditionType.CLEAR
    }

    private fun defaultWeather(city: String = "위치 확인 중"): WeatherInfo = WeatherInfo(
        temperatureC = 2,
        maxTempC = 6,
        minTempC = -3,
        conditionText = "맑음",
        conditionType = WeatherConditionType.CLEAR,
        locationName = city,
        isLive = false
    )
}
