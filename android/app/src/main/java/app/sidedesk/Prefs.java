package app.sidedesk;

import android.content.Context;
import android.content.SharedPreferences;

/** What the app remembers: the paired PC and the user's choices. Stays on the tablet. */
final class Prefs {
    private Prefs() {}

    static SharedPreferences get(Context c) {
        return c.getSharedPreferences("sidedesk", Context.MODE_PRIVATE);
    }

    static String token(Context c) { return get(c).getString("token", null); }
    static String pcIp(Context c) { return get(c).getString("ip", null); }
    static int pcPort(Context c) { return get(c).getInt("port", 8770); }
    static String pcName(Context c) { return get(c).getString("name", ""); }

    static void paired(Context c, String token, String ip, int port, String name) {
        get(c).edit().putString("token", token).putString("ip", ip).putInt("port", port).putString("name", name).apply();
    }

    static void pcMoved(Context c, String ip) { get(c).edit().putString("ip", ip).apply(); }

    static void forget(Context c) {
        get(c).edit().remove("token").remove("ip").remove("name").apply();
    }

    static boolean chargeLimit(Context c) { return get(c).getBoolean("charge_limit", false); }
    static void chargeLimit(Context c, boolean on) { get(c).edit().putBoolean("charge_limit", on).apply(); }
    static int limitHigh(Context c) { return get(c).getInt("limit_high", 80); }
    static int limitLow(Context c) { return get(c).getInt("limit_low", 70); }
}
