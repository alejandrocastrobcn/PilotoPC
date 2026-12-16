package com.pilotopc.movil.nucleo;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * «Manejar el móvil desde el PC», la parte sin Android: la conexión con el PC (/ws/movil/espejo), volver a conectar
 * si se corta, el ritmo del vídeo (el PC confirma cada imagen pintada: nunca se manda más de lo que puede mostrar),
 * la calidad automática y pasar a las «manos» lo que se hace con el ratón y el teclado del PC.
 *
 * <p>La captura y los toques de verdad los pone el servicio de Android ({@link Captura}, {@link Manos}); aquí
 * solo hay Java puro para poder probarlo contra un PilotoPC de verdad.
 */
public final class Espejo {

    /** La pantalla del móvil (MediaProjection en el teléfono). */
    public interface Captura {
        /** Empezar o seguir mandando imágenes con esta configuración (al {@link Espejo#enviar}). */
        void ver(Config c);

        /** Dejar de capturar: nadie mira (no gastar batería). */
        void pausar();

        /** Una imagen completa cuanto antes (alguien empieza a mirar, se perdió alguna…). */
        void pedirClave();

        /** Hay hueco otra vez para mandar (tras estar lleno). */
        void libre();

        /** Calidad automática: 0 = mínima … 3 = alta. */
        void nivel(int nivel);
    }

    /** Los «dedos» (el servicio de accesibilidad). */
    public interface Manos {
        boolean activas();

        /** Hace lo que pide el PC (toque, rueda, zoom, texto, tecla, boton). Devuelve un aviso para el PC o null. */
        String hacer(JSONObject orden);
    }

    public interface Oyente {
        /** {@link #CONECTANDO}, {@link #ESPERANDO}, {@link #VIENDO}, {@link #RECONECTANDO} o {@link #FIN}. */
        void estado(String fase, String detalle);

        /** El PC pide abrir los ajustes de accesibilidad (para poder tocar). */
        void pedirAccesibilidad();

        /** Otra dirección del PC para volver a conectar (cambió de red), o null para seguir con la misma. */
        String otraRuta();
    }

    /** Lo que pide la ventana del PC. */
    public static final class Config {
        public final List<String> codecs = new ArrayList<>();
        public String calidad = "auto";
        public int fps = 30;

        static Config de(JSONObject o, Config anterior) {
            Config c = new Config();
            JSONArray a = o.optJSONArray("codecs");
            if (a != null) {
                for (int i = 0; i < a.length(); i++) {
                    String x = a.optString(i);
                    if ("h264".equals(x) || "jpeg".equals(x)) c.codecs.add(x);
                }
            } else if (anterior != null) {
                c.codecs.addAll(anterior.codecs);
            }
            if (!c.codecs.contains("jpeg")) c.codecs.add("jpeg");
            String cal = o.optString("calidad", anterior == null ? "auto" : anterior.calidad);
            c.calidad = NIVELES_LISTA.contains(cal) || "auto".equals(cal) ? cal : "auto";
            int fps = o.optInt("fps", anterior == null ? 30 : anterior.fps);
            c.fps = Math.max(5, Math.min(60, fps));
            return c;
        }
    }

    public static final String CONECTANDO = "conectando";
    public static final String ESPERANDO = "esperando";
    public static final String VIENDO = "viendo";
    public static final String RECONECTANDO = "reconectando";
    public static final String FIN = "fin";

    public static final String[] NIVELES = {"minima", "baja", "media", "alta"};
    private static final List<String> NIVELES_LISTA = java.util.Arrays.asList(NIVELES);
    private static final String[] ORDENES = {"toque", "rueda", "zoom", "texto", "tecla", "boton"};

