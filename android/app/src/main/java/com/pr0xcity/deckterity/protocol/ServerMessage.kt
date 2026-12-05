package com.pr0xcity.deckterity.protocol

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement

sealed interface ServerMessage

@Serializable
data class Welcome(
    @SerialName("device_id") val deviceId: String,
    val caps: Caps,
    val layout: Layout,
) : ServerMessage

@Serializable
data class Caps(@SerialName("remote_input") val remoteInput: Boolean)

@Serializable
data class Layout(val pages: List<Page>) : ServerMessage

@Serializable
data class Page(
    val id: String,
    val title: String,
    val cols: Int,
    val rows: Int,
    val items: List<Item>,
)

@Serializable
data class Item(
    val id: String,
    val kind: ItemKind,
    val label: String,
    val icon: String?,
    val state: String?,
    val row: Int,
    val col: Int,
    val w: Int,
    val h: Int,
)

@Serializable
enum class ItemKind {
    @SerialName("button")
    BUTTON,

    @SerialName("slider")
    SLIDER,

    @SerialName("tile")
    TILE,
}

data class StateUpdate(val values: Map<String, JsonElement>) : ServerMessage

@Serializable
data class Ack(val seq: Long, val ms: Double) : ServerMessage

@Serializable
data class Pong(val t: Long) : ServerMessage

@Serializable
data class ErrorReply(val code: ErrorCode, val seq: Long? = null) : ServerMessage

@Serializable
enum class ErrorCode {
    @SerialName("bad_message")
    BAD_MESSAGE,

    @SerialName("unknown_item")
    UNKNOWN_ITEM,

    @SerialName("forbidden")
    FORBIDDEN,

    @SerialName("rate_limited")
    RATE_LIMITED,

    @SerialName("action_failed")
    ACTION_FAILED,
}

@Serializable
data class PairPending(val sas: String) : ServerMessage

@Serializable
data class PairOk(@SerialName("device_id") val deviceId: String, val cert: String) : ServerMessage

data object PairDenied : ServerMessage
