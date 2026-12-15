package com.pilotopc.movil.nucleo;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/**
 * Encender el PC por la red (Wake-on-LAN): el «paquete mágico» (6 × 0xFF y la MAC de su tarjeta 16 veces) por
 * difusión UDP en la WiFi de casa. La tarjeta de red del PC apagado lo reconoce y lo arranca.
 * Java puro (sin Android) para poder probarlo en un PC.
 */
public final class Despertador {
    /** Puertos de siempre para el paquete mágico (a la tarjeta le da igual: mira el contenido). */
    public static final int[] PUERTOS = {9, 7};

    private Despertador() {
    }

    /** Una tarjeta de red del PC: lo que dio el PC la última vez que se entró (/api/movil/cita → «encender»). */
    public static final class Tarjeta {
        public final String mac;
        /** Dirección de difusión de su red («192.168.1.255»). */
        public final String difusion;
        public final String ip;
        /** cable · wifi · otro */
        public final String tipo;

        public Tarjeta(String mac, String difusion, String ip, String tipo) {
            this.mac = mac;
            this.difusion = difusion == null || difusion.isEmpty() ? "255.255.255.255" : difusion;
            this.ip = ip == null ? "" : ip;
            this.tipo = tipo == null ? "otro" : tipo;
        }

        public JSONObject json() {
            try {
                return new JSONObject().put("mac", mac).put("difusion", difusion).put("ip", ip).put("tipo", tipo);
            } catch (JSONException e) {
                throw new IllegalStateException(e);
            }
        }

        /** null si no trae una MAC válida o una difusión con forma de IPv4. */
        public static Tarjeta de(JSONObject o) {
            if (o == null) return null;
            String mac = normalizarMac(Json.cadena(o, "mac"));
            String dif = Json.cadena(o, "difusion", "255.255.255.255");
            if (mac == null || !esIpv4(dif)) return null;
            String ip = Json.cadena(o, "ip", "");
            return new Tarjeta(mac, dif, esIpv4(ip) ? ip : "", Json.cadena(o, "tipo", "otro"));
        }

        public static List<Tarjeta> lista(JSONArray a) {
            List<Tarjeta> l = new ArrayList<>();
            for (int i = 0; a != null && i < a.length() && l.size() < 4; i++) {
                Tarjeta t = de(a.optJSONObject(i));
                if (t != null) l.add(t);
            }
            return l;
        }

        public static JSONArray json(List<Tarjeta> l) {
            JSONArray a = new JSONArray();
            for (Tarjeta t : l) a.put(t.json());
            return a;
        }
    }

    /** «aa-bb-cc-dd-ee-ff», «aa:bb:…» o «aabbcc…» → «AA:BB:CC:DD:EE:FF»; null si no es una MAC útil. */
    public static String normalizarMac(String mac) {
        if (mac == null) return null;
        String h = mac.replaceAll("[^0-9a-fA-F]", "").toUpperCase(Locale.ROOT);
        if (h.length() != 12 || h.matches("0+") || h.matches("F+")) return null;
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < 12; i += 2) {
            if (i > 0) b.append(':');
            b.append(h, i, i + 2);
        }
        return b.toString();
    }

    static boolean esIpv4(String s) {
        if (s == null || !s.matches("\\d{1,3}(\\.\\d{1,3}){3}")) return false;
        for (String p : s.split("\\.")) if (Integer.parseInt(p) > 255) return false;
        return true;
    }

    /** El paquete mágico de una MAC (102 bytes). */
    public static byte[] paquete(String mac) {
        String m = normalizarMac(mac);
        if (m == null) throw new IllegalArgumentException("MAC no válida: " + mac);
        byte[] b = new byte[6];
        String[] partes = m.split(":");
        for (int i = 0; i < 6; i++) b[i] = (byte) Integer.parseInt(partes[i], 16);
        byte[] p = new byte[102];
        for (int i = 0; i < 6; i++) p[i] = (byte) 0xFF;
        for (int r = 0; r < 16; r++) System.arraycopy(b, 0, p, 6 + r * 6, 6);
        return p;
    }

    /**
     * Manda el paquete de cada tarjeta a la difusión de su red y a 255.255.255.255, a los puertos {@code puertos},
     * {@code veces} veces (los paquetes UDP se pueden perder). Devuelve cuántos envíos salieron (0 = ninguno: sin red).
     */
    /** Para atar el socket a la WiFi (en Android, si la WiFi no tiene Internet el sistema mandaría por datos). */
    public interface Red {
        void preparar(DatagramSocket s) throws IOException;
    }

    public static int enviar(List<Tarjeta> tarjetas, int[] puertos, int veces, long pausaMs) {
        return enviar(tarjetas, puertos, veces, pausaMs, null);
    }

    public static int enviar(List<Tarjeta> tarjetas, int[] puertos, int veces, long pausaMs, Red red) {
        int enviados = 0;
        try (DatagramSocket s = new DatagramSocket()) {
            s.setBroadcast(true);
            if (red != null) {
                try {
                    red.preparar(s);
                } catch (IOException | RuntimeException e) {
                    // sin atar: lo intenta por la red que haya
                }
            }
            for (int v = 0; v < veces; v++) {
                if (v > 0 && pausaMs > 0) {
                    try {
                        Thread.sleep(pausaMs);
                    } catch (InterruptedException e) {
                        Thread.currentThread().interrupt();
                        break;
                    }
                }
                for (Tarjeta t : tarjetas) {
                    byte[] p;
                    try {
                        p = paquete(t.mac);
                    } catch (IllegalArgumentException e) {
                        continue;
                    }
                    Set<String> destinos = new LinkedHashSet<>();
                    destinos.add(t.difusion);
                    destinos.add("255.255.255.255");
                    for (String d : destinos) {
                        for (int puerto : puertos) {
                            try {
                                s.send(new DatagramPacket(p, p.length, InetAddress.getByName(d), puerto));
                                enviados++;
                            } catch (IOException | SecurityException e) {
                                // esa dirección no se puede usar desde esta red: las demás sí
                            }
                        }
                    }
                }
            }
        } catch (IOException e) {
            return enviados;
        }
        return enviados;
    }

    public static int enviar(List<Tarjeta> tarjetas, Red red) {
        return enviar(tarjetas, PUERTOS, 3, 250, red);
    }
}
