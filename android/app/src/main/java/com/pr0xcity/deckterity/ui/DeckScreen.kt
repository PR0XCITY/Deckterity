package com.pr0xcity.deckterity.ui

import android.os.SystemClock
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.platform.LocalResources
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.pr0xcity.deckterity.R
import com.pr0xcity.deckterity.input.SliderThrottle
import com.pr0xcity.deckterity.protocol.Item
import com.pr0xcity.deckterity.protocol.ItemKind
import com.pr0xcity.deckterity.protocol.Page
import com.pr0xcity.deckterity.session.Link
import com.pr0xcity.deckterity.session.SessionClient
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonElement

@Composable
fun DeckScreen(ss: SessionClient, onTrackpad: () -> Unit, onSettings: () -> Unit) {
    val ly by ss.layout.collectAsStateWithLifecycle()
    val vs by ss.values.collectAsStateWithLifecycle()
    val lk by ss.link.collectAsStateWithLifecycle()
    val sh = remember { SnackbarHostState() }
    val rs = LocalResources.current

    ImmersiveKeepScreenOn()
    LaunchedEffect(ss) {
        ss.errors.collect { ec -> sh.showSnackbar(rs.getString(errorMessage(ec))) }
    }

    Scaffold(snackbarHost = { SnackbarHost(sh) }) { pd ->
        Column(modifier = Modifier.fillMaxSize().padding(pd)) {
            DeckBar(lk, onTrackpad, onSettings)
            val pg = ly?.pages.orEmpty()
            if (pg.isEmpty()) {
                Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    Text(text = stringResource(if (lk is Link.Online) R.string.deck_empty else linkMessage(lk)))
                }
            } else {
                DeckPager(pg, vs, ss)
            }
        }
    }
}

