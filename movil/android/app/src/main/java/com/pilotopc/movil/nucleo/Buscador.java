package com.pilotopc.movil.nucleo;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.Callable;
import java.util.concurrent.CompletionService;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorCompletionService;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Encuentra el mejor camino hasta un PC vinculado, desde cualquier red:
 * <ol>
 *   <li>la WiFi de casa (las direcciones que dio el PC, y si cambió de IP, preguntando a la red por UDP);</li>
 *   <li>si no está en la WiFi, Internet: la dirección del túnel que el PC publica cifrada en su cita.</li>
 * </ol>
 * Comprueba siempre que al otro lado está ESE PC (su identificador) y que la llave del móvil sigue valiendo.
 * También canjea el código del QR al vincular. Java puro para poder probarlo fuera del teléfono.
 */
public final class Buscador {

    /** Un camino que funciona. */
    public static final class Ruta {
        /** «http://192.168.1.20:8765» o «https://xxx.trycloudflare.com» (sin barra final). */
        public final String base;
        /** true = por Internet (túnel); false = por la WiFi. */
        public final boolean internet;

        Ruta(String base, boolean internet) {
            this.base = base;
            this.internet = internet;
        }

        @Override
        public String toString() {
            return (internet ? "internet " : "wifi ") + base;
        }
    }

    /** Por qué no se pudo: {@link #codigo} para la app, el mensaje para la persona. */
    public static final class Fallo extends Exception {
        private static final long serialVersionUID = 1L;
        /** desvinculado · remoto_off · internet_off · cerrado · bloqueado · codigo · sin_internet · no_responde · otro */
        public final String codigo;

        public Fallo(String codigo, String texto) {
            super(texto);
            this.codigo = codigo;
        }
    }

    /** Nada (pruebas) o el registro de la app. */
    public interface Registro {
        void log(String texto);
    }

    public int msWifi = 1800;
    public int msInternet = 10000;
    public int msDifusion = 1300;
    public boolean difusion = true;
    /** false = el móvil no está en ninguna WiFi (datos móviles): ni se prueba la red de casa. */
    public volatile boolean hayWifi = true;
    private final ExecutorService hilos;
    private final Registro registro;

    public Buscador(Registro registro) {
        this.registro = registro != null ? registro : t -> { };
        AtomicInteger n = new AtomicInteger();
        hilos = Executors.newCachedThreadPool(r -> {
            Thread t = new Thread(r, "buscador-" + n.incrementAndGet());
            t.setDaemon(true);
            return t;
        });
    }

