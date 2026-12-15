package com.home.edjooyyjunmarui.standby

import android.os.Bundle
import android.view.GestureDetector
import android.view.MotionEvent
import android.view.WindowManager
import com.home.edjooyyjunmarui.monitor.MonitorActivity

/**
 * Dedicated Standby Mode Activity.
 * Currently reuses MonitorActivity's layout/content without navigation/settings buttons,
 * and can be customized independently later.
 * Double-tapping anywhere on the screen returns to the previous Activity.
 */
class StandbyActivity : MonitorActivity() {

    override val enableStandbyTimer: Boolean = false
    override val isStandbyMode: Boolean = true

    private lateinit var doubleTapDetector: GestureDetector

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)

        doubleTapDetector = GestureDetector(
            this,
            object : GestureDetector.SimpleOnGestureListener() {
                override fun onDoubleTap(e: MotionEvent): Boolean {
                    finish()
                    return true
                }
            }
        )
    }

    override fun dispatchTouchEvent(ev: MotionEvent?): Boolean {
        if (ev != null && ::doubleTapDetector.isInitialized) {
            if (doubleTapDetector.onTouchEvent(ev)) {
                return true
            }
        }
        return super.dispatchTouchEvent(ev)
    }
}
