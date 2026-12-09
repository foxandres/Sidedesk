package app.sidedesk;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.app.admin.DevicePolicyManager;
import android.content.BroadcastReceiver;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.net.wifi.WifiManager;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.os.VibrationEffect;
import android.os.Vibrator;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.Map;

/**
 * Keeps Sidedesk connected to the PC, even with the screen off:
 * finds the PC (cable first, then the last known address, then asks the network), waits for its orders
 * (screen on/off, vibrate, charge limit) and tells it about the battery.
 * If the PC disappears (power cut, crash), the screen turns off after a while instead of staying lit all night.
 */
public class LinkService extends Service {
    interface Listener {
        void onLink(String base, boolean present);
        void onScreen(boolean on);
        void onNotify(JSONObject n);
        void onUnpaired();
    }

    static volatile String base;           // "http://ip:port" of the PC, or null
    static volatile boolean present;       // the PC answered in the last ~45 s
    static volatile boolean screenWanted = true;
    static volatile boolean rejected;      // our PC answers but says it does not know this tablet (the pairing is kept)
    private static Listener listener;
    private static LinkService self;

    private final Handler main = new Handler(Looper.getMainLooper());
    private volatile boolean running;
    private long lastContact, seq;
    private int refused;                   // searches in a row where our PC answered but no longer knows this tablet
    private ChargeLimit limit;
    private WifiManager.WifiLock wifiLock;
    private BroadcastReceiver power;
    private int level = -1;
    private boolean charging, plugged;

    static void setListener(Listener l) {
        listener = l;
        if (l != null) l.onLink(base, present);
    }

    static void start(Context c) {
        Intent s = new Intent(c, LinkService.class);
        if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(s); else c.startService(s);
    }

    static LinkService get() { return self; }

    /** Starts the link again if it is not running: some tablets (Huawei, Xiaomi...) kill it while the screen is off. */
    static void ensure(Context c) {
        if (self == null && Prefs.token(c) != null) {
            try { start(c); } catch (Exception ignored) { }   // not allowed from the background on some versions
        }
    }

