package com.pilotopc.movil.nucleo;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/** Un PC vinculado a este móvil: su llave y cómo encontrarlo (WiFi, túnel y su cita). */
public final class PcGuardado {
    public final String pc;
    public String nombre;
    public final String token;
    public final String dispositivo;
    /** Cómo encontrarlo desde fuera (puede faltar si se vinculó con el código corto y aún no se puso al día). */
    public Cita cita;
    /** Direcciones de la WiFi que dio el PC la última vez («http://192.168.1.20:8765/»). */
    public List<String> lan;
    /** Dirección del túnel que dio el PC la última vez (cambia en cada arranque) o null. */
    public String tun;
    /** Por dónde se entró la última vez (base sin barra final) o null. */
    public String ultimaRuta;
    public long ultimoUso;
    /** Sus tarjetas de red, para encenderlo cuando esté apagado (las da el PC 2.1+ al entrar). */
    public List<Despertador.Tarjeta> encender = new ArrayList<>();

    public PcGuardado(String pc, String nombre, String token, String dispositivo, Cita cita, List<String> lan, String tun) {
        this.pc = pc;
        this.nombre = nombre;
        this.token = token;
        this.dispositivo = dispositivo;
        this.cita = cita;
        this.lan = lan == null ? new ArrayList<>() : new ArrayList<>(lan);
        this.tun = tun;
    }

    public JSONObject json() {
        try {
            JSONObject o = new JSONObject()
                    .put("pc", pc).put("nombre", nombre).put("token", token).put("dispositivo", dispositivo)
                    .put("lan", Json.lista(lan)).put("ultimoUso", ultimoUso);
            if (cita != null) o.put("cita", cita.json());
            if (tun != null) o.put("tun", tun);
            if (ultimaRuta != null) o.put("ultimaRuta", ultimaRuta);
            if (!encender.isEmpty()) o.put("encender", Despertador.Tarjeta.json(encender));
            return o;
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }

    /** null si falta lo imprescindible. */
    public static PcGuardado de(JSONObject o) {
        if (o == null) return null;
        String pc = Json.cadena(o, "pc");
        String token = Json.cadena(o, "token");
        if (pc == null || pc.isEmpty() || token == null || token.isEmpty()) return null;
        PcGuardado p = new PcGuardado(pc, Json.cadena(o, "nombre", "Tu PC"), token, Json.cadena(o, "dispositivo", ""),
                Cita.de(o.optJSONObject("cita")), Json.cadenas(o, "lan"), Json.cadena(o, "tun"));
        p.ultimaRuta = Json.cadena(o, "ultimaRuta");
        p.ultimoUso = o.optLong("ultimoUso", 0);
        p.encender = Despertador.Tarjeta.lista(o.optJSONArray("encender"));
        return p;
    }

    /** Todos los PC guardados, desde el JSON de almacenamiento ({"pcs": [...]}) — los rotos se ignoran. */
    public static List<PcGuardado> lista(String json) {
        List<PcGuardado> l = new ArrayList<>();
        if (json == null || json.isEmpty()) return l;
        try {
            JSONArray a = new JSONObject(json).optJSONArray("pcs");
            for (int i = 0; a != null && i < a.length(); i++) {
                PcGuardado p = de(a.optJSONObject(i));
                if (p != null) l.add(p);
            }
        } catch (JSONException e) {
            // almacenamiento roto: como si no hubiera nada
        }
        return l;
    }

    public static String json(List<PcGuardado> pcs) {
        JSONArray a = new JSONArray();
        for (PcGuardado p : pcs) a.put(p.json());
        try {
            return new JSONObject().put("v", 2).put("pcs", a).toString();
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }

    /** Lo que puede ver la interfaz del lanzador (sin la llave ni la clave). */
    public JSONObject publico() {
        try {
            return new JSONObject().put("pc", pc).put("nombre", nombre).put("ultimoUso", ultimoUso)
                    .put("internet", cita != null).put("encender", !encender.isEmpty())
                    .put("ruta", ultimaRuta == null ? "" : Buscador.esInternet(ultimaRuta) ? "internet" : "wifi");
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }
}
