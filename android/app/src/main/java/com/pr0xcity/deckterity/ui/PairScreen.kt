package com.pr0xcity.deckterity.ui

import androidx.annotation.StringRes
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.pr0xcity.deckterity.R
import com.pr0xcity.deckterity.pair.PairFailure
import com.pr0xcity.deckterity.pair.PairState

@Composable
fun PairScreen(ps: PairState, onScanned: (String?) -> Unit) {
    val sc = rememberQrScanner(onScanned)

    Row(
        modifier = Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background).padding(32.dp),
        horizontalArrangement = Arrangement.spacedBy(32.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(
                text = stringResource(R.string.app_name).uppercase(),
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.primary,
            )
            Text(
                text = stringResource(R.string.pair_title),
                style = MaterialTheme.typography.headlineMedium,
                fontWeight = FontWeight.SemiBold,
            )
            Text(text = stringResource(R.string.pair_intro), color = Muted)
        }
        Surface(
            shape = MaterialTheme.shapes.large,
            color = MaterialTheme.colorScheme.surfaceContainer,
            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
            modifier = Modifier.weight(1f).fillMaxHeight(),
        ) {
            Box(modifier = Modifier.padding(24.dp), contentAlignment = Alignment.Center) {
                PairStatus(ps, onScan = { sc.launch(qrScanOptions()) })
            }
        }
    }
}

@Composable
private fun PairStatus(ps: PairState, onScan: () -> Unit) {
    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        when (ps) {
            is PairState.Connecting -> CircularProgressIndicator()
            is PairState.Confirm -> SasCode(ps.sas)
            is PairState.Failed -> Text(
                text = stringResource(pairMessage(ps)),
                textAlign = TextAlign.Center,
                color = MaterialTheme.colorScheme.error,
            )
            else -> Text(text = stringResource(pairMessage(ps)), textAlign = TextAlign.Center)
        }
        if (ps !is PairState.Connecting && ps !is PairState.Confirm) {
            Spacer(modifier = Modifier.height(20.dp))
            Button(onClick = onScan) { Text(text = stringResource(R.string.scan_qr)) }
        }
    }
}

@Composable
private fun SasCode(sas: String) {
    Text(
        text = sas.substring(0, 3) + " " + sas.substring(3),
        fontFamily = FontFamily.Monospace,
        fontSize = 52.sp,
        fontWeight = FontWeight.SemiBold,
        color = MaterialTheme.colorScheme.primary,
    )
    Spacer(modifier = Modifier.height(12.dp))
    Text(text = stringResource(R.string.sas_hint), textAlign = TextAlign.Center, color = Muted)
}

@StringRes
private fun pairMessage(ps: PairState): Int =
    when (ps) {
        is PairState.Failed -> failureMessage(ps.reason)
        is PairState.Paired -> R.string.pair_done
        else -> R.string.scan_ready
    }

@StringRes
private fun failureMessage(f: PairFailure): Int =
    when (f) {
        PairFailure.INVALID_CODE -> R.string.pair_invalid_code
        PairFailure.UNREACHABLE -> R.string.pair_unreachable
        PairFailure.DENIED -> R.string.pair_denied
        PairFailure.MISMATCH -> R.string.pair_mismatch
    }
