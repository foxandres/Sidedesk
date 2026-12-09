package app.sidedesk;

import android.app.AlertDialog;
import android.provider.Settings;
import android.os.PowerManager;
import android.net.Uri;
import android.content.Intent;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.graphics.Color;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.JsResult;
import android.webkit.WebChromeClient;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONObject;

/**
 * One full-screen WebView. Not paired yet (or PC not found): the setup page inside the app.
 * Paired and connected: the panel served by the PC. The screen stays on only while the PC is there.
 */
public class MainActivity extends Activity implements LinkService.Listener {
    static final String SETUP = "file:///android_asset/setup.html";

    private WebView web;
    private String shown;            // base URL of the panel being shown, or null when showing the setup page
    private boolean wantSetup;       // the user opened the settings from the panel

    @SuppressLint({"SetJavaScriptEnabled", "AddJavascriptInterface"})
    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        Window w = getWindow();
        w.addFlags(WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED | WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON);
        if (Build.VERSION.SDK_INT >= 27) { setShowWhenLocked(true); setTurnScreenOn(true); }
        w.setBackgroundDrawable(null);
        // if the bars come back for any reason (keyboard, lock screen, a swipe), hide them again shortly after
        w.getDecorView().setOnSystemUiVisibilityChangeListener(v -> {
            if ((v & View.SYSTEM_UI_FLAG_HIDE_NAVIGATION) == 0) w.getDecorView().postDelayed(this::immersive, 2000);
        });
        web = new WebView(this);
        web.setBackgroundColor(Color.BLACK);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setTextZoom(100);
        s.setUseWideViewPort(true);              // honour the page's viewport: CSS width = screen width
        s.setLoadWithOverviewMode(false);
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setAllowFileAccess(true);              // only for the setup page inside the app
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);
        web.addJavascriptInterface(new Bridge(this, web), "SidedeskApp");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (r.isForMainFrame() && shown != null) { shown = null; showSetup(); }
            }
        });
        // without this, confirm() in the pages answers "no" at once and shows nothing (Forget, Disconnect...)
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onJsConfirm(WebView v, String url, String message, JsResult r) {
                new AlertDialog.Builder(MainActivity.this)
                        .setMessage(message)
                        .setPositiveButton(android.R.string.ok, (d, i) -> r.confirm())
                        .setNegativeButton(android.R.string.cancel, (d, i) -> r.cancel())
                        .setOnCancelListener(d -> r.cancel())
                        .show();
                return true;
            }

            @Override
            public boolean onJsAlert(WebView v, String url, String message, JsResult r) {
                new AlertDialog.Builder(MainActivity.this)
                        .setMessage(message)
                        .setPositiveButton(android.R.string.ok, (d, i) -> r.confirm())
                        .setOnCancelListener(d -> r.confirm())
                        .show();
                return true;
            }
        });
        setContentView(web);
        immersive();
        LinkService.start(this);
        showSetup();
    }

    @Override
    protected void onResume() {
        super.onResume();
        immersive();
        web.postDelayed(this::immersive, 400);     // Android 8 sometimes brings the bars back right after resuming
        LinkService.setListener(this);
        LinkService.ensure(this);
        askBattery();
    }

    /**
     * Once: ask Android to leave Sidedesk out of battery saving. Without it, after hours with the screen off
     * the tablet stops looking for the PC, and does not come back on when the PC starts.
     */
    private void askBattery() {
        if (Prefs.token(this) == null || Prefs.get(this).getBoolean("asked_battery", false)) return;
        PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
        if (pm == null || pm.isIgnoringBatteryOptimizations(getPackageName())) return;
        Prefs.get(this).edit().putBoolean("asked_battery", true).apply();
        try {
            @SuppressLint("BatteryLife")
            Intent i = new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:" + getPackageName()));
            startActivity(i);
        } catch (Exception ignored) {
        }
    }

    @Override
    protected void onDestroy() {
        LinkService.setListener(null);
        web.destroy();
        super.onDestroy();
    }

    @Override
    public void onBackPressed() {
        if (shown == null && LinkService.base != null && LinkService.present && Prefs.token(this) != null) {
            wantSetup = false;
            onLink(LinkService.base, true);
        }
        // otherwise: nothing (it is a panel, not something to leave by accident)
    }

    @Override
    public void onWindowFocusChanged(boolean f) {
        super.onWindowFocusChanged(f);
        if (f) immersive();
    }

    @SuppressWarnings("deprecation")
    private void immersive() {
        if (Build.VERSION.SDK_INT >= 30) {
            WindowInsetsController c = getWindow().getInsetsController();
            if (c != null) {
                c.hide(WindowInsets.Type.systemBars());
                c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            }
        } else {
            getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN
                    | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                    | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
        }
    }

    void showSetup() {
        shown = null;
        keepOn(false);
        if (!SETUP.equals(web.getUrl())) web.loadUrl(SETUP);
        else web.evaluateJavascript("window.refresh&&refresh()", null);
    }

    void openSetup() { wantSetup = true; showSetup(); }

    /** Not paired any more: start the setup page again, on the list of PCs. */
    void restartSetup() {
        wantSetup = false;
        shown = null;
        keepOn(false);
        web.loadUrl(SETUP);
    }

    private void keepOn(boolean on) {
        if (on) getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
    }

    // ------------------------------------------------------------------ LinkService.Listener
    @Override
    public void onLink(String base, boolean present) {
        String token = Prefs.token(this);
        if (base == null || !present || token == null) {
            keepOn(false);
            if (shown != null) showSetup();
            else web.evaluateJavascript("window.refresh&&refresh()", null);
            return;
        }
        keepOn(LinkService.screenWanted);
        if (wantSetup) { web.evaluateJavascript("window.refresh&&refresh()", null); return; }
        if (base.equals(shown)) return;
        CookieManager cm = CookieManager.getInstance();
        cm.setAcceptCookie(true);
        cm.setCookie(base, "sd=" + token + "; path=/");
        cm.flush();
        shown = base;
        web.loadUrl(base + "/");
    }

    @Override
    public void onScreen(boolean on) {
        keepOn(on && LinkService.present);
        web.evaluateJavascript("window.sidedeskScreen&&sidedeskScreen(" + on + ")", null);
    }

    @Override
    public void onNotify(JSONObject n) {
        web.evaluateJavascript("window.sidedeskNotify&&sidedeskNotify(" + n + ")", null);
    }

    @Override
    public void onUnpaired() {
        // the setup page explains it and offers to pair again; if it is already open, only refresh it
        // (reloading would throw the user out of the code screen while pairing)
        wantSetup = false;
        showSetup();
    }
}
