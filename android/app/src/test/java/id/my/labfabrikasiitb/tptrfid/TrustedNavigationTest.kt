package id.my.labfabrikasiitb.tptrfid

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class TrustedNavigationTest {
    private val nav = TrustedNavigation("https://app.example.test", "https://team.example-access.test")

    @Test
    fun allowsOnlyTheTwoExactOrigins() {
        assertTrue(nav.isAllowed("https://app.example.test/admin"))
        assertTrue(nav.isAllowed("https://APP.example.test:443/x?y=1#z"))
        assertTrue(nav.isAllowed("https://team.example-access.test/cdn-cgi/access/login/app.example.test?kid=a&meta=b"))
        assertTrue(nav.isApp("https://app.example.test"))
        assertFalse(nav.isApp("https://team.example-access.test/"))
    }

    @Test
    fun rejectsLookalikesAndOtherSchemes() {
        listOf(
            "http://app.example.test/admin",
            "https://app.example.test.evil.test/",
            "https://evil.test/https://app.example.test",
            "https://app.example.test@evil.test/",
            "https://evil.test\\@app.example.test/",
            "https://app.example.test:8443/",
            "https://app.example.test:/",
            "https://sub.app.example.test/",
            "javascript:alert(1)",
            "file:///sdcard/x.html",
            "intent://scan/#Intent;scheme=zxing;end",
            "content://x/y",
            "about:blank",
            "",
            null,
        ).forEach { assertFalse(it ?: "null", nav.isAllowed(it)) }
    }

    @Test
    fun originNormalisation() {
        assertEquals("https://a.test", TrustedNavigation.originOf("HTTPS://A.test/p"))
        assertEquals("https://a.test:8443", TrustedNavigation.originOf("https://a.test:8443"))
        assertNull(TrustedNavigation.originOf("https://a.test:99999/"))
        assertNull(TrustedNavigation.originOf("https:///path"))
    }
}
