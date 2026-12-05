package com.pr0xcity.deckterity.crypto

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Test

@Serializable
private data class SasVector(
    @SerialName("server_spki_b64") val server: String,
    @SerialName("client_spki_b64") val client: String,
    @SerialName("token_b64url") val nonce: String,
    val sas: String,
)

class SasVectorTest {
    private val vector: SasVector = load()

    @Test
    fun matchesAgentVector() {
        assertEquals(vector.sas, Sas.compute(decodeStd(vector.server), decodeStd(vector.client), decodeUrl(vector.nonce)))
    }

    @Test
    fun orderOfKeysMatters() {
        assertNotEquals(vector.sas, Sas.compute(decodeStd(vector.client), decodeStd(vector.server), decodeUrl(vector.nonce)))
    }

    @Test
    fun alwaysSixDigits() {
        val s = Sas.compute(ByteArray(1), ByteArray(2), ByteArray(3))
        assertEquals(6, s.length)
        assertEquals(s, s.filter(Char::isDigit))
    }

    private fun load(): SasVector {
        val st = checkNotNull(javaClass.classLoader?.getResourceAsStream("sas_vector.json"))
        return Json.decodeFromString(SasVector.serializer(), st.bufferedReader().readText())
    }

    private fun decodeStd(s: String): ByteArray = checkNotNull(B64.fromStd(s))

    private fun decodeUrl(s: String): ByteArray = checkNotNull(B64.fromUrl(s))
}
