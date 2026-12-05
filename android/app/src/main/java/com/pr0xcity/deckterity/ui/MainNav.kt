package com.pr0xcity.deckterity.ui

import androidx.compose.runtime.Composable
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import com.pr0xcity.deckterity.session.SessionClient
import com.pr0xcity.deckterity.store.PairedPc

private const val DECK = "deck"
private const val TRACKPAD = "trackpad"
private const val SETTINGS = "settings"

@Composable
fun MainNav(pc: PairedPc, ss: SessionClient?, onScanned: (String?) -> Unit, onForget: () -> Unit) {
    if (ss == null) {
        SettingsScreen(pc, null, onScanned, onForget, null)
        return
    }

    val nc = rememberNavController()
    NavHost(navController = nc, startDestination = DECK) {
        composable(DECK) {
            DeckScreen(ss, onTrackpad = { nc.navigate(TRACKPAD) }, onSettings = { nc.navigate(SETTINGS) })
        }
        composable(TRACKPAD) {
            TrackpadScreen(ss, onBack = { nc.popBackStack() })
        }
        composable(SETTINGS) {
            SettingsScreen(pc, ss, onScanned, onForget, onBack = { nc.popBackStack() })
        }
    }
}
