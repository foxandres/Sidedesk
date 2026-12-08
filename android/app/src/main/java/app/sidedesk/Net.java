package app.sidedesk;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.SocketTimeoutException;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Map;

/** Small HTTP and discovery helpers (no libraries). */
final class Net {
    private Net() {}

    static final String LOOPBACK = "127.0.0.1";   // the PC through the USB cable (adb reverse)
    static final int DISCOVERY_PORT = 8771;

    /** Returns the response body, or throws. Status >= 400 throws HttpError. */
    static String http(String method, String url, String token, String body, int timeoutMs) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        try {
            c.setRequestMethod(method);
            c.setConnectTimeout(Math.min(timeoutMs, 3000));
            c.setReadTimeout(timeoutMs);
            c.setUseCaches(false);
            if (token != null) c.setRequestProperty("Authorization", "Bearer " + token);
            if (body != null) {
                byte[] b = body.getBytes(StandardCharsets.UTF_8);
                c.setDoOutput(true);
                c.setRequestProperty("Content-Type", "application/json");
                c.setFixedLengthStreamingMode(b.length);
                try (OutputStream o = c.getOutputStream()) { o.write(b); }
            }
            int code = c.getResponseCode();
            InputStream in = code >= 400 ? c.getErrorStream() : c.getInputStream();
            String text = in == null ? "" : read(in);
            if (code >= 400) throw new HttpError(code);
            return text;
        } finally {
            c.disconnect();
        }
    }

    static final class HttpError extends Exception {
        final int code;
        HttpError(int code) { super("HTTP " + code); this.code = code; }
    }

    static String read(InputStream in) throws Exception {
        ByteArrayOutputStream o = new ByteArrayOutputStream();
        byte[] b = new byte[4096];
        int n;
        while ((n = in.read(b)) > 0) o.write(b, 0, n);
        in.close();
        return o.toString("UTF-8");
    }

    static String base(String ip, int port) { return "http://" + ip + ":" + port; }

    /** The PC's /api/hello, or null if nothing (or not Sidedesk) answers there. */
    static JSONObject hello(String ip, int port, String token, int timeoutMs) {
        try {
            JSONObject j = new JSONObject(http("GET", base(ip, port) + "/api/hello", token, null, timeoutMs));
            return "sidedesk".equals(j.optString("app")) ? j : null;
        } catch (Exception e) {
            return null;
        }
    }

    /** Asks the local network "is there a Sidedesk here?". Returns {ip: reply}. */
    static Map<String, JSONObject> discover(int waitMs) {
        Map<String, JSONObject> found = new LinkedHashMap<>();
        try (DatagramSocket s = new DatagramSocket()) {
            s.setBroadcast(true);
            byte[] q = "SIDEDESK?".getBytes(StandardCharsets.US_ASCII);
            s.send(new DatagramPacket(q, q.length, InetAddress.getByName("255.255.255.255"), DISCOVERY_PORT));
            long end = System.currentTimeMillis() + waitMs;
            byte[] buf = new byte[512];
            while (true) {
                long left = end - System.currentTimeMillis();
                if (left <= 0) break;
                s.setSoTimeout((int) left);
                DatagramPacket p = new DatagramPacket(buf, buf.length);
                try {
                    s.receive(p);
                } catch (SocketTimeoutException e) {
                    break;
                }
                try {
                    JSONObject j = new JSONObject(new String(p.getData(), 0, p.getLength(), StandardCharsets.UTF_8));
                    if ("sidedesk".equals(j.optString("app"))) found.put(p.getAddress().getHostAddress(), j);
                } catch (Exception ignored) {
                }
            }
        } catch (Exception ignored) {
        }
        return found;
    }

    static JSONArray toArray(Map<String, JSONObject> m) {
        JSONArray a = new JSONArray();
        for (Map.Entry<String, JSONObject> e : m.entrySet()) {
            try {
                JSONObject j = new JSONObject(e.getValue().toString());
                j.put("ip", e.getKey());
                a.put(j);
            } catch (Exception ignored) {
            }
        }
        return a;
    }
}
