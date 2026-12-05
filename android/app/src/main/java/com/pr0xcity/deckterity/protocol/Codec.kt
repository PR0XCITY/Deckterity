package com.pr0xcity.deckterity.protocol

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

object Codec {
    const val MAX_INBOUND_CHARS = 262_144
    private const val TYPE = "type"

    private val json = Json.Default

    fun encode(m: ClientMessage): String = json.encodeToString(ClientMessage.serializer(), m)

    fun decode(tx: String): ServerMessage? {
        if (tx.length > MAX_INBOUND_CHARS) return null
        return try {
            dispatch(json.parseToJsonElement(tx))
        } catch (e: IllegalArgumentException) {
            null
        }
    }

    private fun dispatch(el: JsonElement): ServerMessage? {
        val ob = el as? JsonObject ?: return null
        val tp = ob[TYPE] as? JsonPrimitive ?: return null
        if (!tp.isString) return null

        val bd = JsonObject(ob - TYPE)
        return when (tp.content) {
            "welcome" -> json.decodeFromJsonElement(Welcome.serializer(), bd)
            "layout" -> json.decodeFromJsonElement(Layout.serializer(), bd)
            "state" -> StateUpdate(bd)
            "ack" -> json.decodeFromJsonElement(Ack.serializer(), bd)
            "pong" -> json.decodeFromJsonElement(Pong.serializer(), bd)
            "error" -> json.decodeFromJsonElement(ErrorReply.serializer(), bd)
            "pair_pending" -> json.decodeFromJsonElement(PairPending.serializer(), bd)
            "pair_ok" -> json.decodeFromJsonElement(PairOk.serializer(), bd)
            "pair_denied" -> if (bd.isEmpty()) PairDenied else null
            else -> null
        }
    }
}
