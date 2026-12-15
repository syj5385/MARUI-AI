package com.home.edjooyyjunmarui.ui.common

import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.MotionEvent
import androidx.appcompat.app.AppCompatActivity
import com.home.edjooyyjunmarui.ai.MaruiRemoteExecution
import com.home.edjooyyjunmarui.data.AppPreferences
import com.home.edjooyyjunmarui.standby.StandbyActivity
import com.home.edjooyyjunmarui.ui.theme.MaruiThemeConfig

/**
 * Base Activity for all Marui screens.
 * Tracks touch inactivity and automatically transitions to StandbyActivity after the configured timeout.
 */
abstract class BaseMaruiActivity : AppCompatActivity() {

    protected open val enableStandbyTimer: Boolean = true

    private val standbyHandler = Handler(Looper.getMainLooper())
    private val standbyRunnable = Runnable {
        if (!isFinishing && !isDestroyed && enableStandbyTimer) {
            startActivity(Intent(this, StandbyActivity::class.java))
            applyFadeTransition(isClosing = false)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        MaruiThemeConfig.customAccentColor = AppPreferences(this).getCustomAccentColor()
    }

    override fun onStart() {
        super.onStart()
        MaruiRemoteExecution.screenStarted(applicationContext)
    }

    override fun onStop() {
        MaruiRemoteExecution.screenStopped()
        super.onStop()
    }

    override fun onResume() {
        super.onResume()
        MaruiThemeConfig.customAccentColor = AppPreferences(this).getCustomAccentColor()
        resetStandbyTimer()
    }

    override fun onPause() {
        super.onPause()
        cancelStandbyTimer()
    }

    override fun dispatchTouchEvent(ev: MotionEvent?): Boolean {
        if (enableStandbyTimer && ev != null &&
            (ev.actionMasked == MotionEvent.ACTION_DOWN || ev.actionMasked == MotionEvent.ACTION_UP)
        ) {
            resetStandbyTimer()
        }
        return super.dispatchTouchEvent(ev)
    }

    protected fun resetStandbyTimer() {
        cancelStandbyTimer()
        if (!enableStandbyTimer) return
        val timeoutSec = AppPreferences(this).getStandbyTimeoutSec()
        if (timeoutSec > 0) {
            standbyHandler.postDelayed(standbyRunnable, timeoutSec * 1000L)
        }
    }

    protected fun cancelStandbyTimer() {
        standbyHandler.removeCallbacks(standbyRunnable)
    }
}
