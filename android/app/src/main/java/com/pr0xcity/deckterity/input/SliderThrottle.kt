package com.pr0xcity.deckterity.input

class SliderThrottle(private val intervalMs: Long = DEFAULT_INTERVAL_MS) {
    private var lastSentAt: Long? = null
    private var pending: Int? = null

    fun submit(v: Int, now: Long): Int? {
        val la = lastSentAt
        if (la == null || now - la >= intervalMs) {
            lastSentAt = now
            pending = null
            return v
        }
        pending = v
        return null
    }

    fun waitMs(now: Long): Long {
        val la = lastSentAt ?: return 0
        return (intervalMs - (now - la)).coerceAtLeast(0)
    }

    fun flush(now: Long): Int? {
        val pv = pending ?: return null
        if (waitMs(now) > 0) return null
        pending = null
        lastSentAt = now
        return pv
    }

    companion object {
        const val DEFAULT_INTERVAL_MS = 50L
    }
}
