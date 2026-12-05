package com.pr0xcity.deckterity.crypto

import java.nio.ByteBuffer
import java.security.MessageDigest

object Sas {
    private val PREFIX = "deckterity-sas-v1".encodeToByteArray()
    private const val MODULUS = 1_000_000L
    private const val DIGITS = 6

    fun compute(sv: ByteArray, cl: ByteArray, tk: ByteArray): String {
        val md = MessageDigest.getInstance("SHA-256")
        md.update(PREFIX)
        md.update(sv)
        md.update(cl)
        md.update(tk)

        val n = ByteBuffer.wrap(md.digest()).int.toLong() and 0xFFFF_FFFFL
        return (n % MODULUS).toString().padStart(DIGITS, '0')
    }
}
