package com.pr0xcity.deckterity.crypto

import java.security.MessageDigest

object Pins {
    const val SIZE = 32

    fun sha256(b: ByteArray): ByteArray = MessageDigest.getInstance("SHA-256").digest(b)

    fun same(a: ByteArray, b: ByteArray): Boolean = MessageDigest.isEqual(a, b)
}
