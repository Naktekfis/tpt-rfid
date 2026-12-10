package id.my.labfabrikasiitb.tptrfid

/**
 * Exact-origin checks for the WebView. Only HTTPS, exact host and port; no
 * prefix or suffix matching. Pure Kotlin so it runs in plain unit tests.
 */
class TrustedNavigation(appOrigin: String, accessOrigin: String) {
    val app: String = requireNotNull(originOf(appOrigin)) { "bad app origin" }
    val access: String = requireNotNull(originOf(accessOrigin)) { "bad access origin" }

    /** The app itself: the only origin that gets the NFC bridge, camera and file chooser. */
    fun isApp(url: String?): Boolean = originOf(url) == app

    /** May load as a top-level page in the WebView (the app, or Cloudflare Access login). */
    fun isAllowed(url: String?): Boolean = originOf(url).let { it == app || it == access }

    companion object {
        private val SCHEME_AUTHORITY = Regex("^([A-Za-z][A-Za-z0-9+.-]*)://([^/?#]*)")
        private val HOST = Regex("^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*$")

        /** "https://host[:port]" (default port dropped, host lowercased), or null if not plain HTTPS. */
        fun originOf(url: String?): String? {
            val m = SCHEME_AUTHORITY.find(url ?: return null) ?: return null
            if (!m.groupValues[1].equals("https", ignoreCase = true)) return null
            val authority = m.groupValues[2]
            if ('@' in authority || '\\' in authority) return null
            val colon = authority.lastIndexOf(':')
            val host = (if (colon >= 0) authority.substring(0, colon) else authority).lowercase()
            val port = if (colon >= 0) authority.substring(colon + 1).toIntOrNull() ?: return null else 443
            if (!HOST.matches(host) || port !in 1..65535) return null
            return if (port == 443) "https://$host" else "https://$host:$port"
        }
    }
}
