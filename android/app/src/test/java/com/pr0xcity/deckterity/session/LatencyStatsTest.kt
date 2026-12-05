package com.pr0xcity.deckterity.session

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Test

class LatencyStatsTest {
    @Test
    fun emptyHasNoPercentiles() {
        assertNull(LatencyStats().percentile(50.0))
        assertNull(LatencyStats.percentileOf(listOf(), 95.0))
    }

    @Test
    fun nearestRankPercentiles() {
        val vs = listOf(15L, 20L, 35L, 40L, 50L)
        assertEquals(35L, LatencyStats.percentileOf(vs, 50.0))
        assertEquals(50L, LatencyStats.percentileOf(vs, 95.0))
        assertEquals(15L, LatencyStats.percentileOf(vs, 1.0))
        assertEquals(50L, LatencyStats.percentileOf(vs, 100.0))
    }

    @Test
    fun orderOfSamplesDoesNotMatter() {
        assertEquals(35L, LatencyStats.percentileOf(listOf(50L, 15L, 40L, 35L, 20L), 50.0))
    }

    @Test
    fun hundredSamples() {
        val ls = LatencyStats()
        for (i in 1..100) ls.add(i.toLong())
        assertEquals(50L, ls.percentile(50.0))
        assertEquals(95L, ls.percentile(95.0))
    }

    @Test
    fun singleSample() {
        val ls = LatencyStats()
        ls.add(7)
        assertEquals(7L, ls.percentile(50.0))
        assertEquals(7L, ls.percentile(95.0))
    }

    @Test
    fun keepsOnlyTheLastTwoHundred() {
        val ls = LatencyStats()
        for (i in 1..250) ls.add(i.toLong())
        val sn = ls.snapshot()
        assertEquals(200, sn.size)
        assertEquals(51L, sn.first())
        assertEquals(250L, sn.last())
        assertEquals(150L, ls.percentile(50.0))
        assertEquals(240L, ls.percentile(95.0))
    }

    @Test
    fun rejectsOutOfRangePercentile() {
        val vs = listOf(1L)
        assertThrows(IllegalArgumentException::class.java, Percentile(vs, 0.0)::run)
        assertThrows(IllegalArgumentException::class.java, Percentile(vs, 100.5)::run)
    }

    @Test
    fun csvHasHeaderAndRows() {
        val ls = LatencyStats(3)
        ls.add(10)
        ls.add(12)
        assertEquals("sample,rtt_ms\n1,10\n2,12\n", ls.csv())
    }

    private class Percentile(private val vs: List<Long>, private val pc: Double) {
        fun run(): Long? = LatencyStats.percentileOf(vs, pc)
    }
}
