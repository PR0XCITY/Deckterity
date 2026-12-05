package com.pr0xcity.deckterity.protocol

import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

class CodecTest {
    private val layoutJson =
        """{"pages":[{"id":"main","title":"Main","cols":4,"rows":3,"items":[""" +
            """{"id":"pp","kind":"button","label":"Play/Pause","icon":"play_pause","state":null,"row":0,"col":0,"w":1,"h":1},""" +
            """{"id":"vol","kind":"slider","label":"Volume","icon":null,"state":"audio.master","row":0,"col":3,"w":1,"h":3}]}]}"""

    @Test
    fun encodesClientMessagesWithTypeFirst() {
        assertEquals("""{"type":"hello","v":1,"app":"deckterity-android"}""", Codec.encode(Hello(1, "deckterity-android")))
        assertEquals("""{"type":"ping","t":42}""", Codec.encode(Ping(42)))
        assertEquals("""{"type":"press","id":"pp","seq":7}""", Codec.encode(Press("pp", 7)))
        assertEquals("""{"type":"slider","id":"vol","value":55,"seq":8}""", Codec.encode(SliderMove("vol", 55, 8)))
        assertEquals("""{"type":"pointer","dx":-3,"dy":4}""", Codec.encode(PointerMove(-3, 4)))
        assertEquals("""{"type":"click","b":"right"}""", Codec.encode(Click(MouseButton.RIGHT)))
        assertEquals("""{"type":"scroll","dy":-2}""", Codec.encode(Scroll(-2)))
        assertEquals("""{"type":"text","s":"hi"}""", Codec.encode(TypeText("hi")))
        assertEquals(
            """{"type":"pair","v":1,"token":"dA","name":"Pixel","spki":"c3A=","sig":"c2c="}""",
            Codec.encode(PairRequest(1, "dA", "Pixel", "c3A=", "c2c=")),
        )
    }

    @Test
    fun clientMessagesEnforceSpecBounds() {
        val bad = listOf(
            Build(::pressNegative),
            Build(::pressLongId),
            Build(::sliderHigh),
            Build(::pointerFar),
            Build(::scrollFar),
            Build(::textEmpty),
            Build(::textLong),
        )
        for (b in bad) assertThrows(IllegalArgumentException::class.java, b::run)
    }

    @Test
    fun decodesWelcomeWithLayout() {
        val m = Codec.decode("""{"type":"welcome","device_id":"d1","caps":{"remote_input":true},"layout":$layoutJson}""")
        val w = m as Welcome
        assertEquals("d1", w.deviceId)
        assertTrue(w.caps.remoteInput)
        val its = w.layout.pages[0].items
        assertEquals(ItemKind.SLIDER, its[1].kind)
        assertNull(its[0].state)
        assertEquals(3, its[1].h)
    }

    @Test
    fun decodesEveryServerMessage() {
        assertEquals(2, (Codec.decode("""{"type":"layout",${layoutJson.substring(1)}""") as Layout).pages[0].items.size)
        assertEquals(Ack(5, 1.5), Codec.decode("""{"type":"ack","seq":5,"ms":1.5}"""))
        assertEquals(Ack(5, 2.0), Codec.decode("""{"type":"ack","seq":5,"ms":2}"""))
        assertEquals(Pong(9), Codec.decode("""{"type":"pong","t":9}"""))
        assertEquals(ErrorReply(ErrorCode.RATE_LIMITED, 3), Codec.decode("""{"type":"error","code":"rate_limited","seq":3}"""))
        assertEquals(ErrorReply(ErrorCode.FORBIDDEN), Codec.decode("""{"type":"error","code":"forbidden"}"""))
        assertEquals(PairPending("123456"), Codec.decode("""{"type":"pair_pending","sas":"123456"}"""))
        assertEquals(PairOk("d1", "QQ=="), Codec.decode("""{"type":"pair_ok","device_id":"d1","cert":"QQ=="}"""))
        assertEquals(PairDenied, Codec.decode("""{"type":"pair_denied"}"""))
    }

    @Test
    fun decodesStateWithChangedKeysOnly() {
        val m = Codec.decode("""{"type":"state","audio.master":40,"obs.scene":null,"audio.mic_muted":true}""") as StateUpdate
        assertEquals(setOf("audio.master", "obs.scene", "audio.mic_muted"), m.values.keys)
        assertEquals(JsonPrimitive(40), m.values["audio.master"])
        assertEquals(JsonNull, m.values["obs.scene"])
    }

    @Test
    fun rejectsInvalidInbound() {
        val bad = listOf(
            "",
            "not json",
            "[]",
            "42",
            """{"seq":1}""",
            """{"type":1}""",
            """{"type":"launch","action":"shell"}""",
            """{"type":"pong","t":9,"extra":1}""",
            """{"type":"error","code":"boom"}""",
            """{"type":"pair_denied","why":"x"}""",
            """{"type":"welcome","device_id":"d1","caps":{"remote_input":true},"layout":{"pages":[{"id":"m","title":"M","cols":1,"rows":1,"items":[{"id":"a","kind":"knob","label":"A","icon":null,"state":null,"row":0,"col":0,"w":1,"h":1}]}]}}""",
            """{"type":"pong","t":1}""" + " ".repeat(Codec.MAX_INBOUND_CHARS),
        )
        for (tx in bad) assertNull(tx.take(60), Codec.decode(tx))
    }

    private class Build(private val fn: () -> ClientMessage) {
        fun run(): ClientMessage = fn()
    }

    private fun pressNegative(): ClientMessage = Press("pp", -1)

    private fun pressLongId(): ClientMessage = Press("x".repeat(33), 1)

    private fun sliderHigh(): ClientMessage = SliderMove("vol", 101, 1)

    private fun pointerFar(): ClientMessage = PointerMove(201, 0)

    private fun scrollFar(): ClientMessage = Scroll(-21)

    private fun textEmpty(): ClientMessage = TypeText("")

    private fun textLong(): ClientMessage = TypeText("x".repeat(257))
}
