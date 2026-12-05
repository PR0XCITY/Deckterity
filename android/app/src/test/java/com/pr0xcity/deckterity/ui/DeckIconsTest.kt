package com.pr0xcity.deckterity.ui

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test

class DeckIconsTest {
    private val editorIcons = listOf(
        "play_pause", "next", "prev", "volume", "volume_up", "volume_down", "volume_off", "mic", "app",
        "script", "link", "keyboard", "bluetooth", "wifi", "lock", "scene", "record", "stream", "music",
        "cpu", "memory", "terminal", "folder", "game", "chat", "star", "power", "settings", "camera", "code",
        "sleep", "cancel",
    )

    @Test
    fun everyEditorIconHasAPath() {
        for (nm in editorIcons) assertTrue(nm, DeckIcons.PATHS.containsKey(nm))
    }

    @Test
    fun everyPathParses() {
        for ((nm, pd) in DeckIcons.PATHS) {
            val iv = DeckIcons.build(nm, pd)
            assertEquals(24f, iv.viewportWidth)
            assertTrue(nm, iv.root.size > 0)
        }
    }

    @Test
    fun lookupsAreCachedAndUnknownNamesAreNull() {
        val a = DeckIcons.get("wifi")
        assertNotNull(a)
        assertSame(a, DeckIcons.get("wifi"))
        assertNull(DeckIcons.get("rocket"))
        assertNull(DeckIcons.get(null))
    }
}
