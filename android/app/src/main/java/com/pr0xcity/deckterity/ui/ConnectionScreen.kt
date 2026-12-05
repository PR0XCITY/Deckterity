package com.pr0xcity.deckterity.ui

import androidx.annotation.StringRes
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.pr0xcity.deckterity.R
import com.pr0xcity.deckterity.session.Link
import com.pr0xcity.deckterity.session.SessionClient
import com.pr0xcity.deckterity.store.PairedPc
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

private val NO_LINK: StateFlow<Link> = MutableStateFlow(Link.Idle)

@Composable
fun ConnectionScreen(pc: PairedPc, ss: SessionClient?, onScanned: (String?) -> Unit, onForget: () -> Unit) {
    val lk by (ss?.link ?: NO_LINK).collectAsStateWithLifecycle()
    val sc = rememberQrScanner(onScanned)
    var ask by remember { mutableStateOf(false) }

    Column(
        modifier = Modifier.fillMaxSize().padding(24.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(text = pc.pcName, style = MaterialTheme.typography.headlineMedium)
        Text(text = stringResource(R.string.fingerprint, pc.shortFp), style = MaterialTheme.typography.bodySmall)
        Spacer(modifier = Modifier.height(16.dp))
        Text(text = stringResource(linkMessage(lk)))

        val rt = (lk as? Link.Online)?.rttMs
        if (rt != null) Text(text = stringResource(R.string.rtt, rt))

        Spacer(modifier = Modifier.height(24.dp))
        Button(onClick = { sc.launch(qrScanOptions()) }) { Text(text = stringResource(R.string.repair)) }
        OutlinedButton(onClick = { ask = true }) { Text(text = stringResource(R.string.forget)) }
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

@StringRes
private fun linkMessage(lk: Link): Int =
    when (lk) {
        Link.Idle -> R.string.link_idle
        Link.Connecting -> R.string.link_connecting
        is Link.Online -> R.string.link_online
        is Link.Refused -> R.string.link_refused
    }
