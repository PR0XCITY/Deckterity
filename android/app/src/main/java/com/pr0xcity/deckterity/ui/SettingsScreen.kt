package com.pr0xcity.deckterity.ui

import android.content.Context
import android.content.Intent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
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

    Column(
        modifier = Modifier.fillMaxSize().padding(24.dp).verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        if (onBack != null) TextButton(onClick = onBack) { Text(text = stringResource(R.string.back)) }
        Text(text = stringResource(R.string.settings), style = MaterialTheme.typography.headlineSmall)
        Spacer(modifier = Modifier.height(8.dp))

        Text(text = pc.pcName, style = MaterialTheme.typography.titleLarge)
        Text(text = stringResource(R.string.fingerprint, pc.shortFp), style = MaterialTheme.typography.bodySmall)
        Text(text = stringResource(linkMessage(lk)))
        val rt = (lk as? Link.Online)?.rttMs
        if (rt != null) Text(text = stringResource(R.string.rtt, rt))

        key(tick) { LatencySection(ss, cx) }

        Spacer(modifier = Modifier.height(16.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
            Button(onClick = { sc.launch(qrScanOptions()) }) { Text(text = stringResource(R.string.repair)) }
            OutlinedButton(onClick = { ask = true }) { Text(text = stringResource(R.string.forget)) }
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
private fun LatencySection(ss: SessionClient?, cx: Context) {
    val ls = ss?.latency ?: return
    val n = ls.snapshot().size
    val p50 = ls.percentile(50.0)
    val p95 = ls.percentile(95.0)

    Spacer(modifier = Modifier.height(8.dp))
    Text(text = stringResource(R.string.latency_title), style = MaterialTheme.typography.titleMedium)
    if (p50 == null || p95 == null) {
        Text(text = stringResource(R.string.latency_none))
        return
    }
    Text(text = pluralStringResource(R.plurals.latency_values, n, p50, p95, n))
    OutlinedButton(onClick = { shareCsv(cx, ls.csv()) }) { Text(text = stringResource(R.string.export_csv)) }
}

private fun shareCsv(cx: Context, csv: String) {
    val it = Intent(Intent.ACTION_SEND)
        .setType("text/csv")
        .putExtra(Intent.EXTRA_SUBJECT, cx.getString(R.string.csv_subject))
        .putExtra(Intent.EXTRA_TEXT, csv)
    cx.startActivity(Intent.createChooser(it, cx.getString(R.string.export_csv)))
}
