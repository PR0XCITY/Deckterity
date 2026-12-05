package com.pr0xcity.deckterity.session

sealed interface Link {
    data object Idle : Link

    data object Connecting : Link

    data class Online(val remoteInput: Boolean, val rttMs: Long?) : Link

    data class Refused(val code: Int) : Link
}
