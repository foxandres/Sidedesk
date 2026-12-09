package app.sidedesk;

import android.app.admin.DevicePolicyManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.os.Build;
import android.provider.Settings;
import android.webkit.JavascriptInterface;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * What the pages (the setup page inside the app, and the panel) may ask the app.
 * Slow calls run in the background and answer by calling a JavaScript function: window[callback](json).
 */
final class Bridge {
    private final MainActivity a;
    private final android.webkit.WebView web;
    private String pairIp, pairId, pairName;
    private int pairPort;

    Bridge(MainActivity a, android.webkit.WebView web) { this.a = a; this.web = web; }

    private void answer(String cb, Object json) {
        final String f = cb.replaceAll("[^\\w]", "");
        final String js = "window." + f + "&&window." + f + "(" + json + ")";
        a.runOnUiThread(() -> web.evaluateJavascript(js, null));
    }

    /** State for the setup page. */
    @JavascriptInterface
    public String info() {
        try {
            JSONObject j = new JSONObject();
            LinkService.ensure(a);           // the setup page asks every few seconds while it waits for the PC
            j.put("paired", Prefs.token(a) != null);
            j.put("rejected", LinkService.rejected);
            j.put("pc", Prefs.pcName(a));
            j.put("connected", LinkService.base != null && LinkService.present);
            j.put("via", LinkService.base == null ? "" : LinkService.base.contains(Net.LOOPBACK) ? "usb" : "wifi");
            j.put("admin", admin());
            j.put("home", isHome());
            android.os.PowerManager pm = (android.os.PowerManager) a.getSystemService(Context.POWER_SERVICE);
            j.put("battery_ok", pm == null || pm.isIgnoringBatteryOptimizations(a.getPackageName()));
            j.put("usbDebug", Settings.Global.getInt(a.getContentResolver(), Settings.Global.ADB_ENABLED, 0) == 1);
            j.put("android", Build.VERSION.RELEASE);
            j.put("sdk", Build.VERSION.SDK_INT);
            j.put("version", BuildConfigHolder.VERSION);
            j.put("lang", java.util.Locale.getDefault().getLanguage());
            LinkService s = LinkService.get();
            j.put("root", Root.available());
            if (s != null) {
                j.put("limitSupported", s.limit().supported());
                j.put("limit", s.limit().enabled());
                j.put("battery", s.level());
            }
            return j.toString();
        } catch (Exception e) {
            return "{}";
        }
    }

    /** Looks for PCs: through the cable and on the network. Answers [{name, ip, port, via}]. */
    @JavascriptInterface
    public void discover(final String cb) {
        new Thread(() -> {
            JSONArray out = new JSONArray();
            try {
                JSONObject h = Net.hello(Net.LOOPBACK, 8770, null, 1200);
                if (h != null) out.put(new JSONObject().put("name", h.optString("name")).put("ip", Net.LOOPBACK).put("port", 8770).put("via", "usb"));
                JSONArray n = Net.toArray(Net.discover(1500));
                for (int i = 0; i < n.length(); i++) out.put(n.getJSONObject(i).put("via", "wifi"));
            } catch (Exception ignored) {
            }
            answer(cb, out);
        }).start();
    }

    /** Typed address, for networks that block the search. */
    @JavascriptInterface
    public void probe(final String ip, final String cb) {
        new Thread(() -> {
            JSONObject h = Net.hello(ip.trim(), 8770, null, 3000);
            try {
                answer(cb, h == null ? "null" : new JSONObject().put("name", h.optString("name")).put("ip", ip.trim()).put("port", 8770).put("via", "wifi"));
            } catch (Exception e) {
                answer(cb, "null");
            }
        }).start();
    }

    /** Step 1: the PC shows a code. Answers {ok}. */
    @JavascriptInterface
    public void pairStart(final String ip, final int port, final String name, final String cb) {
        new Thread(() -> {
            try {
                JSONObject r = new JSONObject(Net.http("POST", Net.base(ip, port) + "/api/pair/start", null,
                        new JSONObject().put("name", Build.MODEL).toString(), 5000));
                pairIp = ip; pairPort = port; pairName = name; pairId = r.getString("id");
                answer(cb, "{\"ok\":true}");
            } catch (Exception e) {
                answer(cb, "{\"ok\":false}");
            }
        }).start();
    }

