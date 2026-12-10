package id.my.labfabrikasiitb.tptrfid

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

private const val APP = "https://app.example.test"

class FakeHardware : NfcHardware {
    var available = true
    var enabled = true
    var startResult = true
    var running = false
    var starts = 0
    var onTag: ((ByteArray, List<String>) -> Unit)? = null
    override fun isAvailable() = available
    override fun isEnabled() = enabled
    override fun start(onTag: (ByteArray, List<String>) -> Unit): Boolean {
        starts += 1
        this.onTag = onTag
        running = startResult
        return startResult
    }

    override fun stop() {
        running = false
    }

    fun tap(vararg bytes: Int) = onTag!!(ByteArray(bytes.size) { bytes[it].toByte() }, listOf("android.nfc.tech.NfcA"))
}

class FakeScheduler : Scheduler {
    val posted = mutableListOf<() -> Unit>()
    val delayed = mutableMapOf<Any, () -> Unit>()
    override fun post(task: () -> Unit) {
        posted += task
    }

    override fun postDelayed(delayMs: Long, task: () -> Unit): Any = Any().also { delayed[it] = task }
    override fun cancel(token: Any) {
        delayed.remove(token)
    }

    fun runPosted() = posted.toList().also { posted.clear() }.forEach { it() }
    fun fireTimeouts() = delayed.values.toList().also { delayed.clear() }.forEach { it() }
}

class NfcBridgeTest {
    private val hw = FakeHardware()
    private val clock = FakeScheduler()
    private val bridge = NfcBridge(APP, hw, clock)
    private val replies = mutableListOf<JSONObject>()

    private fun send(json: String, origin: String = APP, mainFrame: Boolean = true) =
        bridge.onMessage(json, origin, mainFrame) { replies += JSONObject(it) }

    private fun scan(id: String = "r1", extra: String = "") =
        send("""{"v":1,"id":"$id","method":"nfc.scan","params":{$extra}}""")

    private fun last() = replies.last()
    private fun code(r: JSONObject = last()) = r.getJSONObject("error").getString("code")

    @Test
    fun untrustedOriginOrSubframeGetsNoAnswer() {
        send("""{"v":1,"id":"a","method":"bridge.info","params":{}}""", origin = "https://evil.test")
        send("""{"v":1,"id":"a","method":"bridge.info","params":{}}""", origin = "https://app.example.test.evil.test")
        send("""{"v":1,"id":"a","method":"bridge.info","params":{}}""", origin = "http://app.example.test")
        send("""{"v":1,"id":"a","method":"nfc.scan","params":{}}""", mainFrame = false)
        assertTrue(replies.isEmpty())
        assertEquals(0, hw.starts)
    }

    @Test
    fun malformedAndUnknownFailClosed() {
        send("not json")
        assertEquals("INVALID_REQUEST", code())
        assertTrue(last().isNull("id"))
        send("""{"v":2,"id":"a","method":"bridge.info"}""")
        assertEquals("INVALID_REQUEST", code())
        send("""{"v":1,"id":"a b","method":"bridge.info"}""")
        assertEquals("INVALID_REQUEST", code())
        send("""{"v":1,"id":"a","method":"nfc.write","params":{}}""")
        assertEquals("INVALID_REQUEST", code())
        assertEquals("a", last().getString("id"))
        send("""{"v":1,"id":"a","method":"nfc.scan","params":[]}""")
        assertEquals("INVALID_REQUEST", code())
        send("""{"v":1,"id":"a","method":"bridge.info","pad":"${"x".repeat(5000)}"}""")
        assertEquals("INVALID_REQUEST", code())
        scan(extra = "\"timeoutMs\":500")
        assertEquals("INVALID_REQUEST", code())
        scan(extra = "\"timeoutMs\":120001")
        assertEquals("INVALID_REQUEST", code())
        assertEquals(0, hw.starts)
    }

