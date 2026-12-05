package com.pr0xcity.deckterity.ui

import android.view.WindowManager
import androidx.activity.compose.LocalActivity
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat

@Composable
fun ImmersiveKeepScreenOn() {
    val ac = LocalActivity.current ?: return
    DisposableEffect(ac) {
        val wn = ac.window
        val ct = WindowCompat.getInsetsController(wn, wn.decorView)
        wn.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        ct.systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        ct.hide(WindowInsetsCompat.Type.systemBars())
        onDispose {
            wn.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            ct.show(WindowInsetsCompat.Type.systemBars())
        }
    }
}
