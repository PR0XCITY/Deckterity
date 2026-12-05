package com.pr0xcity.deckterity.input

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class SliderThrottleTest {
    @Test
    fun firstValueIsSentImmediately() {
        assertEquals(10, SliderThrottle().submit(10, 1_000))
    }

    @Test
    fun valuesInsideTheIntervalAreHeld() {
        val th = SliderThrottle()
        th.submit(10, 1_000)
        assertNull(th.submit(11, 1_010))
        assertNull(th.submit(12, 1_049))
        assertEquals(13, th.submit(13, 1_050))
    }

    @Test
    fun neverMoreThanTwentyPerSecond() {
        val th = SliderThrottle()
        var sent = 0
        for (t in 0L until 1_000L) {
            if (th.submit((t % 100).toInt(), 10_000 + t) != null) sent++
        }
        assertEquals(20, sent)
    }

    @Test
    fun flushDeliversTheLastHeldValueAfterTheInterval() {
        val th = SliderThrottle()
        th.submit(10, 1_000)
        th.submit(30, 1_020)
        th.submit(40, 1_030)
        assertEquals(20L, th.waitMs(1_030))
        assertNull(th.flush(1_030))
        assertEquals(40, th.flush(1_050))
        assertNull(th.flush(1_200))
    }

    @Test
    fun flushRestartsTheInterval() {
        val th = SliderThrottle()
        th.submit(10, 1_000)
        th.submit(20, 1_010)
        th.flush(1_050)
        assertNull(th.submit(30, 1_080))
        assertEquals(40, th.submit(40, 1_100))
    }

    @Test
    fun nothingToWaitForBeforeFirstSend() {
        val th = SliderThrottle()
        assertEquals(0L, th.waitMs(5))
        assertNull(th.flush(5))
    }

    @Test
    fun customInterval() {
        val th = SliderThrottle(100)
        th.submit(1, 0)
        assertNull(th.submit(2, 99))
        assertEquals(3, th.submit(3, 100))
    }
}