    @Override
    public void onCreate() {
        super.onCreate();
        self = this;
        limit = new ChargeLimit(this);
        startForeground(1, note(getString(R.string.notif_searching)));
        WifiManager w = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
        if (w != null) {
            wifiLock = w.createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "sidedesk");
            wifiLock.setReferenceCounted(false);
            wifiLock.acquire();            // so the PC can still reach the tablet with the screen off
        }
        power = new BroadcastReceiver() {
            @Override
            public void onReceive(Context c, Intent i) { onPower(i); }
        };
        IntentFilter f = new IntentFilter(Intent.ACTION_BATTERY_CHANGED);
        f.addAction(Intent.ACTION_POWER_CONNECTED);
        f.addAction(Intent.ACTION_POWER_DISCONNECTED);
        Intent sticky = registerReceiver(power, f);
        if (sticky != null) onPower(sticky);
        running = true;
        new Thread(this::loop, "link").start();
    }

    @Override
    public int onStartCommand(Intent i, int flags, int id) { return START_STICKY; }

    @Override
    public IBinder onBind(Intent i) { return null; }

    @Override
    public void onDestroy() {
        running = false;
        self = null;
        try { unregisterReceiver(power); } catch (Exception ignored) { }
        if (wifiLock != null) wifiLock.release();
        limit.release();
        super.onDestroy();
    }

    // ------------------------------------------------------------------ connection
    private void loop() {
        long wait = 1000;
        while (running) {
            String token = Prefs.token(this);
            if (token == null) { sleep(2000); continue; }
            if (base == null) {
                String b = find(token);
                if (b == null && refused >= 3) {
                    // our PC answers but does not know this tablet. It may be a different copy of Sidedesk for a while
                    // (started from somewhere with other settings), so keep the pairing and keep trying; the setup
                    // page offers to pair again in case the PC really lost its list of tablets.
                    refused = 0;
                    unpaired();
                    sleep(5000);
                    continue;
                }
                if (b == null) {
                    lost();
                    sleep(wait);
                    wait = Math.min(wait * 2, 15000);
                    continue;
                }
                setBase(b);
                postStatus();
            }
            try {
                JSONObject r = new JSONObject(Net.http("GET", base + "/api/device/wait?after=" + seq, token, null, 30000));
                long s = r.optLong("seq", seq);
                JSONArray orders = r.optJSONArray("orders");
                boolean first = !present;
                if (!r.optBoolean("status", true)) postStatus();   // the PC restarted and knows nothing about us
                lastContact = SystemClock.elapsedRealtime();
                wait = 1000;
                if (!present) { present = true; tell(); }
                if (s < seq) seq = s;      // the PC restarted
                if (orders != null && !first) for (int i = 0; i < orders.length(); i++) handle(orders.getJSONObject(i));
                else if (orders != null && first) {
                    // after (re)connecting, only the latest screen order matters
                    JSONObject last = null;
                    for (int i = 0; i < orders.length(); i++) if (orders.getJSONObject(i).has("screen")) last = orders.getJSONObject(i);
                    if (last != null) handle(last);
                }
                seq = s;
            } catch (Net.HttpError e) {
                if (e.code == 401) {       // this PC does not know the tablet (now): look for ours again
                    unpaired();
                    sleep(5000);
                } else {
                    sleep(2000);
                }
            } catch (Exception e) {
                setBase(null);             // look for it again (cable unplugged, Wi-Fi gone, new address...)
                sleep(1000);
            }
        }
    }

    /** Where the PC is now: USB cable first, then the last address, then a search on the network. */
    private String find(String token) {
        int port = Prefs.pcPort(this);
        boolean ours = false;              // our PC answered, but said it does not know this tablet
        JSONObject h = Net.hello(Net.LOOPBACK, port, token, 1500);
        if (h != null && h.optBoolean("paired")) return found(Net.base(Net.LOOPBACK, port));
        ours |= forgotUs(h);
        String ip = Prefs.pcIp(this);
        if (ip != null) {
            h = Net.hello(ip, port, token, 2500);
            if (h != null && h.optBoolean("paired")) return found(Net.base(ip, port));
            ours |= forgotUs(h);
        }
        for (Map.Entry<String, JSONObject> e : Net.discover(1500).entrySet()) {
            int p = e.getValue().optInt("port", port);
            h = Net.hello(e.getKey(), p, token, 2500);
            if (h != null && h.optBoolean("paired")) {
                Prefs.pcMoved(this, e.getKey());   // the router gave the PC a new address
                return found(Net.base(e.getKey(), p));
            }
            ours |= forgotUs(h);
        }
        refused = ours ? refused + 1 : 0;
        return null;
    }

    private String found(String b) {
        refused = 0;
        rejected = false;
        return b;
    }

    /** True if this answer comes from the PC we paired with (same name) and it no longer knows our token. */
    private boolean forgotUs(JSONObject h) {
        if (h == null || h.optBoolean("paired")) return false;
        String name = Prefs.pcName(this);
        return !name.isEmpty() && name.equals(h.optString("name"));
    }

    /**
     * The PC says it does not know this tablet. The pairing is NOT erased (only "Forget" does that): the answer may come
     * from a copy of Sidedesk that is not the usual one, and ours may be back in a moment. The setup page shows why
     * and offers to pair again.
     */
    private void unpaired() {
        rejected = true;
        setBase(null);
        present = false;
        updateNote(getString(R.string.notif_searching));
        tell();
        main.post(() -> { if (listener != null) listener.onUnpaired(); });
    }

    private void setBase(String b) {
        if (b == null ? base == null : b.equals(base)) return;
        base = b;
        if (b != null) {
            seq = 0;
            updateNote(getString(R.string.notif_connected, Prefs.pcName(this)));
        }
        tell();
    }

    /** No PC for a while: let the screen sleep instead of keeping it lit. */
    private void lost() {
        if (!present) return;
        if (SystemClock.elapsedRealtime() - lastContact < 45000) return;
        present = false;
        updateNote(getString(R.string.notif_searching));
        tell();
        screenOff();
    }

    private void tell() {
        final String b = base;
        final boolean p = present;
        main.post(() -> { if (listener != null) listener.onLink(b, p); });
    }

    // ------------------------------------------------------------------ orders from the PC
    private void handle(JSONObject o) {
        String screen = o.optString("screen", null);
        if ("off".equals(screen)) screenOff();
        else if ("on".equals(screen)) screenOn();
        if (o.has("vibrate")) vibrate(o.optLong("vibrate", 300));
        Object cl = o.opt("charge_limit");
        if (cl != null) {
            boolean on = "toggle".equals(cl) ? !limit.enabled() : Boolean.TRUE.equals(cl);
            limit.setEnabled(on, level);
            postStatus();
        }
        if (o.has("notify")) {
            final JSONObject n = o.optJSONObject("notify");
            if (n != null) {
                if (n.optBoolean("vibrate", true)) vibrate(250);
                main.post(() -> { if (listener != null) listener.onNotify(n); });
            }
        }
    }

    void screenOff() {
        screenWanted = false;
        main.post(() -> { if (listener != null) listener.onScreen(false); });
        DevicePolicyManager dpm = (DevicePolicyManager) getSystemService(Context.DEVICE_POLICY_SERVICE);
        if (dpm != null && dpm.isAdminActive(new ComponentName(this, AdminReceiver.class))) {
            try { dpm.lockNow(); return; } catch (Exception ignored) { }
        }
        if (Root.available()) Root.run("input keyevent 223");
        // without either, the panel goes black and the screen sleeps by its normal timeout
    }

    void screenOn() {
        screenWanted = true;
        PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
        if (pm != null) {
            @SuppressWarnings("deprecation")
            PowerManager.WakeLock w = pm.newWakeLock(PowerManager.SCREEN_BRIGHT_WAKE_LOCK
                    | PowerManager.ACQUIRE_CAUSES_WAKEUP | PowerManager.ON_AFTER_RELEASE, "sidedesk:on");
            w.acquire(3000);
        }
        main.post(() -> { if (listener != null) listener.onScreen(true); });
        try {
            startActivity(new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        } catch (Exception ignored) {
        }
    }

    private void vibrate(long ms) {
        Vibrator v = (Vibrator) getSystemService(Context.VIBRATOR_SERVICE);
        if (v == null || !v.hasVibrator()) return;
        ms = Math.max(20, Math.min(ms, 2000));
        if (Build.VERSION.SDK_INT >= 26) v.vibrate(VibrationEffect.createOneShot(ms, VibrationEffect.DEFAULT_AMPLITUDE));
        else v.vibrate(ms);
    }

    // ------------------------------------------------------------------ battery and power
    private void onPower(Intent i) {
        String a = i.getAction();
        if (Intent.ACTION_BATTERY_CHANGED.equals(a)) {
            int l = i.getIntExtra(BatteryManager.EXTRA_LEVEL, -1), sc = i.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
            int st = i.getIntExtra(BatteryManager.EXTRA_STATUS, -1);
            boolean pl = i.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0;
            boolean ch = st == BatteryManager.BATTERY_STATUS_CHARGING || st == BatteryManager.BATTERY_STATUS_FULL;
            int nl = l >= 0 && sc > 0 ? l * 100 / sc : -1;
            boolean changed = nl != level || ch != charging || pl != plugged;
            level = nl; charging = ch; plugged = pl;
            if (changed) {
                new Thread(() -> { limit.update(level); postStatus(); }).start();
            }
        } else if (!present) {
            // plugging or unplugging lights the screen; with no PC around, put it back to sleep
            main.postDelayed(() -> { if (!present) screenOff(); }, 6000);
        }
    }

    void postStatus() {
        final String b = base, token = Prefs.token(this);
        if (b == null || token == null) return;
        new Thread(() -> {
            try {
                JSONObject j = new JSONObject();
                j.put("battery", level >= 0 ? level : JSONObject.NULL);
                j.put("charging", charging);
                j.put("plugged", plugged);
                j.put("via", b.contains(Net.LOOPBACK) ? "usb" : "wifi");
                j.put("root", Root.available());
                boolean sup = limit.supported();
                j.put("charge_limit_supported", sup);
                j.put("charge_limit", sup ? limit.enabled() : JSONObject.NULL);
                DevicePolicyManager dpm = (DevicePolicyManager) getSystemService(Context.DEVICE_POLICY_SERVICE);
                j.put("screen_admin", dpm != null && dpm.isAdminActive(new ComponentName(this, AdminReceiver.class)));
                j.put("model", Build.MODEL);
                j.put("android", Build.VERSION.RELEASE);
                j.put("app_version", BuildConfigHolder.VERSION);
                Net.http("POST", b + "/api/device/status", token, j.toString(), 5000);
            } catch (Exception ignored) {
            }
        }).start();
    }

    int level() { return level; }
    ChargeLimit limit() { return limit; }

    // ------------------------------------------------------------------ notification (required for a service that stays on)
    private Notification note(String text) {
        NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm != null && nm.getNotificationChannel("link") == null) {
            NotificationChannel ch = new NotificationChannel("link", getString(R.string.notif_channel), NotificationManager.IMPORTANCE_MIN);
            ch.setShowBadge(false);
            nm.createNotificationChannel(ch);
        }
        PendingIntent pi = PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class), PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(this, "link")
                .setSmallIcon(R.drawable.ic_fg)
                .setContentTitle(getString(R.string.app_name))
                .setContentText(text)
                .setContentIntent(pi)
                .setOngoing(true)
                .build();
    }

    private void updateNote(String text) {
        NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm != null) nm.notify(1, note(text));
    }

    private static void sleep(long ms) {
        try { Thread.sleep(ms); } catch (InterruptedException ignored) { }
    }
}