    // ------------------------------------------------------------------------- buscar ----
    /**
     * El mejor camino hasta el PC, comprobando la llave. Actualiza en {@code p} lo que haya aprendido
     * (direcciones nuevas, túnel, última ruta): luego hay que guardarlo.
     */
    public Ruta buscar(PcGuardado p) throws Fallo {
        Future<JSONObject> anuncio = p.cita == null ? null : hilos.submit(() -> p.cita.ultimoAnuncio(p.pc, msInternet));
        boolean wifiAhora = hayWifi;
        Future<List<Descubridor.Pc>> udp = difusion && wifiAhora ? hilos.submit(() -> {
            Map<String, Descubridor.Pc> m = Collections.synchronizedMap(new LinkedHashMap<>());
            Descubridor.porDifusion(m, msDifusion);
            synchronized (m) {
                return new ArrayList<>(m.values());
            }
        }) : null;

        // 1) la WiFi: lo que ya sabemos
        Set<String> probadas = new LinkedHashSet<>();
        List<String> wifi = new ArrayList<>();
        if (wifiAhora) {
            if (p.ultimaRuta != null && !esInternet(p.ultimaRuta)) wifi.add(p.ultimaRuta);
            for (String u : p.lan) wifi.add(Vinculo.sinBarra(u));
        }
        String base = primero(wifi, p.pc, msWifi, probadas);

        // 2) la WiFi: preguntando a la red (el PC cambió de IP)
        if (base == null && udp != null) {
            List<String> nuevas = new ArrayList<>();
            for (Descubridor.Pc x : esperar(udp, msDifusion + 600, Collections.emptyList())) {
                if (p.pc.equals(x.id)) nuevas.add(x.base());
            }
            base = primero(nuevas, p.pc, msWifi, probadas);
        }

        // 3) Internet: lo que publica el PC en su cita
        JSONObject a = null;
        boolean citaRota = false;
        if (base == null && anuncio != null) {
            try {
                a = anuncio.get(msInternet + 1000L, TimeUnit.MILLISECONDS);
            } catch (ExecutionException | TimeoutException e) {
                citaRota = true;
                registro.log("No pude leer la cita: " + causa(e));
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                throw new Fallo("otro", "Búsqueda cancelada.");
            }
            if (a != null) {
                List<String> lanNueva = new ArrayList<>();
                for (String u : Json.cadenas(a, "lan")) lanNueva.add(Vinculo.sinBarra(u));
                if (!lanNueva.isEmpty()) p.lan = lanNueva;
                if (wifiAhora) base = primero(lanNueva, p.pc, msWifi, probadas);   // ¿la WiFi con la IP nueva?
                String url = Json.cadena(a, "url");
                if (url != null) p.tun = Vinculo.sinBarra(url);
            }
        }
        boolean internet = false;
        if (base == null) {
            List<String> tuneles = new ArrayList<>();
            if (a != null && Json.cadena(a, "url") != null) tuneles.add(Vinculo.sinBarra(Json.cadena(a, "url")));
            else if (p.tun != null && (a == null || citaRota)) tuneles.add(p.tun);  // sin cita: probar el último túnel
            base = primero(tuneles, p.pc, msInternet, probadas);
            internet = base != null;
        }
        if (base == null) throw sinCamino(p, a, citaRota);

        comprobarLlave(base, p);
        p.ultimaRuta = base;
        if (internet) p.tun = base;
        registro.log("Conectado " + (internet ? "por Internet" : "por la WiFi") + ": " + base);
        return new Ruta(base, internet);
    }

    /** ¿Se llega al PC por la WiFi ahora mismo? (para pasar del túnel a la WiFi al llegar a casa). Sin llave. */
    public Ruta wifi(PcGuardado p) {
        if (!hayWifi) return null;
        List<String> wifi = new ArrayList<>();
        for (String u : p.lan) wifi.add(Vinculo.sinBarra(u));
        String base = primero(wifi, p.pc, msWifi, new LinkedHashSet<>());
        if (base == null && difusion) {
            Map<String, Descubridor.Pc> m = Collections.synchronizedMap(new LinkedHashMap<>());
            Descubridor.porDifusion(m, msDifusion);
            List<String> nuevas = new ArrayList<>();
            synchronized (m) {
                for (Descubridor.Pc x : m.values()) if (p.pc.equals(x.id)) nuevas.add(x.base());
            }
            base = primero(nuevas, p.pc, msWifi, new LinkedHashSet<>());
        }
        return base == null ? null : new Ruta(base, false);
    }

    private Fallo sinCamino(PcGuardado p, JSONObject a, boolean citaRota) {
        String motivo = Json.cadena(a, "motivo", "");
        if (a != null && Json.cadena(a, "url") == null) {
            if (motivo.equals("apagado")) {
                return new Fallo("internet_off", "En «" + p.nombre + "» está apagado el acceso «Desde cualquier red». "
                        + "Conecta el móvil a la WiFi de casa o actívalo en el PC.");
            }
            if (motivo.equals("cerrado")) return new Fallo("cerrado", "PilotoPC está cerrado en «" + p.nombre + "».");
        }
        if (p.cita == null) {
            return new Fallo("no_encontrado", "No aparece en esta WiFi. Comprueba que está encendido, con PilotoPC abierto "
                    + "y en la misma red (o activa en el PC «Desde cualquier red» para entrar desde fuera).");
        }
        if (citaRota) {
            return new Fallo("sin_internet", "No encuentro «" + p.nombre + "» en esta WiFi y no hay Internet para buscarlo fuera.");
        }
        return new Fallo("no_responde", "«" + p.nombre + "» parece apagado o sin Internet.");
    }

