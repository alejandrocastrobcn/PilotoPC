package com.pilotopc.movil.nucleo;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.Proxy;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/** Peticiones HTTP sencillas (JSON) para hablar con el PC y con ntfy. */
public final class Http {
    private static final int MAX = 8 * 1024 * 1024;

    private Http() {
    }

    /** Lo que contestó el servidor. */
    public static final class Respuesta {
        public final int estado;
        public final byte[] cuerpo;

        Respuesta(int estado, byte[] cuerpo) {
            this.estado = estado;
            this.cuerpo = cuerpo;
        }

        public String texto() {
            return new String(cuerpo, StandardCharsets.UTF_8);
        }

        /** El cuerpo como JSON (vacío si no lo es). */
        public JSONObject json() {
            try {
                return new JSONObject(texto());
            } catch (JSONException e) {
                return new JSONObject();
            }
        }

        public boolean ok() {
            return estado >= 200 && estado < 300;
        }

        /** El «codigo» de error de PilotoPC («auth», «remoto_off», «bloqueado»…) o "". */
        public String codigo() {
            return Json.cadena(json(), "codigo", "");
        }

        public String error() {
            return Json.cadena(json(), "error", "Error " + estado);
        }
    }

    /**
     * @param token  llave del dispositivo (Authorization: Bearer) o null
     * @param cuerpo JSON a enviar o null
     */
    public static Respuesta pedir(String metodo, String url, String token, JSONObject cuerpo, int msConectar, int msLeer)
            throws IOException {
        URL u = new URL(url);
        HttpURLConnection c = (HttpURLConnection) (directo(u.getHost()) ? u.openConnection(Proxy.NO_PROXY) : u.openConnection());
        try {
            c.setRequestMethod(metodo);
            c.setConnectTimeout(msConectar);
            c.setReadTimeout(msLeer);
            c.setUseCaches(false);
            c.setInstanceFollowRedirects(false);
            c.setRequestProperty("Accept", "application/json");
            if (token != null) c.setRequestProperty("Authorization", "Bearer " + token);
            if (cuerpo != null) {
                byte[] b = cuerpo.toString().getBytes(StandardCharsets.UTF_8);
                c.setDoOutput(true);
                c.setRequestProperty("Content-Type", "application/json");
                // sin «streaming»: así, si el PC contesta 401, Java no pierde el mensaje de error
                try (OutputStream o = c.getOutputStream()) {
                    o.write(b);
                }
            }
            int estado = c.getResponseCode();
            InputStream in = estado >= 400 ? c.getErrorStream() : c.getInputStream();
            return new Respuesta(estado, in == null ? new byte[0] : leer(in));
        } finally {
            c.disconnect();
        }
    }

    static byte[] leer(InputStream in) throws IOException {
        try (InputStream entrada = in) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[16384];
            int n;
            while ((n = entrada.read(buf)) > 0) {
                out.write(buf, 0, n);
                if (out.size() > MAX) throw new IOException("respuesta demasiado grande");
            }
            return out.toByteArray();
        }
    }

    /** Direcciones de la red de casa (y de este mismo aparato): sin pasar por el proxy del sistema. */
    static boolean directo(String host) {
        String h = host.startsWith("[") ? host.substring(1, host.length() - 1) : host;
        if (h.equals("localhost") || h.endsWith(".local")) return true;
        if (h.indexOf(':') >= 0) {
            String l = h.toLowerCase(java.util.Locale.ROOT);
            return l.equals("::1") || l.startsWith("fe80:") || l.startsWith("fc") || l.startsWith("fd");
        }
        String[] p = h.split("\\.");
        if (p.length != 4) return false;
        int a, b;
        try {
            a = Integer.parseInt(p[0]);
            b = Integer.parseInt(p[1]);
            for (String x : p) Integer.parseInt(x);
        } catch (NumberFormatException e) {
            return false;
        }
        return a == 10 || a == 127 || (a == 192 && b == 168) || (a == 172 && b >= 16 && b <= 31)
                || (a == 169 && b == 254) || (a == 100 && b >= 64 && b <= 127);
    }
}