    /** Step 2: the code typed on the tablet. Answers {ok}. */
    @JavascriptInterface
    public void pairFinish(final String code, final String cb) {
        new Thread(() -> {
            try {
                JSONObject r = new JSONObject(Net.http("POST", Net.base(pairIp, pairPort) + "/api/pair/finish", null,
                        new JSONObject().put("id", pairId).put("code", code).toString(), 5000));
                String token = r.getString("token");
                // through the cable the address is 127.0.0.1: remember the Wi-Fi one too if the network answers
                String ip = pairIp;
                if (Net.LOOPBACK.equals(ip)) {
                    for (java.util.Map.Entry<String, JSONObject> e : Net.discover(1500).entrySet())
                        if (pairName.equals(e.getValue().optString("name"))) ip = e.getKey();
                }
                Prefs.paired(a, token, ip, pairPort, pairName);
                LinkService.rejected = false;
                LinkService.base = null;
                LinkService.start(a);
                answer(cb, "{\"ok\":true}");
            } catch (Exception e) {
                answer(cb, "{\"ok\":false}");
            }
        }).start();
    }

    @JavascriptInterface
    public void unpair() {
        final String b = LinkService.base, t = Prefs.token(a);
        new Thread(() -> { try { if (b != null) Net.http("POST", b + "/api/forget", t, "{}", 3000); } catch (Exception ignored) { } }).start();
        Prefs.forget(a);
        LinkService.rejected = false;
        LinkService.base = null;
        LinkService.present = false;
        a.runOnUiThread(a::restartSetup);
    }

    /** Back to the panel from the setup page. */
    @JavascriptInterface
    public void closeSetup() {
        a.runOnUiThread(a::onBackPressed);
    }

    /** From the panel: open the app's own settings. */
    @JavascriptInterface
    public void openSetup() {
        a.runOnUiThread(a::openSetup);
    }

    @JavascriptInterface
    public void requestAdmin() {
        a.runOnUiThread(() -> {
            Intent i = new Intent(DevicePolicyManager.ACTION_ADD_DEVICE_ADMIN);
            i.putExtra(DevicePolicyManager.EXTRA_DEVICE_ADMIN, new ComponentName(a, AdminReceiver.class));
            i.putExtra(DevicePolicyManager.EXTRA_ADD_EXPLANATION, a.getString(R.string.admin_description));
            a.startActivity(i);
        });
    }

    @JavascriptInterface
    public void openDeveloperSettings() {
        a.runOnUiThread(() -> {
            try { a.startActivity(new Intent(Settings.ACTION_APPLICATION_DEVELOPMENT_SETTINGS)); }
            catch (Exception e) { a.startActivity(new Intent(Settings.ACTION_DEVICE_INFO_SETTINGS)); }
        });
    }

    @JavascriptInterface
    public void openHomeSettings() {
        a.runOnUiThread(() -> {
            try { a.startActivity(new Intent(Settings.ACTION_HOME_SETTINGS)); }
            catch (Exception e) { a.startActivity(new Intent(Settings.ACTION_SETTINGS)); }
        });
    }

    @JavascriptInterface
    public void setChargeLimit(final boolean on) {
        new Thread(() -> {
            LinkService s = LinkService.get();
            if (s != null) { s.limit().setEnabled(on, s.level()); s.postStatus(); }
        }).start();
    }

    @JavascriptInterface
    public String version() { return BuildConfigHolder.VERSION; }

    /** Reads (body null) or changes the PC's settings. Answers the settings JSON, or null. */
    @JavascriptInterface
    public void pcSettings(final String body, final String cb) {
        new Thread(() -> {
            String base = LinkService.base, token = Prefs.token(a);
            String out = "null";
            try {
                if (base != null && token != null) {
                    if (body != null && !body.isEmpty()) Net.http("POST", base + "/api/settings", token, body, 4000);
                    out = new JSONObject(Net.http("GET", base + "/api/settings", token, null, 4000)).toString();
                }
            } catch (Exception ignored) {
            }
            answer(cb, out);
        }).start();
    }

    /** Places matching a name, for choosing the weather city (the PC asks Open-Meteo). Answers a list, or null. */
    @JavascriptInterface
    public void pcPlaces(final String q, final String cb) {
        new Thread(() -> {
            String base = LinkService.base, token = Prefs.token(a);
            String out = "null";
            try {
                if (base != null && token != null && q != null && !q.trim().isEmpty())
                    out = new JSONArray(Net.http("GET", base + "/api/places?q=" + java.net.URLEncoder.encode(q.trim(), "UTF-8"), token, null, 12000)).toString();
            } catch (Exception ignored) {
            }
            answer(cb, out);
        }).start();
    }

    private boolean admin() {
        DevicePolicyManager d = (DevicePolicyManager) a.getSystemService(Context.DEVICE_POLICY_SERVICE);
        return d != null && d.isAdminActive(new ComponentName(a, AdminReceiver.class));
    }

    private boolean isHome() {
        ResolveInfo r = a.getPackageManager().resolveActivity(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME),
                PackageManager.MATCH_DEFAULT_ONLY);
        return r != null && r.activityInfo != null && a.getPackageName().equals(r.activityInfo.packageName);
    }
}