    private void comprobarLlave(String base, PcGuardado p) throws Fallo {
        Http.Respuesta r;
        try {
            r = Http.pedir("GET", base + "/api/sesion", p.token, null, esInternet(base) ? msInternet : msWifi + 2000, msInternet);
        } catch (IOException e) {
            throw new Fallo("no_responde", "«" + p.nombre + "» ha dejado de responder.");
        }
        if (r.ok()) {
            String nombre = Json.cadena(r.json().optJSONObject("pc"), "nombre");
            if (nombre != null && !nombre.isEmpty()) p.nombre = nombre;
            return;
        }
        String c = r.codigo();
        if (c.equals("pin")) return;
        if (c.equals("remoto_off")) throw new Fallo("remoto_off", "El acceso desde el móvil está apagado en «" + p.nombre + "».");
        if (c.equals("bloqueado") || r.estado == 429) throw new Fallo("bloqueado", r.error());
        if (r.estado == 401) {
            throw new Fallo("desvinculado", "Lo han quitado de los dispositivos de «" + p.nombre + "». Vuelve a escanear su código para entrar.");
        }
        throw new Fallo("otro", r.error());
    }

    // --------------------------------------------------------------------- vincular ----
    /** Canjea el código del QR por la llave de este móvil. */
    public PcGuardado vincular(Vinculo v, String nombreMovil, String modelo) throws Fallo {
        Set<String> probadas = new LinkedHashSet<>();
        String base = hayWifi ? primero(v.lan, v.pc, msWifi, probadas) : null;
        boolean internet = false;
        if (base == null && v.tun != null) {
            // la dirección del túnel puede tardar unos segundos en funcionar tras encender el PC
            for (int i = 0; i < 3 && base == null; i++) {
                base = primero(Collections.singletonList(v.tun), v.pc, msInternet, new LinkedHashSet<>());
                if (base == null) dormir(1500L * (i + 1));
            }
            internet = base != null;
        }
        if (base == null && v.cita != null) {                         // el túnel cambió desde que salió el QR
            try {
                JSONObject a = v.cita.ultimoAnuncio(v.pc, msInternet);
                String url = Json.cadena(a, "url");
                if (url != null) {
                    base = primero(Collections.singletonList(Vinculo.sinBarra(url)), v.pc, msInternet, probadas);
                    internet = base != null;
                }
            } catch (IOException e) {
                registro.log("No pude leer la cita: " + e.getMessage());
            }
        }
        if (base == null) {
            throw new Fallo("no_responde", v.lan.isEmpty() && v.tun == null
                    ? "Activa en el PC «Acceso desde el móvil» y vuelve a generar el código."
                    : "No llego al PC. Conecta el móvil a la misma WiFi que el PC (o activa en el PC «Desde cualquier red») y prueba otra vez.");
        }
        return canjear(v, base, internet, nombreMovil, modelo);
    }

