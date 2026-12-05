package com.pr0xcity.deckterity.ui

import androidx.annotation.StringRes
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.pr0xcity.deckterity.R
import com.pr0xcity.deckterity.pair.PairFailure
import com.pr0xcity.deckterity.pair.PairState

@Composable
fun PairScreen(ps: PairState, onScanned: (String?) -> Unit) {
    val sc = rememberQrScanner(onScanned)

    Column(
        modifier = Modifier.fillMaxSize().padding(24.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(text = stringResource(R.string.pair_title), style = MaterialTheme.typography.headlineMedium)
        Spacer(modifier = Modifier.height(24.dp))

        when (ps) {
            is PairState.Connecting -> CircularProgressIndicator()
            is PairState.Confirm -> SasCode(ps.sas)
            else -> Text(text = stringResource(pairMessage(ps)), textAlign = TextAlign.Center)
        }

        if (ps !is PairState.Connecting && ps !is PairState.Confirm) {
            Spacer(modifier = Modifier.height(24.dp))
            Button(onClick = { sc.launch(qrScanOptions()) }) { Text(text = stringResource(R.string.scan_qr)) }
        }
    }
}

@Composable
private fun SasCode(sas: String) {
    Text(
        text = sas.substring(0, 3) + " " + sas.substring(3),
        fontFamily = FontFamily.Monospace,
        fontSize = 48.sp,
        style = MaterialTheme.typography.displayMedium,
    )
    Spacer(modifier = Modifier.height(16.dp))
    Text(text = stringResource(R.string.sas_hint), textAlign = TextAlign.Center)
}

@StringRes
private fun pairMessage(ps: PairState): Int =
    when (ps) {
        is PairState.Failed -> failureMessage(ps.reason)
        is PairState.Paired -> R.string.pair_done
        else -> R.string.pair_intro
    }

@StringRes
private fun failureMessage(f: PairFailure): Int =
    when (f) {
        PairFailure.INVALID_CODE -> R.string.pair_invalid_code
        PairFailure.UNREACHABLE -> R.string.pair_unreachable
        PairFailure.DENIED -> R.string.pair_denied
        PairFailure.MISMATCH -> R.string.pair_mismatch
    }
