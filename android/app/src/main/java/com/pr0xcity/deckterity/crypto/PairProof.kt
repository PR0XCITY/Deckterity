package com.pr0xcity.deckterity.crypto

object PairProof {
    private val PREFIX = "deckterity-pair-v1".encodeToByteArray()

    fun payload(tk: ByteArray, pn: ByteArray): ByteArray = PREFIX + tk + pn
}
