package com.pr0xcity.deckterity.ui

import android.os.SystemClock
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.PagerState
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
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
import androidx.compose.ui.draw.scale
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.platform.LocalResources
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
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

private const val PRESSED_SCALE = 0.94f
private const val FILL_ALPHA = 0.85f
private const val DARK_TEXT_AT = 18

@Composable
fun DeckScreen(ss: SessionClient, onTrackpad: () -> Unit, onSettings: () -> Unit) {
    val ly by ss.layout.collectAsStateWithLifecycle()
    val vs by ss.values.collectAsStateWithLifecycle()
    val lk by ss.link.collectAsStateWithLifecycle()
    val sh = remember { SnackbarHostState() }
    val rs = LocalResources.current
    val pg = ly?.pages.orEmpty()
    val ps = rememberPagerState(pageCount = { pg.size })

    ImmersiveKeepScreenOn()
    LaunchedEffect(ss) {
        ss.errors.collect { ec -> sh.showSnackbar(rs.getString(errorMessage(ec))) }
    }

    Box(modifier = Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        Row(modifier = Modifier.fillMaxSize()) {
            SideRail {
                StatusDot(lk)
                Spacer(modifier = Modifier.weight(1f))
                if (pg.size > 1) PageDots(pg.size, ps.currentPage)
                Spacer(modifier = Modifier.weight(1f))
                if ((lk as? Link.Online)?.remoteInput == true) {
                    RailButton("nav_trackpad", stringResource(R.string.trackpad), onTrackpad)
                }
                RailButton("nav_settings", stringResource(R.string.settings), onSettings)
            }
            Box(modifier = Modifier.weight(1f).fillMaxHeight().padding(top = 8.dp, end = 8.dp, bottom = 8.dp)) {
                if (pg.isEmpty()) {
                    EmptyDeck(lk)
                } else {
                    DeckPager(pg, ps, vs, ss)
                }
            }
        }
        SnackbarHost(hostState = sh, modifier = Modifier.align(Alignment.BottomCenter))
    }
}

@Composable
private fun EmptyDeck(lk: Link) {
    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Text(
            text = stringResource(if (lk is Link.Online) R.string.deck_empty else linkMessage(lk)),
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            style = MaterialTheme.typography.bodyLarge,
        )
    }
}

@Composable
private fun DeckPager(pg: List<Page>, ps: PagerState, vs: Map<String, JsonElement>, ss: SessionClient) {
    HorizontalPager(state = ps, modifier = Modifier.fillMaxSize()) { ix ->
        val pa = pg.getOrNull(ix)
        if (pa != null) PageGrid(pa, vs, ss)
    }
}

@Composable
private fun PageDots(n: Int, cu: Int) {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        for (i in 0 until n) {
            val on = i == cu
            val cl by animateColorAsState(
                targetValue = if (on) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outline,
                label = "dot",
            )
            Box(modifier = Modifier.width(6.dp).height(if (on) 18.dp else 6.dp).clip(CircleShape).background(cl))
        }
    }
}

@Composable
private fun PageGrid(pa: Page, vs: Map<String, JsonElement>, ss: SessionClient) {
    BoxWithConstraints(modifier = Modifier.fillMaxSize()) {
        val cw = maxWidth / pa.cols
        val rh = maxHeight / pa.rows
        for (im in pa.items) {
            key(im.id) {
                Box(
                    modifier = Modifier
                        .offset(x = cw * im.col, y = rh * im.row)
                        .size(width = cw * im.w, height = rh * im.h)
                        .padding(5.dp),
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
    val src = remember { MutableInteractionSource() }
    val pr by src.collectIsPressedAsState()
    val sc by animateFloatAsState(targetValue = if (pr) PRESSED_SCALE else 1f, label = "press")
    val cs = MaterialTheme.colorScheme
    val bg by animateColorAsState(targetValue = if (ac) cs.primaryContainer else cs.surfaceVariant, label = "bg")
    val fg = if (ac) cs.primary else cs.onSurface

    Surface(
        onClick = {
            hp.performHapticFeedback(HapticFeedbackType.VirtualKey)
            onPress(im.id)
        },
        shape = MaterialTheme.shapes.large,
        color = bg,
        border = BorderStroke(1.dp, if (ac) cs.primary.copy(alpha = 0.5f) else cs.outlineVariant),
        interactionSource = src,
        modifier = Modifier.fillMaxSize().scale(sc),
    ) {
        Column(
            modifier = Modifier.padding(10.dp),
            verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            val hasIcon = DeckIcons.get(im.icon) != null
            if (hasIcon) {
                DeckIcon(im.icon, fg, 30.dp)
                Spacer(modifier = Modifier.height(8.dp))
            }
            Text(
                text = im.label,
                textAlign = TextAlign.Center,
                color = if (hasIcon) cs.onSurfaceVariant else fg,
                style = if (hasIcon) MaterialTheme.typography.labelLarge else MaterialTheme.typography.titleMedium,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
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
    val fl by animateFloatAsState(targetValue = sh / 100f, label = "fill")
    val cs = MaterialTheme.colorScheme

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
            .clip(MaterialTheme.shapes.large)
            .background(cs.surfaceVariant)
            .border(1.dp, cs.outlineVariant, MaterialTheme.shapes.large)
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
                .fillMaxHeight(fl)
                .background(cs.primary.copy(alpha = FILL_ALPHA)),
        )
        Column(
            modifier = Modifier.fillMaxSize().padding(vertical = 12.dp, horizontal = 6.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            DeckIcon(im.icon, cs.onSurface, 24.dp)
            Text(
                text = im.label,
                style = MaterialTheme.typography.labelMedium,
                color = cs.onSurfaceVariant,
                textAlign = TextAlign.Center,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.padding(top = 4.dp),
            )
            Spacer(modifier = Modifier.weight(1f))
            Text(
                text = "$sh%",
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold,
                color = if (sh >= DARK_TEXT_AT) cs.onPrimary else cs.onSurface,
            )
        }
    }
}

@Composable
private fun DeckTile(im: Item, st: JsonElement?) {
    val cs = MaterialTheme.colorScheme
    Surface(
        shape = MaterialTheme.shapes.large,
        color = cs.surfaceContainer,
        border = BorderStroke(1.dp, cs.outlineVariant),
        modifier = Modifier.fillMaxSize(),
    ) {
        Column(
            modifier = Modifier.padding(12.dp),
            verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                DeckIcon(im.icon, Muted, 14.dp)
                Text(
                    text = im.label,
                    style = MaterialTheme.typography.labelMedium,
                    color = Muted,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.padding(start = 4.dp),
                )
            }
            Spacer(modifier = Modifier.height(6.dp))
            Text(
                text = StateText.format(st, stringResource(R.string.tile_on), stringResource(R.string.tile_off)),
                style = MaterialTheme.typography.titleLarge,
                fontWeight = FontWeight.SemiBold,
                color = cs.onSurface,
                textAlign = TextAlign.Center,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}

private fun percentAt(y: Float, h: Float): Int {
    if (h <= 0f) return 0
    return ((1f - y / h) * 100f).toInt().coerceIn(0, 100)
}
