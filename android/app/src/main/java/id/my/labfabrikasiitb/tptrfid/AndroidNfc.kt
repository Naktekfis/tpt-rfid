package id.my.labfabrikasiitb.tptrfid

import android.app.Activity
import android.nfc.NfcAdapter
import android.os.Handler
import android.os.Looper

/** Reader mode on the foreground Activity, only while a scan is requested. UID only: no NDEF, no APDU. */
class AndroidNfcHardware(private val activity: Activity) : NfcHardware {
    private val adapter: NfcAdapter? = NfcAdapter.getDefaultAdapter(activity)

    override fun isAvailable() = adapter != null
    override fun isEnabled() = adapter?.isEnabled == true

    override fun start(onTag: (ByteArray, List<String>) -> Unit): Boolean {
        val nfc = adapter ?: return false
        // KTM and the station PN532 are ISO 14443; SKIP_NDEF_CHECK: we never read card contents.
        val flags = NfcAdapter.FLAG_READER_NFC_A or NfcAdapter.FLAG_READER_NFC_B or
            NfcAdapter.FLAG_READER_SKIP_NDEF_CHECK
        nfc.enableReaderMode(activity, { tag -> onTag(tag.id ?: ByteArray(0), tag.techList.toList()) }, flags, null)
        return true
    }

    override fun stop() {
        try {
            adapter?.disableReaderMode(activity)
        } catch (e: IllegalStateException) {
            // Activity already paused or destroyed: reader mode is off with it.
        }
    }
}

class MainScheduler : Scheduler {
    private val handler = Handler(Looper.getMainLooper())
    override fun post(task: () -> Unit) {
        handler.post(task)
    }

    override fun postDelayed(delayMs: Long, task: () -> Unit): Any =
        Runnable(task).also { handler.postDelayed(it, delayMs) }

    override fun cancel(token: Any) = handler.removeCallbacks(token as Runnable)
}