    private PcGuardado canjear(Vinculo v, String base, boolean internet, String nombreMovil, String modelo) throws Fallo {
        JSONObject cuerpo = new JSONObject();
        try {
            cuerpo.put("codigo", v.codigo).put("nombre", nombreMovil).put("modelo", modelo).put("recordar", true);
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
        Http.Respuesta r;
        try {
            r = Http.pedir("POST", base + "/api/vincular", null, cuerpo, msInternet, msInternet);
        } catch (IOException e) {
            throw new Fallo("no_responde", "Se cortó la conexión con el PC al vincular. Prueba otra vez.");
        }
        JSONObject d = r.json();
        String token = Json.cadena(d, "token");
        if (!r.ok() || token == null) {
            if (r.estado == 401) throw new Fallo("codigo", "El código ha caducado o ya se usó. Genera uno nuevo en el PC.");
            if (r.estado == 429) throw new Fallo("bloqueado", r.error());
            if (r.codigo().equals("remoto_off")) throw new Fallo("remoto_off", "Activa en el PC «Acceso desde el móvil».");
            throw new Fallo("otro", r.error());
        }
        JSONObject pcJ = d.optJSONObject("pc");
        String nombre = Json.cadena(pcJ, "nombre", v.nombre);
        String disp = Json.cadena(d.optJSONObject("dispositivo"), "id", "");
        PcGuardado p = new PcGuardado(v.pc, nombre, token, disp, v.cita, v.lan, v.tun);
        p.ultimaRuta = base;
        if (internet) p.tun = base;
        p.ultimoUso = System.currentTimeMillis();
        registro.log("Vinculado con «" + nombre + "» " + (internet ? "por Internet" : "por la WiFi"));
        return p;
    }

    /** Sin cámara: canjea el código corto («ABCD-EFGH») en un PC encontrado en la WiFi. Sin cita hasta ponerse al día. */
    public PcGuardado vincularCodigo(String base, String pc, String nombrePc, String codigo, String nombreMovil, String modelo)
            throws Fallo {
        String limpio = codigo == null ? "" : codigo.trim();
        if (limpio.replaceAll("[^A-Za-z0-9]", "").length() != 8) {
            throw new Fallo("codigo", "El código tiene 8 letras y números, como «ABCD-EFGH».");
        }
        if (!esElPc(base, pc, msWifi)) throw new Fallo("no_responde", "Ese PC ya no responde en la WiFi. Vuelve a buscar.");
        Vinculo v = Vinculo.manual(pc, nombrePc, limpio, base);
        return canjear(v, base, false, nombreMovil, modelo);
    }

    // ------------------------------------------------------------------- utilidades ----
    /** De varias direcciones, la primera que conteste que es ese PC (todas a la vez). null si ninguna. */
    String primero(List<String> bases, String pc, int ms, Set<String> probadas) {
        List<String> nuevas = new ArrayList<>();
        for (String b : bases) if (b != null && probadas.add(b)) nuevas.add(b);
        if (nuevas.isEmpty()) return null;
        CompletionService<String> cs = new ExecutorCompletionService<>(hilos);
        List<Future<String>> fs = new ArrayList<>();
        for (String b : nuevas) {
            Callable<String> c = () -> esElPc(b, pc, ms) ? b : null;
            fs.add(cs.submit(c));
        }
        long fin = System.currentTimeMillis() + ms + 2500L;
        try {
            for (int i = 0; i < fs.size(); i++) {
                long queda = fin - System.currentTimeMillis();
                if (queda <= 0) break;
                Future<String> f = cs.poll(queda, TimeUnit.MILLISECONDS);
                if (f == null) break;
                try {
                    String r = f.get();
                    if (r != null) return r;
                } catch (ExecutionException | RuntimeException e) {
                    // ese no: los demás siguen
                }
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        } finally {
            for (Future<String> f : fs) f.cancel(true);
        }
        return null;
    }

    /** ¿En esa dirección hay un PilotoPC, y es este? */
    static boolean esElPc(String base, String pc, int ms) {
        try {
            Http.Respuesta r = Http.pedir("GET", base + "/api/hola", null, null, ms, ms + 1500);
            if (!r.ok()) return false;
            JSONObject h = r.json();
            return "PilotoPC".equals(Json.cadena(h, "app")) && pc.equals(Json.cadena(h, "pc"));
        } catch (IOException | RuntimeException e) {
            return false;
        }
    }

    static boolean esInternet(String base) {
        return base.startsWith("https://");
    }

    private static <T> T esperar(Future<T> f, long ms, T defecto) {
        try {
            return f.get(ms, TimeUnit.MILLISECONDS);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return defecto;
        } catch (ExecutionException | TimeoutException e) {
            return defecto;
        }
    }

    private static String causa(Exception e) {
        Throwable t = e instanceof ExecutionException && e.getCause() != null ? e.getCause() : e;
        return t.getClass().getSimpleName() + ": " + t.getMessage();
    }

    private static void dormir(long ms) {
        try {
            Thread.sleep(ms);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }

    public void cerrar() {
        hilos.shutdownNow();
    }
}
