package id.my.labfabrikasiitb.tptrfid

import android.Manifest
import android.annotation.SuppressLint
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.net.Uri
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.webkit.CookieManager
import android.webkit.PermissionRequest
import android.webkit.RenderProcessGoneDetail
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.addCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature

/**
 * A WebView on the existing HTTPS site. The site (behind Cloudflare Access)
 * does login, CSRF and every page; this Activity only adds the NFC bridge,
 * camera/file-chooser plumbing for the app origin, back, and an offline view.
 */
class MainActivity : ComponentActivity() {
    private val nav = TrustedNavigation(BuildConfig.APP_ORIGIN, BuildConfig.ACCESS_ORIGIN)
    private lateinit var web: WebView
    private lateinit var offline: View
    private lateinit var bridge: NfcBridge

    private var fileCallback: ValueCallback<Array<Uri>>? = null
    private val pickFile = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { r ->
        fileCallback?.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(r.resultCode, r.data))
        fileCallback = null
    }

    private var cameraRequest: PermissionRequest? = null
    private val askCamera = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        cameraRequest?.let { if (granted) it.grant(arrayOf(PermissionRequest.RESOURCE_VIDEO_CAPTURE)) else it.deny() }
        cameraRequest = null
    }

    private var rendererGone = false

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        WebView.setWebContentsDebuggingEnabled(BuildConfig.DEBUG)

        web = WebView(this)
        offline = offlineView()
        val root = FrameLayout(this).apply {
            addView(web, MATCH_PARENT, MATCH_PARENT)
            addView(offline, MATCH_PARENT, MATCH_PARENT)
        }
        // targetSdk 35 draws edge to edge: keep the site clear of the status/navigation bars and keyboard.
        ViewCompat.setOnApplyWindowInsetsListener(root) { v, insets ->
            val i = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.ime())
            v.setPadding(i.left, i.top, i.right, i.bottom)
            WindowInsetsCompat.CONSUMED
        }
        setContentView(root)

        web.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            allowContentAccess = false
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            safeBrowsingEnabled = true
            setGeolocationEnabled(false)
            setSupportMultipleWindows(false) // target=_blank / window.open load here and pass the same URL policy
        }
        CookieManager.getInstance().setAcceptCookie(true)
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, false)

        bridge = NfcBridge(nav.app, AndroidNfcHardware(this), MainScheduler())
        // No fallback to addJavascriptInterface: without this feature the page simply sees no native NFC.
        if (WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) {
            WebViewCompat.addWebMessageListener(web, "TptNative", setOf(nav.app)) { _, message, origin, isMainFrame, reply ->
                bridge.onMessage(message.data, origin.toString(), isMainFrame) { reply.postMessage(it) }
            }
        }

        web.webViewClient = Client()
        web.webChromeClient = Chrome()
        web.setDownloadListener { _, _, _, _, _ ->
            // shortcut: no in-app downloads (blob exports, recordings); add a scoped handler if admins need them in the app.
            Toast.makeText(this, R.string.download_unsupported, Toast.LENGTH_LONG).show()
        }

        onBackPressedDispatcher.addCallback(this) {
            if (web.canGoBack()) {
                web.goBack()
            } else {
                isEnabled = false
                onBackPressedDispatcher.onBackPressed()
            }
        }

        if (savedInstanceState == null || web.restoreState(savedInstanceState) == null) {
            web.loadUrl(nav.app + BuildConfig.START_PATH)
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        if (!rendererGone) web.saveState(outState) // a dead renderer's state would restore a broken page
    }

    override fun onResume() {
        super.onResume()
        web.onResume()
    }

    override fun onPause() {
        bridge.onPause() // never keep the NFC reader on in the background; the page must ask again
        web.onPause()
        CookieManager.getInstance().flush()
        super.onPause()
    }

    override fun onDestroy() {
        bridge.onNavigation()
        fileCallback?.onReceiveValue(null)
        cameraRequest?.deny()
        web.destroy()
        super.onDestroy()
    }

    private fun offlineView(): View = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        gravity = Gravity.CENTER
        setPadding(48, 48, 48, 48)
        setBackgroundColor(0xFFFFFFFF.toInt())
        visibility = View.GONE
        addView(TextView(context).apply {
            setText(R.string.offline)
            gravity = Gravity.CENTER
            textSize = 16f
        })
        addView(Button(context).apply {
            setText(R.string.retry)
            setOnClickListener {
                offline.visibility = View.GONE
                if (nav.isAllowed(web.url)) web.reload() else web.loadUrl(nav.app + BuildConfig.START_PATH)
            }
        })
    }

    private fun openExternal(uri: Uri) {
        try {
            startActivity(Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE))
        } catch (e: ActivityNotFoundException) {
            // nothing can open it: stay on the current page
        }
    }

    private inner class Client : WebViewClient() {
        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
            if (!request.isForMainFrame) return false // subframes never get the bridge (main-frame + origin check)
            val url = request.url.toString()
            if (nav.isAllowed(url)) return false
            // Other HTTPS links open in the browser, only when the user tapped them. Everything else is blocked.
            if (request.hasGesture() && TrustedNavigation.originOf(url) != null) openExternal(request.url)
            return true
        }

        override fun onPageStarted(view: WebView, url: String?, favicon: Bitmap?) {
            bridge.onNavigation()
            offline.visibility = View.GONE
        }

        override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
            if (request.isForMainFrame) {
                bridge.onNavigation()
                offline.visibility = View.VISIBLE
            }
        }

        override fun onReceivedHttpError(view: WebView, request: WebResourceRequest, errorResponse: WebResourceResponse) {
            // Cloudflare 502/530 while the tunnel or the Jetson is down.
            if (request.isForMainFrame && errorResponse.statusCode >= 500) {
                bridge.onNavigation()
                offline.visibility = View.VISIBLE
            }
        }

        override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
            bridge.onNavigation()
            rendererGone = true
            recreate()
            return true
        }
    }

    private inner class Chrome : WebChromeClient() {
        override fun onPermissionRequest(request: PermissionRequest) {
            val videoOnly = request.resources.toList() == listOf(PermissionRequest.RESOURCE_VIDEO_CAPTURE)
            if (!videoOnly || !nav.isApp(request.origin.toString()) || !nav.isApp(web.url)) {
                request.deny()
                return
            }
            if (checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
                request.grant(request.resources)
            } else {
                cameraRequest?.deny()
                cameraRequest = request
                askCamera.launch(Manifest.permission.CAMERA)
            }
        }

        override fun onPermissionRequestCanceled(request: PermissionRequest) {
            if (cameraRequest === request) cameraRequest = null
        }

        override fun onShowFileChooser(
            view: WebView,
            callback: ValueCallback<Array<Uri>>,
            params: FileChooserParams,
        ): Boolean {
            if (!nav.isApp(web.url)) return false
            fileCallback?.onReceiveValue(null)
            fileCallback = callback
            try {
                pickFile.launch(params.createIntent())
            } catch (e: ActivityNotFoundException) {
                fileCallback = null
                callback.onReceiveValue(null)
            }
            return true
        }
    }
}
