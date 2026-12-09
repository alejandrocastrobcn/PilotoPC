package com.pilotopc.movil.nucleo;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/** Lecturas de JSON que no se tuercen con null (en Android, optString de un null da "null"). */
public final class Json {
    private Json() {
    }

    public static String cadena(JSONObject o, String clave, String defecto) {
        if (o == null || !o.has(clave) || o.isNull(clave)) return defecto;
        Object v = o.opt(clave);
        return v instanceof String ? (String) v : defecto;
    }

    public static String cadena(JSONObject o, String clave) {
        return cadena(o, clave, null);
    }

    public static List<String> cadenas(JSONObject o, String clave) {
        List<String> lista = new ArrayList<>();
        JSONArray a = o == null ? null : o.optJSONArray(clave);
        if (a == null) return lista;
        for (int i = 0; i < a.length(); i++) {
            Object v = a.opt(i);
            if (v instanceof String && !((String) v).isEmpty()) lista.add((String) v);
        }
        return lista;
    }

    public static JSONArray lista(List<String> l) {
        JSONArray a = new JSONArray();
        for (String s : l) a.put(s);
        return a;
    }
}
