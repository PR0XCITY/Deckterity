package com.pr0xcity.deckterity.session

class Backoff(private val minMs: Long = 500, private val maxMs: Long = 10_000) {
    private var currentMs = minMs

    fun next(): Long {
        val d = currentMs
        currentMs = minOf(currentMs * 2, maxMs)
        return d
    }

    fun reset() {
        currentMs = minMs
    }
}
