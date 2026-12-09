package com.pilotopc.movil.nucleo;

import org.json.JSONException;
import org.json.JSONObject;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.regex.Pattern;

/**
 * El QR de «Vincular un móvil» del PC: «pilotopc://vincular#» + base64url(JSON) con
 * {"v":2, "pc", "nombre", "lan":[…], "codigo", "tipo", "tun": túnel|null, "cita": {"t","k","s"}}.
 * Con el código (de un solo uso, caduca en minutos) el móvil consigue su propia llave.
 */
public final class Vinculo {
    public static final String PREFIJO = "pilotopc://vincular#";
    private static final Pattern URL_PC = Pattern.compile("^https?://[A-Za-z0-9.\\-\\[\\]:]+/?$");

    public final String pc;
    public final String nombre;
    public final String codigo;
    public final List<String> lan;
    public final String tun;
    public final Cita cita;

    private Vinculo(String pc, String nombre, String codigo, List<String> lan, String tun, Cita cita) {
        this.pc = pc;
        this.nombre = nombre;
        this.codigo = codigo;
        this.lan = lan;
        this.tun = tun;
        this.cita = cita;
    }

    /** Lo que dice el problema, para enseñárselo a la persona. */
    public static final class NoVale extends Exception {
        private static final long serialVersionUID = 1L;

        NoVale(String texto) {
            super(texto);
        }
    }

    public static boolean pareceVinculo(String texto) {
        return texto != null && texto.trim().startsWith(PREFIJO);
    }

    public static Vinculo leer(String texto) throws NoVale {
        String t = texto == null ? "" : texto.trim();
        if (t.startsWith("pilotopc://lanzador#")) {
            throw new NoVale("Ese código es para entrar desde el navegador de otro ordenador: ábrelo con tu PC ya conectado (botón «Escanear»).");
        }
        if (!t.startsWith(PREFIJO)) throw new NoVale("Ese QR no es de PilotoPC. Abre en el PC «Vincular un móvil» y escanea el que sale allí.");
        JSONObject d;
        try {
            d = new JSONObject(new String(B64.descodificar(t.substring(PREFIJO.length())), StandardCharsets.UTF_8));
        } catch (IllegalArgumentException | JSONException e) {
            throw new NoVale("No pude leer el código. Acerca un poco más el móvil a la pantalla.");
        }
        if (d.optInt("v", 0) < 2) throw new NoVale("Este PC tiene un PilotoPC antiguo: actualízalo para vincular la app nueva.");
        String pc = Json.cadena(d, "pc", "");
        String codigo = Json.cadena(d, "codigo", "");
        if (pc.isEmpty() || codigo.isEmpty()) throw new NoVale("Al código le falta información. Genera uno nuevo en el PC.");
        if (!"movil".equals(Json.cadena(d, "tipo", "movil"))) {
            throw new NoVale("Ese código es para vincular un navegador, no un móvil. En el PC elige «Vincular un móvil».");
        }
        List<String> lan = new ArrayList<>();
        for (String u : Json.cadenas(d, "lan")) if (URL_PC.matcher(u).matches() && u.startsWith("http://")) lan.add(sinBarra(u));
        String tun = Json.cadena(d, "tun");
        if (tun != null && !(URL_PC.matcher(tun).matches() && tun.startsWith("https://"))) tun = null;
        return new Vinculo(pc, Json.cadena(d, "nombre", "Tu PC"), codigo, lan, tun == null ? null : sinBarra(tun),
                Cita.de(d.optJSONObject("cita")));
    }

    /** Vinculación a mano (código corto en un PC de la WiFi). */
    static Vinculo manual(String pc, String nombre, String codigo, String base) {
        return new Vinculo(pc, nombre, codigo, java.util.Collections.singletonList(sinBarra(base)), null, null);
    }

    static String sinBarra(String u) {
        return u.replaceAll("/+$", "");
    }
}
