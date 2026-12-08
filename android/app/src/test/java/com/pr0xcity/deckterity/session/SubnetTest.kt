package com.pr0xcity.deckterity.session

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class SubnetTest {
    private val hotspot = Lan(ip("192.168.137.109"), 24, ip("192.168.137.1"))

    private fun ip(tx: String): Int = Subnet.parse(tx) ?: error(tx)

    @Test
    fun parsesAndPrintsAddresses() {
        assertEquals("192.168.137.1", Subnet.text(ip("192.168.137.1")))
        assertEquals("255.255.255.255", Subnet.text(ip("255.255.255.255")))
        assertEquals(ip("10.0.0.1"), Subnet.fromBytes(byteArrayOf(10, 0, 0, 1)))
        assertNull(Subnet.parse("192.168.1"))
        assertNull(Subnet.parse("192.168.1.256"))
        assertNull(Subnet.parse("a.b.c.d"))
        assertNull(Subnet.fromBytes(ByteArray(16)))
    }

    @Test
    fun comparesSubnets() {
        assertTrue(Subnet.same(ip("192.168.137.1"), ip("192.168.137.109"), 24))
        assertFalse(Subnet.same(ip("172.20.184.81"), ip("192.168.137.109"), 24))
        assertTrue(Subnet.same(ip("172.20.184.81"), ip("172.20.187.2"), 22))
        assertTrue(Subnet.same(ip("1.2.3.4"), ip("9.9.9.9"), 0))
    }

    @Test
    fun picksTheAddressOnThePhonesNetwork() {
        val cs = listOf("172.20.184.195", "192.168.15.1", "192.168.137.1")
        assertEquals("192.168.137.1", Subnet.pick(cs, listOf(hotspot)))
        assertEquals("172.20.184.195", Subnet.pick(cs, emptyList()))
        assertEquals("172.20.184.195", Subnet.pick(cs, listOf(Lan(ip("10.1.1.5"), 24, null))))
        assertNull(Subnet.pick(emptyList(), listOf(hotspot)))
    }

    @Test
    fun ordersAddressesByTheLinksTheyShare() {
        val usb = Lan(ip("192.168.42.129"), 24, null)
        val cs = listOf("172.20.184.195", "192.168.42.10", "192.168.137.1", "bad")
        assertEquals(listOf("192.168.137.1", "192.168.42.10", "172.20.184.195"), Subnet.order(cs, listOf(hotspot, usb)))
        assertEquals(usb, Subnet.inAny(ip("192.168.42.10"), listOf(hotspot, usb)))
        assertNull(Subnet.inAny(ip("8.8.8.8"), listOf(hotspot, usb)))
    }

    @Test
    fun triesTheCableTunnelAfterSharedLinks() {
        val cs = listOf("172.20.184.195", "192.168.137.1")
        assertEquals(listOf("192.168.137.1", "127.0.0.1", "172.20.184.195"), Subnet.pairCandidates(cs, listOf(hotspot)))
        assertEquals(listOf("127.0.0.1", "172.20.184.195", "192.168.137.1"), Subnet.pairCandidates(cs, emptyList()))
    }

    @Test
    fun knowsPrivateRanges() {
        for (tx in listOf("10.1.2.3", "172.16.0.1", "172.31.255.1", "192.168.42.1")) assertTrue(tx, Subnet.isPrivate(ip(tx)))
        for (tx in listOf("8.8.8.8", "172.32.0.1", "100.64.0.1", "192.169.0.1")) assertFalse(tx, Subnet.isPrivate(ip(tx)))
    }

    @Test
    fun listsHostsWithoutNetworkBroadcastOrSelf() {
        val hs = Subnet.hosts(hotspot)
        assertEquals(253, hs.size)
        assertEquals(ip("192.168.137.1"), hs.first())
        assertEquals(ip("192.168.137.254"), hs.last())
        assertFalse(ip("192.168.137.109") in hs)
    }

    @Test
    fun capsLargeNetworks() {
        val hs = Subnet.hosts(Lan(ip("10.20.30.40"), 8, null))
        assertEquals(1021, hs.size)
        assertEquals(ip("10.20.28.1"), hs.first())
    }
}
