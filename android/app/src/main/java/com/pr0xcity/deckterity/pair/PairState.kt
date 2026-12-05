package com.pr0xcity.deckterity.pair

import com.pr0xcity.deckterity.store.PairedPc

sealed interface PairState {
    data object Idle : PairState

    data object Connecting : PairState

    data class Confirm(val sas: String) : PairState

    data class Paired(val pc: PairedPc) : PairState

    data class Failed(val reason: PairFailure) : PairState
}

enum class PairFailure {
    INVALID_CODE,
    UNREACHABLE,
    DENIED,
    MISMATCH,
}
