package com.pr0xcity.deckterity

import org.junit.Assert.assertEquals
import org.junit.Test

class PackageTest {
    @Test
    fun mainActivityLivesInAppPackage() {
        assertEquals("com.pr0xcity.deckterity", MainActivity::class.java.`package`?.name)
    }
}
