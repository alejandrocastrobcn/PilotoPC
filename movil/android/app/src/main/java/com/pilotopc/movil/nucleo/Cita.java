package com.pilotopc.movil.nucleo;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.List;
import java.util.regex.Pattern;

import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;

/**
 * La «cita» de un PC en ntfy: el tema secreto y la clave con los que el PC publica, cifrado, dónde está
 * (la dirección del túnel y sus direcciones de la WiFi) y sus avisos. Lo mismo que piloto/cita.py:
 * AES-256-GCM, el tema como dato asociado, mensajes «p2.» + base64url(nonce de 12 bytes + cifrado + etiqueta).
 */
public final class Cita {

    public static final String PREFIJO = "p2.";
    public static final String NTFY = "https://ntfy.sh";
    private static final Pattern TEMA = Pattern.compile("^[A-Za-z0-9_-]{20,64}$");
    private static final Pattern SERVIDOR = Pattern.compile(
            "^(https://[A-Za-z0-9.-]+(:\\d+)?|http://(127\\.0\\.0\\.1|localhost)(:\\d+)?)/?$");
    private static final SecureRandom AZAR = new SecureRandom();

    public final String tema;
    public final byte[] clave;
    public final String servidor;

    public Cita(String tema, byte[] clave, String servidor) {
        this.tema = tema;
        this.clave = clave.clone();
        this.servidor = servidor;
    }

    /** Desde lo que trae el QR: {"t": tema, "k": clave en base64url, "s": servidor}. null si no vale. */
    public static Cita de(JSONObject o) {
        if (o == null) return null;
        String t = Json.cadena(o, "t", "");
        String s = Json.cadena(o, "s", NTFY).replaceAll("/+$", "");
        byte[] k;
        try {
            k = B64.descodificar(Json.cadena(o, "k", ""));
        } catch (IllegalArgumentException e) {
            return null;
        }
        if (!TEMA.matcher(t).matches() || k.length != 32) return null;
        if (s.isEmpty()) s = NTFY;
        if (!SERVIDOR.matcher(s).matches()) return null;
        return new Cita(t, k, s);
    }

    public JSONObject json() {
        JSONObject o = new JSONObject();
        try {
            o.put("t", tema).put("k", B64.codificar(clave)).put("s", servidor);
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
        return o;
    }

    public String temaAvisos() {
        return tema + "_av";
    }

    // --------------------------------------------------------------------------- cifrado ----
    /** null si no es nuestro, está manipulado o la clave no es la buena. */
    public static JSONObject descifrar(byte[] clave, String tema, String texto) {
        if (texto == null || !texto.startsWith(PREFIJO)) return null;
        try {
            byte[] crudo = B64.descodificar(texto.substring(PREFIJO.length()));
            if (crudo.length < 12 + 16) return null;
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(Cipher.DECRYPT_MODE, new SecretKeySpec(clave, "AES"), new GCMParameterSpec(128, crudo, 0, 12));
            c.updateAAD(tema.getBytes(StandardCharsets.UTF_8));
            byte[] claro = c.doFinal(crudo, 12, crudo.length - 12);
            return new JSONObject(new String(claro, StandardCharsets.UTF_8));
        } catch (GeneralSecurityException | IllegalArgumentException | JSONException e) {
            return null;
        }
    }

    public JSONObject descifrar(String tema, String texto) {
        return descifrar(clave, tema, texto);
    }

    public static String cifrar(byte[] clave, String tema, JSONObject datos) {
        try {
            byte[] nonce = new byte[12];
            AZAR.nextBytes(nonce);
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(Cipher.ENCRYPT_MODE, new SecretKeySpec(clave, "AES"), new GCMParameterSpec(128, nonce));
            c.updateAAD(tema.getBytes(StandardCharsets.UTF_8));
            byte[] cifrado = c.doFinal(datos.toString().getBytes(StandardCharsets.UTF_8));
            byte[] todo = new byte[12 + cifrado.length];
            System.arraycopy(nonce, 0, todo, 0, 12);
            System.arraycopy(cifrado, 0, todo, 12, cifrado.length);
            return PREFIJO + B64.codificar(todo);
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException(e);
        }
    }

    // ------------------------------------------------------------------------------ ntfy ----
    /** Un mensaje guardado en ntfy. */
    public static final class Mensaje {
        public final String id;
        public final long time;
        public final String texto;

        Mensaje(String id, long time, String texto) {
            this.id = id;
            this.time = time;
            this.texto = texto;
        }
    }

    /** Mensajes guardados en un tema (del más viejo al más nuevo). */
    public List<Mensaje> leer(String tema, String desde, int msEspera) throws IOException {
        String url = servidor + "/" + tema + "/json?poll=1&since=" + URLEncoder.encode(desde, "UTF-8");
        Http.Respuesta r = Http.pedir("GET", url, null, null, msEspera, msEspera);
        if (r.estado != 200) throw new IOException("ntfy " + r.estado);
        return mensajes(r.texto());
    }

    static List<Mensaje> mensajes(String ndjson) {
        List<Mensaje> lista = new ArrayList<>();
        try (BufferedReader b = new BufferedReader(new java.io.StringReader(ndjson))) {
            String l;
            while ((l = b.readLine()) != null) {
                Mensaje m = mensaje(l);
                if (m != null) lista.add(m);
            }
        } catch (IOException e) {
            // no pasa con un StringReader
        }
        return lista;
    }

    /** Una línea de ntfy → mensaje (null si es «open», «keepalive» o no se entiende). */
    static Mensaje mensaje(String linea) {
        if (linea == null || linea.trim().isEmpty()) return null;
        try {
            JSONObject o = new JSONObject(linea);
            if (!"message".equals(Json.cadena(o, "event", "message"))) return null;
            String texto = Json.cadena(o, "message");
            if (texto == null) return null;
            return new Mensaje(Json.cadena(o, "id", ""), o.optLong("time", 0), texto);
        } catch (JSONException e) {
            return null;
        }
    }

    /** Lo último que ha dicho el PC sobre dónde está ({"pc", "url", "lan", "ts", "motivo"}), o null. */
    public JSONObject ultimoAnuncio(String pc, int msEspera) throws IOException {
        JSONObject mejor = null;
        for (Mensaje m : leer(tema, "all", msEspera)) {
            JSONObject d = descifrar(tema, m.texto);
            if (d == null || !pc.equals(Json.cadena(d, "pc"))) continue;
            if (mejor == null || d.optLong("ts") >= mejor.optLong("ts")) mejor = d;
        }
        return mejor;
    }

    /** Para leer el flujo de avisos línea a línea. */
    static BufferedReader lector(java.io.InputStream in) {
        return new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8));
    }
}