    private final String token;
    private volatile String base;
    private final JSONObject info;
    private final Captura captura;
    private final Manos manos;
    private final Oyente oyente;
    private final ExecutorService dedos = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "espejo-dedos");
        t.setDaemon(true);
        return t;
    });

    private volatile CanalWs canal;
    private volatile boolean cerrado;
    private volatile boolean viendo;
    private volatile boolean pausado;
    private volatile Config config;
    private volatile String pc = "";
    private volatile String fase = "";
    private Thread hilo;
    private Thread latido;

    // ritmo del vídeo
    private final Map<Integer, Long> enVuelo = new LinkedHashMap<>();
    private int n;
    private int maxVuelo = 3;
    private boolean lleno;
    private double rtt;
    private final long t0 = System.nanoTime();
    // estadísticas de cada segundo
    private int fotos;
    private int descartadas;
    private long bytes;
    // calidad automática
    private int nivel = 2;
    private long cambioNivel = System.currentTimeMillis();
    private long bienDesde = System.currentTimeMillis();
    private boolean toques;

    /** Las pruebas lo acortan. */
    public long msRendirse = 3 * 60_000;
    public int msConectar = 10_000;
    public long msLatido = 1000;

    /**
     * @param base  «http://192.168.1.20:8765» o la del túnel
     * @param info  lo que el móvil cuenta de sí mismo: ancho, alto, densidad, modelo, android, app, codecs
     */
    public Espejo(String base, String token, JSONObject info, Captura captura, Manos manos, Oyente oyente) {
        this.base = base;
        this.token = token;
        this.info = info;
        this.captura = captura;
        this.manos = manos;
        this.oyente = oyente;
    }

    public synchronized void empezar() {
        if (hilo != null) return;
        hilo = new Thread(this::bucle, "espejo");
        hilo.setDaemon(true);
        hilo.start();
        latido = new Thread(this::latir, "espejo-latido");
        latido.setDaemon(true);
        latido.start();
    }

    public String fase() {
        return fase;
    }

    public String pc() {
        return pc;
    }

    public boolean viendo() {
        return viendo && !pausado;
    }

    private void fase(String f, String detalle) {
        fase = f;
        try {
            oyente.estado(f, detalle);
        } catch (RuntimeException e) {
            // que un fallo al enseñarlo no corte nada
        }
    }

    // --------------------------------------------------------------------- conexión ----
    private void bucle() {
        long sinConexionDesde = 0;
        long espera = 1000;
        boolean primera = true;
        while (!cerrado) {
            fase(primera ? CONECTANDO : RECONECTANDO, null);
            CanalWs c = null;
            try {
                c = CanalWs.abrir(base, "/ws/movil/espejo", msConectar);
                canal = c;
                c.texto(new JSONObject().put("t", "auth").put("token", token).toString());
                JSONObject hola = new JSONObject(info.toString()).put("t", "hola").put("toques", manos.activas());
                toques = manos.activas();
                c.texto(hola.toString());
                sinConexionDesde = 0;
                espera = 1000;
                primera = false;
                c.leer(new CanalWs.Oyente() {
                    @Override
                    public void texto(String t) {
                        alTexto(t);
                    }

                    @Override
                    public void binario(byte[] datos) {
                        // el PC no manda binarios por aquí
                    }
                });
            } catch (IOException | JSONException e) {
                // se cortó o no se pudo: reintentar
            } finally {
                parado();
                if (c != null) c.close();
                canal = null;
            }
            if (cerrado) break;
            int codigo = c == null ? -1 : c.codigoCierre;
            String fin = motivoFinal(codigo);
            if (fin != null) {
                terminar(fin);
                return;
            }
            if (sinConexionDesde == 0) sinConexionDesde = System.currentTimeMillis();
            if (System.currentTimeMillis() - sinConexionDesde > msRendirse) {
                terminar("Se perdió la conexión con el PC.");
                return;
            }
            fase(RECONECTANDO, null);
            try {
                Thread.sleep(espera);
            } catch (InterruptedException e) {
                break;
            }
            espera = Math.min(8000, espera * 2);
            try {
                String otra = oyente.otraRuta();
                if (otra != null && !otra.isEmpty()) base = otra;
            } catch (RuntimeException e) {
                // seguir con la misma
            }
        }
        if (!FIN.equals(fase)) fase(FIN, null);
    }

    /** Cierres del PC que no tienen arreglo volviendo a conectar. */
    static String motivoFinal(int codigo) {
        switch (codigo) {
            case 4401:
                return "Este móvil ya no está vinculado al PC.";
            case 4403:
                return "El PC tiene apagado el acceso desde otros dispositivos.";
            case 4409:
                return "Se abrió otra vez desde este móvil.";
            case 4400:
                return "El PC no entiende esta versión de la app. Actualiza PilotoPC en el PC.";
            default:
                return null;
        }
    }

    private void terminar(String motivo) {
        cerrado = true;
        fase(FIN, motivo);
    }

    private void parado() {
        if (viendo) {
            viendo = false;
            try {
                captura.pausar();
            } catch (RuntimeException e) {
                // nada
            }
        }
        synchronized (this) {
            enVuelo.clear();
            lleno = false;
        }
    }

    // --------------------------------------------------------------------- recibir ----
    private void alTexto(String t) {
        JSONObject o;
        try {
            o = new JSONObject(t);
        } catch (JSONException e) {
            return;
        }
        String tipo = o.optString("t");
        switch (tipo) {
            case "hola":
                pc = o.optString("pc", "");
                fase(viendo ? VIENDO : ESPERANDO, pc);
                break;
            case "ver":
                if (o.optBoolean("si")) {
                    config = Config.de(o, config);
                    empezarAVer();
                } else {
                    parado();
                    fase(ESPERANDO, pc);
                }
                break;
            case "config":
                config = Config.de(o, config);
                if (viendo && !pausado) captura.ver(config);
                break;
            case "pausa":
                pausado = o.optBoolean("si");
                if (!viendo) break;
                if (pausado) {
                    captura.pausar();
                    synchronized (this) {
                        enVuelo.clear();
                        lleno = false;
                    }
                } else {
                    captura.ver(config);
                }
                break;
            case "clave":
                if (viendo) captura.pedirClave();
                break;
            case "ack":
                ack(o.optInt("n", -1));
                break;
            case "accesibilidad":
                oyente.pedirAccesibilidad();
                break;
            case "parar":
                cerrar();
                terminar("Se dejó de compartir desde el PC.");
                break;
            case "pong":
                break;
            default:
                for (String x : ORDENES) {
                    if (x.equals(tipo)) {
                        orden(o);
                        break;
                    }
                }
        }
    }

    private void empezarAVer() {
        synchronized (this) {
            enVuelo.clear();
            lleno = false;
        }
        viendo = true;
        if (config == null) config = Config.de(new JSONObject(), null);
        if (!"auto".equals(config.calidad)) nivel = NIVELES_LISTA.indexOf(config.calidad);
        if (!pausado) captura.ver(config);
        fase(VIENDO, pc);
    }

    private void orden(JSONObject o) {
        if (cerrado) return;
        dedos.execute(() -> {
            String aviso;
            try {
                aviso = manos.hacer(o);
            } catch (RuntimeException e) {
                aviso = "No pude hacerlo en el móvil: " + e.getMessage();
            }
            if (aviso != null) mandar(json("t", "aviso", "texto", aviso));
        });
    }

    // ---------------------------------------------------------------------- enviar ----
    /** Para que el visor del PC sepa qué viene: {codec, tipo, ancho, alto, motor…}. */
    public void video(JSONObject v) {
        try {
            v.put("t", "video").put("monitor", 1).put("nivel", NIVELES[nivel])
                    .put("calidad", config == null ? "auto" : config.calidad);
            if (!v.has("mon_ancho")) v.put("mon_ancho", v.optInt("ancho")).put("mon_alto", v.optInt("alto"));
        } catch (JSONException e) {
            return;
        }
        maxVuelo = "jpeg".equals(v.optString("tipo")) ? 2 : 3;
        synchronized (this) {
            enVuelo.clear();
            lleno = false;
        }
        mandar(v);
    }

    /** ¿Se puede mandar otra imagen ya? (Si no, la captura se la salta: el PC aún no pintó las anteriores.) */
    public synchronized boolean hueco() {
        if (!viendo || pausado || canal == null) return false;
        if (!enVuelo.isEmpty()) {
            long masVieja = enVuelo.values().iterator().next();
            if (System.nanoTime() - masVieja > 5_000_000_000L) {     // se perdió algún acuse: no quedarse colgado
                enVuelo.clear();
                lleno = false;
                return true;
            }
        }
        if (enVuelo.size() >= maxVuelo) {
            lleno = true;
            return false;
        }
        return true;
    }

    /** Cuenta una imagen que no se mandó por falta de hueco (para las estadísticas y la calidad automática). */
    public synchronized void descartada() {
        descartadas++;
    }

    /**
     * Manda una imagen: tipo 1 = H.264 clave, 2 = H.264 delta, 3 = JPEG. false si no se pudo (sin conexión).
     */
    public boolean enviar(int tipo, byte[] datos, int desde, int largo) {
        CanalWs c = canal;
        if (c == null || !viendo || pausado) return false;
        int num;
        synchronized (this) {
            num = ++n;
            enVuelo.put(num, System.nanoTime());
            fotos++;
            bytes += largo + 9;
        }
        int ms = (int) ((System.nanoTime() - t0) / 1_000_000L);
        byte[] cab = {(byte) tipo, (byte) (num >>> 24), (byte) (num >>> 16), (byte) (num >>> 8), (byte) num,
                (byte) (ms >>> 24), (byte) (ms >>> 16), (byte) (ms >>> 8), (byte) ms};
        try {
            c.binario(cab, datos, desde, largo);
            return true;
        } catch (IOException e) {
            c.close();
            return false;
        }
    }

    private void ack(int num) {
        boolean avisar;
        synchronized (this) {
            Long t = enVuelo.remove(num);
            if (t != null) {
                double r = (System.nanoTime() - t) / 1e9;
                rtt = rtt == 0 ? r : rtt * 0.8 + r * 0.2;
            }
            // los anteriores también se dan por vistos (el PC se salta imágenes viejas)
            Iterator<Integer> it = enVuelo.keySet().iterator();
            while (it.hasNext()) {
                if (it.next() - num < 0) it.remove();
            }
            avisar = lleno && enVuelo.size() < maxVuelo;
            if (avisar) lleno = false;
        }
        if (avisar && viendo) captura.libre();
    }

    /** Cambió algo del móvil (giró, se activó la accesibilidad…): que el PC lo sepa. */
    public void estadoMovil(JSONObject cambios) {
        try {
            cambios.put("t", "estado");
        } catch (JSONException e) {
            return;
        }
        mandar(cambios);
    }

    private void mandar(JSONObject o) {
        CanalWs c = canal;
        if (c == null) return;
        try {
            c.texto(o.toString());
        } catch (IOException e) {
            c.close();
        }
    }

    private static JSONObject json(Object... kv) {
        JSONObject o = new JSONObject();
        try {
            for (int i = 0; i + 1 < kv.length; i += 2) o.put((String) kv[i], kv[i + 1]);
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
        return o;
    }

    // ---------------------------------------------------------- cada segundo ----
    private void latir() {
        long ventana = System.currentTimeMillis();
        while (!cerrado) {
            try {
                Thread.sleep(msLatido);
            } catch (InterruptedException e) {
                return;
            }
            CanalWs c = canal;
            if (c == null) continue;
            boolean t = manos.activas();
            if (t != toques) {
                toques = t;
                estadoMovil(json("toques", t));
            }
            long ahora = System.currentTimeMillis();
            double dt = Math.max(0.001, (ahora - ventana) / 1000.0);
            ventana = ahora;
            int f;
            int d;
            long b;
            double r;
            synchronized (this) {
                f = fotos;
                d = descartadas;
                b = bytes;
                r = rtt;
                fotos = 0;
                descartadas = 0;
                bytes = 0;
            }
            if (!viendo || pausado) continue;
            double atasco = f + d == 0 ? 0 : d / (double) (f + d);
            mandar(json("t", "stats", "fps", Math.round(f / dt * 10) / 10.0, "kbps", Math.round(b * 8 / dt / 1000),
                    "rtt", Math.round(r * 1000), "nivel", NIVELES[nivel], "atasco", Math.round(atasco * 100) / 100.0));
            calidadAuto(atasco, r, ahora);
        }
    }

    private void calidadAuto(double atasco, double r, long ahora) {
        Config c = config;
        if (c == null || !"auto".equals(c.calidad)) return;
        boolean mal = atasco > 0.35 || r > 0.45;
        if (!mal && (atasco > 0.1 || r > 0.15)) bienDesde = ahora;
        if (mal) {
            bienDesde = ahora;
            if (nivel > 0 && ahora - cambioNivel > 3000) {
                nivel--;
                cambioNivel = ahora;
                captura.nivel(nivel);
            }
        } else if (nivel < NIVELES.length - 1 && ahora - bienDesde > 8000 && ahora - cambioNivel > 8000) {
            nivel++;
            cambioNivel = ahora;
            bienDesde = ahora;
            captura.nivel(nivel);
        }
    }

    public int nivel() {
        return nivel;
    }

    /** Cortar (el móvil deja de compartir). */
    public void cerrar() {
        cerrado = true;
        CanalWs c = canal;
        if (c != null) c.cerrar(1000);
        Thread h = hilo;
        if (h != null) h.interrupt();
        Thread l = latido;
        if (l != null) l.interrupt();
        dedos.shutdownNow();
        parado();
    }
}
