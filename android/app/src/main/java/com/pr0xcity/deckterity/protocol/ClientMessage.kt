package com.pr0xcity.deckterity.protocol

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
sealed interface ClientMessage

@Serializable
@SerialName("hello")
data class Hello(val v: Int, val app: String) : ClientMessage

@Serializable
@SerialName("ping")
data class Ping(val t: Long) : ClientMessage

@Serializable
@SerialName("press")
data class Press(val id: String, val seq: Long) : ClientMessage {
    init {
        Limits.checkId(id)
        Limits.check(seq >= 0, "seq")
    }
}

@Serializable
@SerialName("slider")
data class SliderMove(val id: String, val value: Int, val seq: Long) : ClientMessage {
    init {
        Limits.checkId(id)
        Limits.check(value in 0..100, "value")
        Limits.check(seq >= 0, "seq")
    }
}

@Serializable
@SerialName("pointer")
data class PointerMove(val dx: Int, val dy: Int) : ClientMessage {
    init {
        Limits.check(dx in -200..200 && dy in -200..200, "pointer delta")
    }
}

@Serializable
@SerialName("click")
data class Click(val b: MouseButton) : ClientMessage

@Serializable
enum class MouseButton {
    @SerialName("left")
    LEFT,

    @SerialName("right")
    RIGHT,
}

@Serializable
@SerialName("scroll")
data class Scroll(val dy: Int) : ClientMessage {
    init {
        Limits.check(dy in -20..20, "scroll delta")
    }
}

@Serializable
@SerialName("text")
data class TypeText(val s: String) : ClientMessage {
    init {
        Limits.check(s.length in 1..256, "text length")
    }
}

@Serializable
@SerialName("pair")
data class PairRequest(
    val v: Int,
    val token: String,
    val name: String,
    val spki: String,
    val sig: String,
) : ClientMessage

object Limits {
    private const val MAX_ID = 32

    fun checkId(id: String) = check(id.length in 1..MAX_ID, "id")

    fun check(ok: Boolean, fd: String) {
        if (!ok) throw IllegalArgumentException("$fd out of range")
    }
}
