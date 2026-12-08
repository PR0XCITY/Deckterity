package com.pr0xcity.deckterity.session

data class Lan(val ip: Int, val prefix: Int, val gateway: Int?, val wifi: Boolean = false)

object Subnet {
    const val MIN_PREFIX = 22
    const val LOOPBACK = "127.0.0.1"
    private const val BITS = 32
    private const val OCTET = 0xFF
    private const val OCTETS = 4
    private const val TEN = 10
    private const val B172 = 172
    private const val B192 = 192
    private const val B168 = 168
    private val B172_RANGE = 16..31

    fun mask(pf: Int): Int = if (pf <= 0) 0 else -1 shl (BITS - pf)

    fun same(a: Int, b: Int, pf: Int): Boolean = (a and mask(pf)) == (b and mask(pf))

    fun text(ip: Int): String {
        val sb = StringBuilder()
        for (i in OCTETS - 1 downTo 0) {
            if (sb.isNotEmpty()) sb.append('.')
            sb.append((ip ushr (i * Byte.SIZE_BITS)) and OCTET)
        }
        return sb.toString()
    }

    fun parse(tx: String): Int? {
        val ps = tx.split('.')
        if (ps.size != OCTETS) return null
        var v = 0
        for (p in ps) {
            val n = p.toIntOrNull() ?: return null
            if (n !in 0..OCTET) return null
            v = (v shl Byte.SIZE_BITS) or n
        }
        return v
    }

    fun fromBytes(b: ByteArray): Int? {
        if (b.size != OCTETS) return null
        var v = 0
        for (x in b) v = (v shl Byte.SIZE_BITS) or (x.toInt() and OCTET)
        return v
    }

    fun hosts(ln: Lan): List<Int> {
        val pf = maxOf(ln.prefix, MIN_PREFIX)
        val nw = ln.ip and mask(pf)
        val n = 1 shl (BITS - pf)
        val out = ArrayList<Int>(n)
        for (i in 1 until n - 1) {
            val h = nw + i
            if (h != ln.ip) out.add(h)
        }
        return out
    }

    fun inAny(ip: Int, ls: List<Lan>): Lan? {
        for (ln in ls) if (same(ip, ln.ip, ln.prefix)) return ln
        return null
    }

    fun order(cs: List<String>, ls: List<Lan>): List<String> {
        val near = ArrayList<String>()
        val far = ArrayList<String>()
        for (ln in ls) {
            for (c in cs) {
                val v = parse(c) ?: continue
                if (same(v, ln.ip, ln.prefix) && c !in near) near.add(c)
            }
        }
        for (c in cs) if (c !in near && c !in far && parse(c) != null) far.add(c)
        return near + far
    }

    fun pick(cs: List<String>, ls: List<Lan>): String? = order(cs, ls).firstOrNull()

    fun pairCandidates(cs: List<String>, ls: List<Lan>): List<String> {
        val od = order(cs, ls)
        var near = 0
        for (c in od) {
            val v = parse(c) ?: continue
            if (inAny(v, ls) != null) near++
        }
        return od.subList(0, near) + LOOPBACK + od.subList(near, od.size)
    }

    fun isPrivate(ip: Int): Boolean {
        val a = (ip ushr (Byte.SIZE_BITS * 3)) and OCTET
        val b = (ip ushr (Byte.SIZE_BITS * 2)) and OCTET
        return a == TEN || (a == B172 && b in B172_RANGE) || (a == B192 && b == B168)
    }
}
