package com.pr0xcity.deckterity.session

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class PressClockTest {
    @Test
    fun takesEachSeqOnce() {
        val pc = PressClock()
        pc.mark(1, 100)
        assertEquals(100L, pc.take(1))
        assertNull(pc.take(1))
        assertNull(pc.take(2))
    }

    @Test
    fun dropsOldestWhenFull() {
        val pc = PressClock(2)
        pc.mark(1, 10)
        pc.mark(2, 20)
        pc.mark(3, 30)
        assertNull(pc.take(1))
        assertEquals(20L, pc.take(2))
        assertEquals(30L, pc.take(3))
    }
}
