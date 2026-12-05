package com.pr0xcity.deckterity.ui

import android.content.Context
import android.content.Intent
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.pr0xcity.deckterity.R
import com.pr0xcity.deckterity.session.Link
import com.pr0xcity.deckterity.session.SessionClient
import com.pr0xcity.deckterity.store.PairedPc
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

private val NO_LINK: StateFlow<Link> = MutableStateFlow(Link.Idle)
private const val REFRESH_MS = 1_000L

@Composable
fun SettingsScreen(
    pc: PairedPc,
    ss: SessionClient?,
    onScanned: (String?) -> Unit,
    onForget: () -> Unit,
    onBack: (() -> Unit)?,
) {
    val lk by (ss?.link ?: NO_LINK).collectAsStateWithLifecycle()
    val sc = rememberQrScanner(onScanned)
    val cx = LocalContext.current
    var ask by remember { mutableStateOf(false) }
    var tick by remember { mutableIntStateOf(0) }

    LaunchedEffect(ss) {
        while (true) {
            delay(REFRESH_MS)
            tick++
        }
    }

    Row(modifier = Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        SideRail {
            if (onBack != null) RailButton("nav_back", stringResource(R.string.back), onBack)
            Spacer(modifier = Modifier.weight(1f))
            StatusDot(lk)
        }
        Row(
            modifier = Modifier.weight(1f).fillMaxHeight().padding(top = 12.dp, end = 12.dp, bottom = 12.dp),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Panel(Modifier.weight(1f)) {
                Caption(stringResource(R.string.settings_pc))
                Text(text = pc.pcName, style = MaterialTheme.typography.headlineSmall)
                Text(
                    text = stringResource(R.string.fingerprint, pc.shortFp),
                    style = MaterialTheme.typography.bodySmall,
                    fontFamily = FontFamily.Monospace,
                    color = Muted,
                )
                Spacer(modifier = Modifier.height(4.dp))
                Text(text = stringResource(linkMessage(lk)), style = MaterialTheme.typography.bodyMedium)
                val rt = (lk as? Link.Online)?.rttMs
                if (rt != null) Text(text = stringResource(R.string.rtt, rt), color = Muted)
                Spacer(modifier = Modifier.weight(1f))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                    FilledTonalButton(onClick = { sc.launch(qrScanOptions()) }) {
                        Text(text = stringResource(R.string.repair))
                    }
                    OutlinedButton(onClick = { ask = true }) { Text(text = stringResource(R.string.forget)) }
                }
            }
            Panel(Modifier.weight(1f)) {
                Caption(stringResource(R.string.latency_title))
                key(tick) { LatencySection(ss, cx) }
                Spacer(modifier = Modifier.weight(1f))
                Text(text = stringResource(R.string.editor_hint), style = MaterialTheme.typography.bodySmall, color = Muted)
            }
        }
    }

    if (ask) {
        AlertDialog(
            onDismissRequest = { ask = false },
            title = { Text(text = stringResource(R.string.forget_title)) },
            text = { Text(text = stringResource(R.string.forget_body)) },
            confirmButton = {
                TextButton(
                    onClick = {
                        ask = false
                        onForget()
                    },
                ) { Text(text = stringResource(R.string.forget)) }
            },
            dismissButton = {
                TextButton(onClick = { ask = false }) { Text(text = stringResource(R.string.cancel)) }
            },
        )
    }
}

@Composable
private fun Panel(modifier: Modifier, content: @Composable ColumnScope.() -> Unit) {
    Surface(
        shape = MaterialTheme.shapes.large,
        color = MaterialTheme.colorScheme.surfaceContainer,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
        modifier = modifier.fillMaxHeight(),
    ) {
        Column(
            modifier = Modifier.padding(20.dp).verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(6.dp),
            content = content,
        )
    }
}

@Composable
private fun Caption(tx: String) {
    Text(text = tx.uppercase(), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.primary)
}

@Composable
private fun LatencySection(ss: SessionClient?, cx: Context) {
    val ls = ss?.latency
    if (ls == null) {
        Text(text = stringResource(R.string.latency_none), color = Muted)
        return
    }
    val n = ls.snapshot().size
    val p50 = ls.percentile(50.0)
    val p95 = ls.percentile(95.0)

    if (p50 == null || p95 == null) {
        Text(text = stringResource(R.string.latency_none), color = Muted)
        return
    }
    Text(text = pluralStringResource(R.plurals.latency_values, n, p50, p95, n), style = MaterialTheme.typography.bodyLarge)
    OutlinedButton(onClick = { shareCsv(cx, ls.csv()) }) { Text(text = stringResource(R.string.export_csv)) }
}

private fun shareCsv(cx: Context, csv: String) {
    val it = Intent(Intent.ACTION_SEND)
        .setType("text/csv")
        .putExtra(Intent.EXTRA_SUBJECT, cx.getString(R.string.csv_subject))
        .putExtra(Intent.EXTRA_TEXT, csv)
    cx.startActivity(Intent.createChooser(it, cx.getString(R.string.export_csv)))
}
