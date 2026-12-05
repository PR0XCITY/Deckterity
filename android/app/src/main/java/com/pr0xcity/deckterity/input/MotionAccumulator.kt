package com.pr0xcity.deckterity.input

import kotlin.math.roundToInt

class MotionAccumulator(private val limit: Int, private val intervalMs: Long) {
    private var x = 0f
    private var y = 0f
    private var lastSentAt = Long.MIN_VALUE / 2

    fun add(dx: Float, dy: Float, now: Long): Pair<Int, Int>? {
        x += dx
        y += dy
        if (now - lastSentAt < intervalMs) return null

        val ix = x.roundToInt().coerceIn(-limit, limit)
        val iy = y.roundToInt().coerceIn(-limit, limit)
        if (ix == 0 && iy == 0) return null
        x -= ix
        y -= iy
        lastSentAt = now
        return Pair(ix, iy)
    }

    fun reset() {
        x = 0f
        y = 0f
    }
}
