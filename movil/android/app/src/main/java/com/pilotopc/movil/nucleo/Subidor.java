package com.pilotopc.movil.nucleo;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.Proxy;
import java.net.URL;
import java.net.URLEncoder;

/**
 * Sube un archivo al PC (a Descargas › PilotoPC) por trozos, como la interfaz: si se corta la conexión
 * (túnel, cambio de WiFi a datos…) pregunta al PC por dónde iba y sigue desde ahí.
 */
public final class Subidor {

    /** Dónde está el PC ahora (puede cambiar a mitad de una subida). */
    public interface Conexion {
        /** Base sin barra final; null si ahora no hay camino. */
        String base();

        String token();

        /** Se cortó: buscar otro camino (puede tardar). */
        void reconectar();
    }

    /** El archivo: se puede volver a abrir desde un punto (para reanudar). */
    public interface Fuente {
        InputStream abrir(long desde) throws IOException;
    }

    public interface Progreso {
        void avance(long enviado, long total);

        boolean cancelado();
    }

    /** La subida no puede seguir (el PC la rechaza, no hay espacio…); el mensaje es para la persona. */
    public static final class Error extends Exception {
        private static final long serialVersionUID = 1L;

        public Error(String texto) {
            super(texto);
        }
    }

    public static final int REINTENTOS = 8;
    public int msConectar = 10000;
    public int msLeer = 120000;
    /** Esperas entre reintentos (las pruebas las acortan). */
    public long esperaBase = 800;

    /** Sube y devuelve lo que contesta el PC al terminar ({"completo": true, "nombre", "ruta"…}). */
    public JSONObject subir(Conexion c, String nombre, long tam, Fuente f, Progreso p) throws Error {
        JSONObject inicio = null;
        String id = null;
        int fallos = 0;
        while (inicio == null) {
            try {
                Http.Respuesta r = Http.pedir("POST", base(c) + "/api/archivos/subida", c.token(),
                        new JSONObject().put("nombre", nombre).put("tam", tam), msConectar, msLeer);
                if (!r.ok()) throw new Error(r.error());
                inicio = r.json();
                id = Json.cadena(inicio, "id");
                if (id == null) throw new Error("El PC no aceptó la subida.");
            } catch (IOException e) {
                fallos = fallo(c, fallos);
            } catch (JSONException e) {
                throw new IllegalStateException(e);
            }
        }
        long trozo = Math.max(64 * 1024, inicio.optLong("trozo", 4L * 1024 * 1024));
        long desde = inicio.optLong("recibido", 0);
        fallos = 0;
        while (true) {
            if (p != null && p.cancelado()) {
                cancelar(c, id);
                throw new Error("Cancelada.");
            }
            long fin = Math.min(tam, desde + trozo);
            Http.Respuesta r;
            try {
                r = trozo(c, id, desde, fin, f, p, tam);
            } catch (IOException e) {
                fallos = fallo(c, fallos);
                desde = porDonde(c, id, desde);
                continue;
            }
            JSONObject d = r.json();
            if (r.estado == 409 && d.has("recibido")) {      // el PC tenía otra cosa: seguir desde ahí
                desde = d.optLong("recibido", desde);
                continue;
            }
            if (r.estado >= 500) {
                fallos = fallo(c, fallos);
                desde = porDonde(c, id, desde);
                continue;
            }
            if (!r.ok()) throw new Error(r.error());
            fallos = 0;
            desde = d.optLong("recibido", fin);
            if (p != null) p.avance(desde, tam);
            if (d.optBoolean("completo", false)) return d;
            if (fin >= tam && desde >= tam) return d;
        }
    }

    private Http.Respuesta trozo(Conexion c, String id, long desde, long fin, Fuente f, Progreso p, long tam) throws IOException, Error {
        URL u = new URL(base(c) + "/api/archivos/subida/" + URLEncoder.encode(id, "UTF-8") + "?desde=" + desde);
        HttpURLConnection h = (HttpURLConnection) (Http.directo(u.getHost()) ? u.openConnection(Proxy.NO_PROXY) : u.openConnection());
        try {
            h.setRequestMethod("PUT");
            h.setConnectTimeout(msConectar);
            h.setReadTimeout(msLeer);
            h.setUseCaches(false);
            h.setDoOutput(true);
            h.setRequestProperty("Authorization", "Bearer " + c.token());
            h.setRequestProperty("Content-Type", "application/octet-stream");
            long n = fin - desde;
            h.setFixedLengthStreamingMode(n);
            try (InputStream in = f.abrir(desde); OutputStream out = h.getOutputStream()) {
                byte[] b = new byte[65536];
                long falta = n;
                while (falta > 0) {
                    int r = in.read(b, 0, (int) Math.min(b.length, falta));
                    if (r < 0) throw new Error("El archivo se ha acortado mientras se subía.");
                    out.write(b, 0, r);
                    falta -= r;
                    if (p != null) {
                        if (p.cancelado()) throw new IOException("cancelada");
                        p.avance(fin - falta, tam);
                    }
                }
            }
            int estado = h.getResponseCode();
            InputStream in = estado >= 400 ? h.getErrorStream() : h.getInputStream();
            return new Http.Respuesta(estado, in == null ? new byte[0] : Http.leer(in));
        } finally {
            h.disconnect();
        }
    }

    /** Pregunta al PC cuánto tiene ya (tras un corte). */
    private long porDonde(Conexion c, String id, long antes) throws Error {
        String b = c.base();
        if (b == null) return antes;
        try {
            Http.Respuesta r = Http.pedir("GET", b + "/api/archivos/subida/" + URLEncoder.encode(id, "UTF-8"), c.token(), null,
                    msConectar, msConectar);
            if (r.estado == 404) throw new Error("El PC perdió la subida (¿se reinició?). Vuelve a intentarlo.");
            if (r.ok()) return r.json().optLong("recibido", antes);
        } catch (IOException e) {
            // seguirá intentándolo
        }
        return antes;
    }

    private void cancelar(Conexion c, String id) {
        String b = c.base();
        if (b == null || id == null) return;
        try {
            Http.pedir("DELETE", b + "/api/archivos/subida/" + URLEncoder.encode(id, "UTF-8"), c.token(), null, msConectar, msConectar);
        } catch (IOException e) {
            // el PC la borrará solo al rato
        }
    }

    private int fallo(Conexion c, int fallos) throws Error {
        if (++fallos > REINTENTOS) throw new Error("Se cortó la conexión con el PC demasiadas veces.");
        try {
            Thread.sleep(Math.min(15000, esperaBase << Math.min(fallos, 5)));
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new Error("Cancelada.");
        }
        if (fallos >= 2) c.reconectar();
        return fallos;
    }

    private static String base(Conexion c) throws IOException {
        String b = c.base();
        if (b == null) throw new IOException("sin camino al PC");
        return b;
    }

    /** Manda un texto al portapapeles del PC (lo que se comparte desde otra app). */
    public static void texto(Conexion c, String texto) throws IOException, Error {
        try {
            Http.Respuesta r = Http.pedir("POST", base(c) + "/api/portapapeles", c.token(), new JSONObject().put("texto", texto), 10000, 20000);
            if (!r.ok()) throw new Error(r.error());
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }
}