@Composable
private fun DeckBar(lk: Link, onTrackpad: () -> Unit, onSettings: () -> Unit) {
    val on = lk is Link.Online
    Row(
        modifier = Modifier.fillMaxWidth().padding(horizontal = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(
            modifier = Modifier
                .size(10.dp)
                .clip(CircleShape)
                .background(if (on) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.error),
        )
        Spacer(modifier = Modifier.width(8.dp))
        Text(text = stringResource(linkMessage(lk)), style = MaterialTheme.typography.labelMedium)
        Spacer(modifier = Modifier.weight(1f))
        if ((lk as? Link.Online)?.remoteInput == true) {
            TextButton(onClick = onTrackpad) { Text(text = stringResource(R.string.trackpad)) }
        }
        TextButton(onClick = onSettings) { Text(text = stringResource(R.string.settings)) }
    }
}

@Composable
private fun DeckPager(pg: List<Page>, vs: Map<String, JsonElement>, ss: SessionClient) {
    val ps = rememberPagerState(pageCount = { pg.size })
    Column(modifier = Modifier.fillMaxSize()) {
        HorizontalPager(state = ps, modifier = Modifier.weight(1f)) { ix ->
            val pa = pg.getOrNull(ix)
            if (pa != null) PageGrid(pa, vs, ss)
        }
        if (pg.size > 1) PageDots(pg.size, ps.currentPage)
    }
}

@Composable
private fun PageDots(n: Int, cu: Int) {
    Row(
        modifier = Modifier.fillMaxWidth().padding(8.dp),
        horizontalArrangement = Arrangement.Center,
    ) {
        for (i in 0 until n) {
            val cl = if (i == cu) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outline
            Box(modifier = Modifier.padding(4.dp).size(8.dp).clip(CircleShape).background(cl))
        }
    }
}

@Composable
private fun PageGrid(pa: Page, vs: Map<String, JsonElement>, ss: SessionClient) {
    BoxWithConstraints(modifier = Modifier.fillMaxSize().padding(4.dp)) {
        val cw = maxWidth / pa.cols
        val rh = maxHeight / pa.rows
        for (im in pa.items) {
            key(im.id) {
                Box(
                    modifier = Modifier
                        .offset(x = cw * im.col, y = rh * im.row)
                        .size(width = cw * im.w, height = rh * im.h)
                        .padding(4.dp),
                ) {
                    DeckItem(im, vs[im.state], ss)
                }
            }
        }
    }
}

@Composable
private fun DeckItem(im: Item, st: JsonElement?, ss: SessionClient) {
    when (im.kind) {
        ItemKind.BUTTON -> DeckButton(im, StateText.isOn(st), ss::press)
        ItemKind.SLIDER -> DeckSlider(im, StateText.percent(st), ss::slide)
        ItemKind.TILE -> DeckTile(im, st)
    }
}

@Composable
private fun DeckButton(im: Item, ac: Boolean, onPress: (String) -> Unit) {
    val hp = LocalHapticFeedback.current
    val cl = if (ac) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surfaceVariant
    Surface(
        onClick = {
            hp.performHapticFeedback(HapticFeedbackType.VirtualKey)
            onPress(im.id)
        },
        shape = RoundedCornerShape(16.dp),
        color = cl,
        modifier = Modifier.fillMaxSize(),
    ) {
        Box(contentAlignment = Alignment.Center, modifier = Modifier.padding(8.dp)) {
            Text(text = im.label, textAlign = TextAlign.Center, style = MaterialTheme.typography.titleMedium)
        }
    }
}

@Composable
private fun DeckSlider(im: Item, rm: Int?, onSend: (String, Int) -> Unit) {
    val th = remember(im.id) { SliderThrottle() }
    val sc = rememberCoroutineScope()
    var lc by remember(im.id) { mutableStateOf<Int?>(null) }
    var dragging by remember(im.id) { mutableStateOf(false) }
    val sh = lc ?: rm ?: 0

    LaunchedEffect(rm) {
        if (!dragging) lc = null
    }

    fun push(v: Int) {
        lc = v
        val sv = th.submit(v, SystemClock.uptimeMillis())
        if (sv != null) onSend(im.id, sv)
    }

    fun finish() {
        dragging = false
        sc.launch {
            delay(th.waitMs(SystemClock.uptimeMillis()))
            val sv = th.flush(SystemClock.uptimeMillis())
            if (sv != null) onSend(im.id, sv)
        }
    }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .clip(RoundedCornerShape(16.dp))
            .background(MaterialTheme.colorScheme.surfaceVariant)
            .pointerInput(im.id) {
                detectTapGestures { o ->
                    push(percentAt(o.y, size.height.toFloat()))
                    finish()
                }
            }
            .pointerInput(im.id) {
                detectVerticalDragGestures(
                    onDragStart = { o ->
                        dragging = true
                        push(percentAt(o.y, size.height.toFloat()))
                    },
                    onDragEnd = { finish() },
                    onDragCancel = { finish() },
                ) { ch, _ -> push(percentAt(ch.position.y, size.height.toFloat())) }
            },
    ) {
        Box(
            modifier = Modifier
                .align(Alignment.BottomCenter)
                .fillMaxWidth()
                .fillMaxHeight(sh / 100f)
                .background(MaterialTheme.colorScheme.primary),
        )
        Column(
            modifier = Modifier.fillMaxSize().padding(8.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Text(text = im.label, style = MaterialTheme.typography.labelLarge, textAlign = TextAlign.Center)
            Text(text = "$sh%", style = MaterialTheme.typography.labelMedium)
        }
    }
}

@Composable
private fun DeckTile(im: Item, st: JsonElement?) {
    Surface(
        shape = RoundedCornerShape(16.dp),
        color = MaterialTheme.colorScheme.surfaceContainerHigh,
        modifier = Modifier.fillMaxSize(),
    ) {
        Column(
            modifier = Modifier.padding(8.dp),
            verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Text(text = im.label, style = MaterialTheme.typography.labelMedium)
            Text(
                text = StateText.format(st, stringResource(R.string.tile_on), stringResource(R.string.tile_off)),
                style = MaterialTheme.typography.titleMedium,
                textAlign = TextAlign.Center,
                maxLines = 3,
            )
        }
    }
}

private fun percentAt(y: Float, h: Float): Int {
    if (h <= 0f) return 0
    return ((1f - y / h) * 100f).toInt().coerceIn(0, 100)
}
