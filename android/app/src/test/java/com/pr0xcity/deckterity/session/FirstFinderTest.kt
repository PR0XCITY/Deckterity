package com.pr0xcity.deckterity.session

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class FirstFinderTest {
    private class Fixed(private val ep: Endpoint?) : ServiceFinder {
        var calls = 0

        override suspend fun find(fp: String, port: Int, ms: Long): Endpoint? {
            calls++
            return ep
        }
    }

    private val none = Fixed(null)
    private val hotspot = Fixed(Endpoint("192.168.137.1", 47821))
    private val other = Fixed(Endpoint("10.0.0.9", 47821))

    @Test
    fun usesTheFirstFinderThatAnswers() {
        val ep = runBlocking(block = ::findAll)
        assertEquals(Endpoint("192.168.137.1", 47821), ep)
        assertEquals(listOf(1, 1, 0), listOf(none.calls, hotspot.calls, other.calls))
    }

    @Test
    fun returnsNothingWhenNoFinderAnswers() {
        assertNull(runBlocking(block = ::findNone))
    }

    @Suppress("UNUSED_PARAMETER")
    private suspend fun findAll(cs: CoroutineScope): Endpoint? = FirstFinder(listOf(none, hotspot, other)).find("fp", 47821, 10)

    @Suppress("UNUSED_PARAMETER")
    private suspend fun findNone(cs: CoroutineScope): Endpoint? = FirstFinder(listOf(none, Fixed(null))).find("fp", 47821, 10)
}