    @Test
    fun infoAndState() {
        send("""{"v":1,"id":"i","method":"bridge.info","params":{}}""")
        assertEquals(1, last().getJSONObject("result").getInt("version"))
        hw.enabled = false
        send("""{"v":1,"id":"e","method":"nfc.isEnabled"}""")
        assertFalse(last().getJSONObject("result").getBoolean("enabled"))
        hw.available = false
        send("""{"v":1,"id":"a","method":"nfc.isAvailable"}""")
        assertFalse(last().getJSONObject("result").getBoolean("available"))
    }

    @Test
    fun scanSucceedsOnceAndStopsTheReader() {
        scan()
        assertTrue(hw.running)
        hw.tap(0x04, 0xA1, 0xB2, 0xC3, 0xD4, 0xE5, 0x06)
        hw.tap(0xFF, 0x4E, 0x8E, 0xF9) // second tap before the main thread ran: dropped
        assertTrue(replies.isEmpty())
        clock.runPosted()
        assertEquals(1, replies.size)
        val r = last()
        assertTrue(r.getBoolean("ok"))
        assertEquals("r1", r.getString("id"))
        assertEquals("04:A1:B2:C3:D4:E5:06", r.getJSONObject("result").getString("uid"))
        assertEquals("android.nfc.tech.NfcA", r.getJSONObject("result").getJSONArray("technologies").getString(0))
        assertFalse(hw.running)
        assertTrue(clock.delayed.isEmpty())
        clock.fireTimeouts()
        assertEquals(1, replies.size)
    }

    @Test
    fun oneScanAtATime() {
        scan("r1")
        scan("r1")
        assertEquals("BUSY", code())
        scan("r2")
        assertEquals("BUSY", code())
        assertEquals(1, hw.starts)
    }

    @Test
    fun timeoutCancelAndPauseEndTheScan() {
        scan("t")
        clock.fireTimeouts()
        assertEquals("TIMEOUT", code())
        assertFalse(hw.running)

        scan("c")
        send("""{"v":1,"id":"x","method":"nfc.cancel","params":{"requestId":"other"}}""")
        assertFalse(last().getJSONObject("result").getBoolean("cancelled"))
        assertTrue(hw.running)
        send("""{"v":1,"id":"x2","method":"nfc.cancel","params":{"requestId":"c"}}""")
        assertEquals("CANCELLED", code(replies[replies.size - 2]))
        assertTrue(last().getJSONObject("result").getBoolean("cancelled"))
        assertFalse(hw.running)

        scan("p")
        bridge.onPause()
        assertEquals("CANCELLED", code())
        assertFalse(hw.running)
        assertTrue(clock.delayed.isEmpty())
    }

    @Test
    fun navigationDropsTheScanSilently() {
        scan()
        hw.tap(0x04, 0x01, 0x02, 0x03)
        bridge.onNavigation()
        clock.runPosted()
        assertTrue(replies.isEmpty())
        assertFalse(hw.running)
        assertFalse(bridge.scanning)
    }

    @Test
    fun refusalsWithoutStartingTheReader() {
        hw.enabled = false
        scan()
        assertEquals("NFC_DISABLED", code())
        hw.available = false
        scan()
        assertEquals("UNSUPPORTED", code())
        assertEquals(0, hw.starts)
        hw.available = true
        hw.enabled = true
        hw.startResult = false
        scan()
        assertEquals("INTERNAL_ERROR", code())
        assertFalse(bridge.scanning)
    }

    @Test
    fun oddUidLengthIsRejected() {
        scan()
        hw.tap(1, 2, 3, 4, 5, 6, 7, 8) // 8 bytes (e.g. ISO 15693): not a KTM UID
        clock.runPosted()
        assertEquals("INVALID_UID", code())
        assertFalse(hw.running)
    }

    @Test
    fun formatUidKeepsByteOrderAndLeadingZeros() {
        assertEquals("00:0A:FF:10", NfcBridge.formatUid(byteArrayOf(0, 10, -1, 16)))
        assertEquals(null, NfcBridge.formatUid(ByteArray(0)))
    }
}
