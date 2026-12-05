package com.pr0xcity.deckterity.ui

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.pr0xcity.deckterity.pair.PairState

@Composable
fun DeckterityApp(vm: AppViewModel = viewModel()) {
    val rd by vm.ready.collectAsStateWithLifecycle()
    val pc by vm.paired.collectAsStateWithLifecycle()
    val ps by vm.pairState.collectAsStateWithLifecycle()
    val ss by vm.session.collectAsStateWithLifecycle()

    MaterialTheme(colorScheme = darkColorScheme()) {
        Surface(modifier = Modifier.fillMaxSize()) {
            val cu = pc
            val pairing = ps is PairState.Connecting || ps is PairState.Confirm
            when {
                !rd -> Box(modifier = Modifier.fillMaxSize())
                cu == null || pairing -> PairScreen(ps, vm::onScanned)
                else -> ConnectionScreen(cu, ss, vm::onScanned, vm::forget)
            }
        }
    }
}
