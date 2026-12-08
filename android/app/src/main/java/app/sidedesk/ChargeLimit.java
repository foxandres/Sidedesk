package app.sidedesk;

import android.content.Context;

/**
 * Root extra: stops charging at 80 % and resumes at 70 %, so a tablet that is always plugged in lasts longer.
 * Each tablet uses a different switch in the kernel; the known ones are tried in order. If none exists, it is
 * reported as not supported and nothing happens. If the app stops, charging goes back to normal by itself
 * (the switches are re-applied every second while charging is stopped, and the system resets them).
 */
final class ChargeLimit {
    /** {file, value to stop charging, value to charge} */
    private static final String[][] SWITCHES = {
        {"/sys/class/power_supply/battery/charging_enabled", "0", "1"},
        {"/sys/class/power_supply/battery/battery_charging_enabled", "0", "1"},
        {"/sys/class/power_supply/battery/input_suspend", "1", "0"},
        {"/sys/class/power_supply/battery/charge_disable", "1", "0"},
        {"/sys/class/power_supply/battery/store_mode", "1", "0"},
        {"/sys/class/qcom-battery/input_suspend", "1", "0"},
        {"/sys/devices/platform/charger/bypass_charger", "1", "0"},
        {"/proc/mtk_battery_cmd/en_power_path", "0", "1"},
        // MediaTek tablets with the fan5405 charger chip: register 1, bit CE
        {"/sys/devices/platform/fan5405-user/fan5405_access", "1 f4", "1 f0"},
    };

    private final Context ctx;
    private final Root.Shell sh = new Root.Shell();
    private String[] sw;            // the switch found on this tablet
    private boolean probed, cut;
    private Thread keeper;

    ChargeLimit(Context c) { ctx = c; }

    synchronized boolean supported() {
        if (!probed) {
            probed = true;
            if (Root.available()) {
                StringBuilder cmd = new StringBuilder();
                for (String[] s : SWITCHES) cmd.append("[ -w ").append(s[0]).append(" ] && echo ").append(s[0]).append(";");
                String out = Root.run(cmd.toString());
                for (String[] s : SWITCHES) if (out.contains(s[0])) { sw = s; break; }
            }
        }
        return sw != null;
    }

    boolean enabled() { return Prefs.chargeLimit(ctx); }

    /** Called with the battery level whenever it changes (and every minute). */
    synchronized void update(int level) {
        if (!enabled() || !supported()) { resume(); return; }
        if (!cut && level >= Prefs.limitHigh(ctx)) stop();
        else if (cut && level <= Prefs.limitLow(ctx)) resume();
    }

    synchronized void setEnabled(boolean on, int level) {
        Prefs.chargeLimit(ctx, on);
        update(level);
    }

    private void stop() {
        cut = true;
        write(sw[1]);
        if (keeper == null) {
            keeper = new Thread(() -> {
                while (true) {
                    synchronized (ChargeLimit.this) { if (!cut) { keeper = null; return; } write(sw[1]); }
                    try { Thread.sleep(1000); } catch (InterruptedException e) { return; }
                }
            }, "charge-limit");
            keeper.start();
        }
    }

    private void resume() {
        if (cut && sw != null) write(sw[2]);
        cut = false;
    }

    private void write(String v) { sh.exec("echo '" + v + "' > " + sw[0]); }

    synchronized void release() {
        resume();
        sh.close();
    }
}
