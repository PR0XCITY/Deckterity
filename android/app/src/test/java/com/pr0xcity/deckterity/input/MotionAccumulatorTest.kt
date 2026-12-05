package com.pr0xcity.deckterity.input

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class MotionAccumulatorTest {
    @Test
    fun carriesFractionsBetweenSends() {
        val ma = MotionAccumulator(200, 10)
        assertNull(ma.add(0.4f, 0f, 0))
        assertEquals(Pair(1, 0), ma.add(0.4f, 0f, 10))
        assertNull(ma.add(0.1f, 0f, 20))
    }

    @Test
    fun clampsToLimitAndKeepsRemainder() {
        val ma = MotionAccumulator(200, 10)
        assertEquals(Pair(200, -200), ma.add(250f, -230f, 0))
        assertEquals(Pair(50, -30), ma.add(0f, 0f, 10))
    }

    @Test
    fun holdsWithinInterval() {
        val ma = MotionAccumulator(20, 40)
        assertEquals(Pair(0, 2), ma.add(0f, 2f, 0))
        assertNull(ma.add(0f, 3f, 39))
        assertEquals(Pair(0, 3), ma.add(0f, 0f, 40))
    }
}
