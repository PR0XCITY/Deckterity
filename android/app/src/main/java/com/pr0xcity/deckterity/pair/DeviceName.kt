package com.pr0xcity.deckterity.pair

object DeviceName {
    private const val MAX_LENGTH = 40
    private const val FALLBACK = "Android"
    private val DISALLOWED = Regex("[^A-Za-z0-9 _-]")

    fun from(md: String): String {
        val s = DISALLOWED.replace(md, "").trim().take(MAX_LENGTH).trim()
        return if (s.isEmpty()) FALLBACK else s
    }
}
