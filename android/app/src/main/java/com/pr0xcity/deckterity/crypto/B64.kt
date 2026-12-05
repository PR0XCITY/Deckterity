package com.pr0xcity.deckterity.crypto

import kotlin.io.encoding.Base64

object B64 {
    private val urlSafe = Base64.UrlSafe.withPadding(Base64.PaddingOption.ABSENT)

    fun url(b: ByteArray): String = urlSafe.encode(b)

    fun std(b: ByteArray): String = Base64.Default.encode(b)

    fun fromUrl(s: String): ByteArray? =
        try {
            urlSafe.decode(s)
        } catch (e: IllegalArgumentException) {
            null
        }

    fun fromStd(s: String): ByteArray? =
        try {
            Base64.Default.decode(s)
        } catch (e: IllegalArgumentException) {
            null
        }
}
