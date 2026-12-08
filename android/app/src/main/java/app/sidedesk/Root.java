package app.sidedesk;

import java.io.OutputStream;
import java.nio.charset.StandardCharsets;

/** Optional extras for rooted tablets. Everything here is skipped when there is no root. */
final class Root {
    private Root() {}

    private static Boolean available;
    private static long askedAt;

    /** True if "su" exists and grants us access (asks the root manager; a "no" is asked again after a minute). */
    static synchronized boolean available() {
        if (Boolean.TRUE.equals(available)) return true;
        if (available != null && System.currentTimeMillis() - askedAt < 60_000) return false;
        askedAt = System.currentTimeMillis();
        // no file check first: Android may hide su from apps until it is run
        available = run("id").contains("uid=0");
        return available;
    }

    /** Runs a command as root and returns its output ("" on failure). */
    static String run(String cmd) {
        try {
            Process p = new ProcessBuilder("su").redirectErrorStream(true).start();
            try (OutputStream o = p.getOutputStream()) {
                o.write((cmd + "\nexit\n").getBytes(StandardCharsets.UTF_8));
            }
            String out = Net.read(p.getInputStream());
            p.waitFor();
            return out;
        } catch (Exception e) {
            return "";
        }
    }

    /** A root shell kept open, for things done every second (writing one line is much cheaper than starting su). */
    static final class Shell {
        private Process p;
        private OutputStream o;

        synchronized void exec(String cmd) {
            try {
                if (p == null) {
                    p = new ProcessBuilder("su").redirectErrorStream(true).start();
                    o = p.getOutputStream();
                    final Process q = p;
                    new Thread(() -> { try { Net.read(q.getInputStream()); } catch (Exception ignored) { } }).start();
                }
                o.write((cmd + "\n").getBytes(StandardCharsets.UTF_8));
                o.flush();
            } catch (Exception e) {
                close();
            }
        }

        synchronized void close() {
            try { if (o != null) o.close(); } catch (Exception ignored) { }
            if (p != null) p.destroy();
            p = null;
            o = null;
        }
    }
}
