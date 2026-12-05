package com.pr0xcity.deckterity.store

import com.pr0xcity.deckterity.crypto.B64

data class PairedPc(
    val host: String,
    val port: Int,
    val fp: String,
    val pcName: String,
    val deviceId: String,
    val cert: String,
) {
    val pin: ByteArray get() = B64.fromUrl(fp) ?: ByteArray(0)

    val shortFp: String get() = fp.take(SHORT_FP)

    companion object {
        const val SHORT_FP = 16
    }
}
