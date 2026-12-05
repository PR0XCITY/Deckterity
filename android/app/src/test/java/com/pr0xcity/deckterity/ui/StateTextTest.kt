package com.pr0xcity.deckterity.ui

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class StateTextTest {
    @Test
    fun formatsPrimitives() {
        assertEquals("42%", StateText.format(JsonPrimitive(42), "On", "Off"))
        assertEquals("On", StateText.format(JsonPrimitive(true), "On", "Off"))
        assertEquals("Off", StateText.format(JsonPrimitive(false), "On", "Off"))
        assertEquals("Gaming", StateText.format(JsonPrimitive("Gaming"), "On", "Off"))
        assertEquals("–", StateText.format(null, "On", "Off"))
        assertEquals("–", StateText.format(JsonNull, "On", "Off"))
    }

    @Test
    fun joinsMediaFields() {
        val el = Json.parseToJsonElement("""{"title":"Song","artist":"Band","playing":true}""")
        assertEquals("Song – Band", StateText.format(el, "On", "Off"))
    }

    @Test
    fun readsBoolAndPercent() {
        assertTrue(StateText.isOn(JsonPrimitive(true)))
        assertFalse(StateText.isOn(JsonPrimitive("true")))
        assertFalse(StateText.isOn(null))
        assertEquals(70, StateText.percent(JsonPrimitive(70)))
        assertNull(StateText.percent(JsonPrimitive("x")))
        assertNull(StateText.percent(JsonPrimitive("70")))
    }
}
