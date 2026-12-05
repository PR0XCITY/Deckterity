package com.pr0xcity.deckterity.pair

import org.junit.Assert.assertEquals
import org.junit.Test

class DeviceNameTest {
    @Test
    fun keepsAllowedCharacters() {
        assertEquals("Pixel 3a XL", DeviceName.from("Pixel 3a XL"))
        assertEquals("SM-G960F_x", DeviceName.from("SM-G960F_x"))
    }

    @Test
    fun stripsAndTruncates() {
        assertEquals("Moto G", DeviceName.from(" Moto™ G\n"))
        assertEquals(40, DeviceName.from("a".repeat(60)).length)
    }

    @Test
    fun fallsBackWhenNothingIsLeft() {
        assertEquals("Android", DeviceName.from("™™"))
        assertEquals("Android", DeviceName.from(""))
    }
}
