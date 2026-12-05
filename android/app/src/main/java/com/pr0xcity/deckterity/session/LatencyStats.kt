package com.pr0xcity.deckterity.session

import kotlin.math.ceil

class LatencyStats(private val capacity: Int = DEFAULT_CAPACITY) {
    private val samples = ArrayDeque<Long>()

    @Synchronized
    fun add(ms: Long) {
        if (samples.size == capacity) samples.removeFirst()
        samples.addLast(ms)
    }

    @Synchronized
    fun snapshot(): List<Long> = samples.toList()

    @Synchronized
    fun percentile(pc: Double): Long? = percentileOf(samples.toList(), pc)

    @Synchronized
    fun csv(): String {
        val sb = StringBuilder("sample,rtt_ms\n")
        for ((i, v) in samples.withIndex()) sb.append(i + 1).append(',').append(v).append('\n')
        return sb.toString()
    }

    companion object {
        const val DEFAULT_CAPACITY = 200

        fun percentileOf(vs: List<Long>, pc: Double): Long? {
            if (vs.isEmpty()) return null
            if (pc <= 0.0 || pc > 100.0) throw IllegalArgumentException("percentile must be in (0, 100]")
            val so = vs.sorted()
            val rk = ceil(pc / 100.0 * so.size).toInt()
            return so[rk.coerceIn(1, so.size) - 1]
        }
    }
}
