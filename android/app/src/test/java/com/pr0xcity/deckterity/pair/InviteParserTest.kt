package com.pr0xcity.deckterity.pair

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

class InviteParserTest {
    private val fp = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8"
    private val nonce = "AAECAwQFBgcICQoLDA0ODw"
    private val valid = "deckterity://pair?v=1&h=192.168.1.20&p=47822&m=47821&fp=$fp&t=$nonce&n=GAMING%20PC"

    @Test
    fun parsesValidInvite() {
        val iv = checkNotNull(InviteParser.parse(valid))
        assertEquals(listOf("192.168.1.20"), iv.hosts)
        assertEquals(47822, iv.pairPort)
        assertEquals(47821, iv.mainPort)
        assertEquals("GAMING PC", iv.pcName)
        assertEquals(32, iv.fp.size)
        assertEquals(31, iv.fp[31].toInt())
        assertArrayEquals(ByteArray(16, ::byteAt), iv.token)
    }

    @Test
    fun parsesSeveralHosts() {
        val iv = checkNotNull(InviteParser.parse(valid.replace("h=192.168.1.20", "h=192.168.1.20,192.168.137.1,192.168.42.10")))
        assertEquals(listOf("192.168.1.20", "192.168.137.1", "192.168.42.10"), iv.hosts)
    }

    @Test
    fun parameterOrderDoesNotMatter() {
        val tx = "deckterity://pair?n=PC&t=$nonce&fp=$fp&m=2&p=1&h=10.0.0.1&v=1"
        assertNotNull(InviteParser.parse(tx))
    }

    @Test
    fun rejectsMalformedInvites() {
        val bad = listOf(
            "",
            "https://example.com/pair?v=1",
            valid.replace("deckterity://pair?", "deckterity://pairx?"),
            valid.uppercase(),
            valid.replace("v=1", "v=2"),
            valid.replace("&n=GAMING%20PC", ""),
            "$valid&x=1",
            "$valid&v=1",
            "$valid&",
            valid.replace("h=192.168.1.20", "h=evil.example.com"),
            valid.replace("h=192.168.1.20", "h=192.168.1.256"),
            valid.replace("h=192.168.1.20", "h=192.168.01.20"),
            valid.replace("h=192.168.1.20", "h=192.168.1"),
            valid.replace("h=192.168.1.20", "h=::1"),
            valid.replace("h=192.168.1.20", "h="),
            valid.replace("h=192.168.1.20", "h=192.168.1.20,"),
            valid.replace("h=192.168.1.20", "h=192.168.1.20,192.168.1.20"),
            valid.replace("h=192.168.1.20", "h=192.168.1.20,evil.example.com"),
            valid.replace("h=192.168.1.20", "h=" + List(9, ::hostAt).joinToString(",")),
            valid.replace("p=47822", "p=0"),
            valid.replace("p=47822", "p=65536"),
            valid.replace("p=47822", "p=+80"),
            valid.replace("p=47822", "p=080"),
            valid.replace("m=47821", "m=abc"),
            valid.replace(fp, fp.dropLast(1)),
            valid.replace(fp, "$fp="),
            valid.replace(fp, fp.replace('A', '+')),
            valid.replace(nonce, nonce + "AA"),
            valid.replace(nonce, ""),
            valid.replace("n=GAMING%20PC", "n="),
            valid.replace("n=GAMING%20PC", "n=%20%20"),
            valid.replace("n=GAMING%20PC", "n=PC%0Aname"),
            valid.replace("n=GAMING%20PC", "n=%ZZ"),
            valid.replace("n=GAMING%20PC", "n=" + "x".repeat(64)),
            valid + "x".repeat(512),
        )
        for (tx in bad) assertNull(tx, InviteParser.parse(tx))
    }

    private fun byteAt(i: Int): Byte = i.toByte()

    private fun hostAt(i: Int): String = "10.0.0.${i + 1}"
}
