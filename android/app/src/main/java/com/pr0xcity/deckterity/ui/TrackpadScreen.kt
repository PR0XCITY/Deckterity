package com.pr0xcity.deckterity.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.calculatePan
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.input.pointer.PointerInputScope
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.pr0xcity.deckterity.R
import com.pr0xcity.deckterity.input.MotionAccumulator
import com.pr0xcity.deckterity.protocol.MouseButton
import com.pr0xcity.deckterity.session.Link
import com.pr0xcity.deckterity.session.SessionClient

private const val POINTER_LIMIT = 200
private const val SCROLL_LIMIT = 20
private const val POINTER_INTERVAL_MS = 10L
private const val SCROLL_INTERVAL_MS = 40L
private const val POINTER_SPEED = 1.4f
private const val SCROLL_STEP_PX = 24f
private const val TAP_SLOP_PX = 12f
private const val TAP_MAX_MS = 250L
private const val MAX_TEXT = 256

@Composable
fun TrackpadScreen(ss: SessionClient, onBack: () -> Unit) {
    val lk by ss.link.collectAsStateWithLifecycle()
    val ok = (lk as? Link.Online)?.remoteInput == true

    ImmersiveKeepScreenOn()
    Row(modifier = Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        SideRail {
            RailButton("nav_back", stringResource(R.string.back), onBack)
            Spacer(modifier = Modifier.weight(1f))
            StatusDot(lk)
        }
        Column(
            modifier = Modifier.weight(1f).fillMaxHeight().padding(top = 8.dp, end = 12.dp, bottom = 8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            if (ok) {
                Pad(ss, Modifier.weight(1f))
                TextSender(ss)
            } else {
                Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    Text(
                        text = stringResource(R.string.remote_input_off),
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        textAlign = TextAlign.Center,
                    )
                }
            }
        }
    }
}

@Composable
private fun Pad(ss: SessionClient, modifier: Modifier) {
    Box(
        modifier = modifier
            .fillMaxWidth()
            .clip(MaterialTheme.shapes.large)
            .background(MaterialTheme.colorScheme.surfaceContainer)
            .border(1.dp, MaterialTheme.colorScheme.outlineVariant, MaterialTheme.shapes.large)
            .pointerInput(ss) { trackpadGestures(ss) },
        contentAlignment = Alignment.Center,
    ) {
        Text(
            text = stringResource(R.string.trackpad_hint),
            color = Muted,
            style = MaterialTheme.typography.bodyMedium,
            textAlign = TextAlign.Center,
        )
    }
}

@Composable
private fun TextSender(ss: SessionClient) {
    var tx by remember { mutableStateOf("") }

    fun submit() {
        if (tx.isEmpty()) return
        ss.type(tx)
        tx = ""
    }

    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        OutlinedTextField(
            value = tx,
            onValueChange = { nv -> if (nv.length <= MAX_TEXT) tx = nv },
            modifier = Modifier.weight(1f),
            singleLine = true,
            shape = MaterialTheme.shapes.medium,
            placeholder = { Text(text = stringResource(R.string.type_text)) },
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
            keyboardActions = KeyboardActions(onSend = { submit() }),
        )
        FilledTonalButton(onClick = { submit() }) { Text(text = stringResource(R.string.send)) }
    }
}

private suspend fun PointerInputScope.trackpadGestures(ss: SessionClient) {
    val mv = MotionAccumulator(POINTER_LIMIT, POINTER_INTERVAL_MS)
    val sc = MotionAccumulator(SCROLL_LIMIT, SCROLL_INTERVAL_MS)

    awaitEachGesture {
        val dn = awaitFirstDown()
        val st = dn.uptimeMillis
        var en = st
        var most = 1
        var travel = 0f
        mv.reset()
        sc.reset()

        while (true) {
            val ev = awaitPointerEvent()
            var n = 0
            for (ch in ev.changes) if (ch.pressed) n++
            if (n == 0) break

            if (n > most) most = n
            val pn = ev.calculatePan()
            travel += pn.getDistance()
            en = ev.changes[0].uptimeMillis

            if (most == 1) {
                val mt = mv.add(pn.x * POINTER_SPEED, pn.y * POINTER_SPEED, en)
                if (mt != null) ss.pointer(mt.first, mt.second)
            } else {
                val sl = sc.add(0f, pn.y / SCROLL_STEP_PX, en)
                if (sl != null) ss.scroll(sl.second)
            }
            for (ch in ev.changes) ch.consume()
        }

        if (travel < TAP_SLOP_PX && en - st < TAP_MAX_MS) {
            ss.click(if (most >= 2) MouseButton.RIGHT else MouseButton.LEFT)
        }
    }
}
