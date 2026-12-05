package com.pr0xcity.deckterity.session

import org.junit.Assert.assertEquals
import org.junit.Test

class BackoffTest {
    @Test
    fun doublesUpToTheCapAndResets() {
        val bo = Backoff()
        val ds = listOf(bo.next(), bo.next(), bo.next(), bo.next(), bo.next(), bo.next(), bo.next())
        assertEquals(listOf(500L, 1_000L, 2_000L, 4_000L, 8_000L, 10_000L, 10_000L), ds)
        bo.reset()
        assertEquals(500L, bo.next())
    }
}
