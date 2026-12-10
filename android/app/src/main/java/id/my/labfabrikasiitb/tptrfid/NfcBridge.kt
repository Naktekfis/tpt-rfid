package id.my.labfabrikasiitb.tptrfid

import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject

/** Card hardware as the bridge sees it; the Android one is [AndroidNfcHardware]. */
interface NfcHardware {
    fun isAvailable(): Boolean
    fun isEnabled(): Boolean

    /** Start reader mode; [onTag] may run on any thread. False if it could not start. */
    fun start(onTag: (uid: ByteArray, technologies: List<String>) -> Unit): Boolean
    fun stop()
}

/** Main-thread scheduling (a Handler on Android, a fake clock in tests). */
interface Scheduler {
    fun post(task: () -> Unit)
    fun postDelayed(delayMs: Long, task: () -> Unit): Any
    fun cancel(token: Any)
}

/**
 * Native side of bridge protocol v1 (android/BRIDGE.md). All calls on
 * the main thread. One scan at a time, exactly one terminal reply per scan.
 * Messages from any other origin or from a subframe are dropped unanswered.
 */
class NfcBridge(
    private val appOrigin: String,
    private val hardware: NfcHardware,
    private val scheduler: Scheduler,
) {
    private class Scan(val id: String, val generation: Int, val reply: (String) -> Unit) {
        var timeout: Any? = null
    }

    private var generation = 0
    private var active: Scan? = null

    val scanning: Boolean get() = active != null

    fun onMessage(raw: String?, sourceOrigin: String?, isMainFrame: Boolean, reply: (String) -> Unit) {
        if (!isMainFrame || TrustedNavigation.originOf(sourceOrigin) != appOrigin) return
        val msg = try {
            if (raw == null || raw.length > MAX_MESSAGE) null else JSONObject(raw)
        } catch (e: JSONException) {
            null
        }
        val id = msg?.opt("id") as? String
        if (msg == null || msg.opt("v") != VERSION || id == null || !ID.matches(id)) {
            reply(error(if (id != null && ID.matches(id)) id else null, "INVALID_REQUEST", "Malformed request"))
            return
        }
        val params = msg.opt("params") ?: JSONObject()
        if (params !is JSONObject) {
            reply(error(id, "INVALID_REQUEST", "params must be an object"))
            return
        }
        when (msg.opt("method")) {
            "bridge.info" -> reply(ok(id, JSONObject().put("version", VERSION).put("methods", JSONArray(METHODS))))
            "nfc.isAvailable" -> reply(ok(id, JSONObject().put("available", hardware.isAvailable())))
            "nfc.isEnabled" -> reply(ok(id, JSONObject().put("enabled", hardware.isAvailable() && hardware.isEnabled())))
            "nfc.scan" -> scan(id, params, reply)
            "nfc.cancel" -> {
                val scan = active
                val hit = scan != null && scan.id == params.opt("requestId")
                if (hit) finish(scan!!, error(scan.id, "CANCELLED", "Scan cancelled"))
                reply(ok(id, JSONObject().put("cancelled", hit)))
            }
            else -> reply(error(id, "INVALID_REQUEST", "Unknown method"))
        }
    }

    /** The page went away (navigation, reload, auth redirect): stop without replying to the new document. */
    fun onNavigation() {
        generation += 1
        active?.let { drop(it) }
    }

    /** The app left the foreground: the page is still there, so tell it the scan was cancelled. */
    fun onPause() {
        active?.let { finish(it, error(it.id, "CANCELLED", "App left the foreground")) }
    }

    private fun scan(id: String, params: JSONObject, reply: (String) -> Unit) {
        val timeout = params.opt("timeoutMs") ?: DEFAULT_TIMEOUT_MS
        if (timeout !is Int || timeout !in MIN_TIMEOUT_MS..MAX_TIMEOUT_MS) {
            reply(error(id, "INVALID_REQUEST", "timeoutMs out of range"))
            return
        }
        when {
            active != null -> return reply(error(id, "BUSY", "Another scan is running"))
            !hardware.isAvailable() -> return reply(error(id, "UNSUPPORTED", "This phone has no NFC"))
            !hardware.isEnabled() -> return reply(error(id, "NFC_DISABLED", "NFC is disabled"))
        }
        val scan = Scan(id, generation, reply)
        active = scan
        val started = try {
            hardware.start { uid, tech -> scheduler.post { onTag(scan, uid, tech) } }
        } catch (e: IllegalStateException) {
            false // reader mode needs a resumed Activity
        }
        if (!started) {
            finish(scan, error(id, "INTERNAL_ERROR", "NFC reader could not start"))
            return
        }
        scan.timeout = scheduler.postDelayed(timeout.toLong()) {
            if (active === scan) finish(scan, error(id, "TIMEOUT", "No card within timeoutMs"))
        }
    }

    private fun onTag(scan: Scan, uid: ByteArray, technologies: List<String>) {
        if (active !== scan || scan.generation != generation) return // stale: cancelled, timed out or navigated
        val text = formatUid(uid)
        finish(
            scan,
            if (text == null) error(scan.id, "INVALID_UID", "Card UID is not 4, 7 or 10 bytes")
            else ok(scan.id, JSONObject().put("uid", text).put("technologies", JSONArray(technologies))),
        )
    }

    private fun finish(scan: Scan, response: String) {
        drop(scan)
        scan.reply(response)
    }

    private fun drop(scan: Scan) {
        scan.timeout?.let { scheduler.cancel(it) }
        active = null
        hardware.stop()
    }

    companion object {
        const val VERSION = 1
        const val MAX_MESSAGE = 4096
        const val DEFAULT_TIMEOUT_MS = 30_000
        const val MIN_TIMEOUT_MS = 1_000
        const val MAX_TIMEOUT_MS = 120_000
        val METHODS = listOf("bridge.info", "nfc.isAvailable", "nfc.isEnabled", "nfc.scan", "nfc.cancel")
        private val ID = Regex("^[A-Za-z0-9_-]{1,64}$")

        /** "04:A1:B2:C3" in tag byte order, like Web NFC serialNumber; null unless 4, 7 or 10 bytes (normalize_uid). */
        fun formatUid(uid: ByteArray): String? =
            if (uid.size !in setOf(4, 7, 10)) null
            else uid.joinToString(":") { "%02X".format(it.toInt() and 0xFF) }

        private fun ok(id: String, result: JSONObject) =
            JSONObject().put("v", VERSION).put("id", id).put("ok", true).put("result", result).toString()

        private fun error(id: String?, code: String, message: String) =
            JSONObject().put("v", VERSION).put("id", id ?: JSONObject.NULL).put("ok", false)
                .put("error", JSONObject().put("code", code).put("message", message)).toString()
    }
}
