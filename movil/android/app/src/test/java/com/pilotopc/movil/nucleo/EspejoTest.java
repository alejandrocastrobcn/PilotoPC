package com.pilotopc.movil.nucleo;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;
import static org.junit.Assume.assumeTrue;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.After;
import org.junit.BeforeClass;
import org.junit.Test;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.List;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * «Manejar el móvil desde el PC» de punta a punta, sin teléfono: el núcleo del espejo (lo que corre en el móvil)
 * contra un PilotoPC de verdad, y una ventana del PC hecha con el mismo canal WebSocket. La captura y los dedos
 * son de imitación (lo de Android se prueba en el emulador). Solo con PILOTOPC_V2.
 */
public class EspejoTest {

    private static JSONObject cfg;
    private static String local;
    private static String baseLocal;

    @BeforeClass
    public static void preparar() throws Exception {
        String ruta = System.getenv("PILOTOPC_V2");
        assumeTrue("Sin PilotoPC de prueba (PILOTOPC_V2)", ruta != null && !ruta.isEmpty() && new File(ruta).isFile());
        cfg = new JSONObject(new String(Files.readAllBytes(new File(ruta).toPath()), StandardCharsets.UTF_8));
        local = cfg.getString("local");
        baseLocal = "http://127.0.0.1:" + cfg.getInt("puerto");
        IntegracionTest.confiarEnElTunel(cfg.getString("tunel"));
    }

    private final List<AutoCloseable> cerrar = new CopyOnWriteArrayList<>();

    @After
    public void limpiar() throws Exception {
        for (AutoCloseable c : cerrar) c.close();
    }

    // ------------------------------------------------------------------- ayudas ----
    private static Http.Respuesta comoPc(String metodo, String ruta, JSONObject cuerpo) throws IOException {
        return Http.pedir(metodo, baseLocal + ruta, local, cuerpo, 5000, 15000);
    }

    private static PcGuardado vincular(String nombre) throws Exception {
        Http.Respuesta r = comoPc("POST", "/api/dispositivos/codigo", new JSONObject().put("tipo", "movil"));
        assertTrue(r.texto(), r.ok());
        Buscador b = new Buscador(t -> { });
        b.msWifi = 1500;
        b.msInternet = 8000;
        return b.vincular(Vinculo.leer(r.json().getString("texto")), nombre, "Pixel Espejo");
    }

    /** Captura de imitación: al «ver» manda JPEG falsos mientras haya hueco (como Fotos en el móvil). */
    static final class CapturaFalsa implements Espejo.Captura {
        Espejo e;
        final BlockingQueue<String> llamadas = new LinkedBlockingQueue<>();
        final AtomicInteger enviadas = new AtomicInteger();
        final AtomicInteger niveles = new AtomicInteger(-1);
        volatile boolean activa;
        volatile Espejo.Config ultima;
        private Thread hilo;

        @Override
        public synchronized void ver(Espejo.Config c) {
            ultima = c;
            llamadas.add("ver " + c.codecs + " " + c.calidad + " " + c.fps);
            try {
                e.video(new JSONObject().put("codec", "jpeg").put("tipo", "jpeg").put("ancho", 360).put("alto", 780)
                        .put("motor", "prueba"));
            } catch (Exception x) {
                throw new IllegalStateException(x);
            }
            activa = true;
            if (hilo == null) {
                hilo = new Thread(() -> {
                    byte[] foto = new byte[3000];
                    foto[0] = (byte) 0xFF;
                    foto[1] = (byte) 0xD8;
                    while (!Thread.currentThread().isInterrupted()) {
                        if (activa && e.hueco()) {
                            if (e.enviar(3, foto, 0, foto.length)) enviadas.incrementAndGet();
                        }
                        try {
                            Thread.sleep(15);
                        } catch (InterruptedException x) {
                            return;
                        }
                    }
                }, "captura-falsa");
                hilo.setDaemon(true);
                hilo.start();
            }
        }

        @Override
        public void pausar() {
            activa = false;
            llamadas.add("pausar");
        }

        @Override
        public void pedirClave() {
            llamadas.add("clave");
        }

        @Override
        public void libre() {
            // el hilo mira hueco() solo
        }

        @Override
        public void nivel(int n) {
            niveles.set(n);
        }

        void parar() {
            if (hilo != null) hilo.interrupt();
        }
    }

    static final class ManosFalsas implements Espejo.Manos {
        final BlockingQueue<JSONObject> ordenes = new LinkedBlockingQueue<>();
        volatile boolean activas = true;

        @Override
        public boolean activas() {
            return activas;
        }

        @Override
        public String hacer(JSONObject o) {
            ordenes.add(o);
            return "texto".equals(o.optString("t")) && o.optString("texto").equals("¿aviso?") ? "Toca primero un campo" : null;
        }
    }

    static final class OyenteFalso implements Espejo.Oyente {
        final BlockingQueue<String> fases = new LinkedBlockingQueue<>();
        final AtomicInteger accesibilidad = new AtomicInteger();
        volatile String ultimoDetalle;

        @Override
        public void estado(String fase, String detalle) {
            ultimoDetalle = detalle;
            fases.add(fase + (detalle == null ? "" : " | " + detalle));
        }

        @Override
        public void pedirAccesibilidad() {
            accesibilidad.incrementAndGet();
        }

        @Override
        public String otraRuta() {
            return null;
        }
    }

    /** Lo que corre en el móvil, con piezas de imitación. */
    final class Movil implements AutoCloseable {
        final CapturaFalsa captura = new CapturaFalsa();
        final ManosFalsas manos = new ManosFalsas();
        final OyenteFalso oyente = new OyenteFalso();
        final Espejo espejo;

        Movil(PcGuardado p) throws Exception {
            JSONObject info = new JSONObject().put("ancho", 1080).put("alto", 2340).put("densidad", 420)
                    .put("modelo", "Pixel Espejo").put("android", 34).put("app", "2.2.0")
                    .put("codecs", new JSONArray().put("h264").put("jpeg"));
            espejo = new Espejo(p.ultimaRuta, p.token, info, captura, manos, oyente);
            espejo.msLatido = 300;
            captura.e = espejo;
            cerrar.add(this);
            espejo.empezar();
        }

        String esperarFase(String empieza, long ms) throws InterruptedException {
            long fin = System.currentTimeMillis() + ms;
            while (System.currentTimeMillis() < fin) {
                String f = oyente.fases.poll(100, TimeUnit.MILLISECONDS);
                if (f != null && f.startsWith(empieza)) return f;
            }
            return null;
        }

        @Override
        public void close() {
            captura.parar();
            espejo.cerrar();
        }
    }

    /** La ventana del PC (lo que hace visor.ts), con el canal WebSocket de la app. */
    final class Ventana implements AutoCloseable {
        final CanalWs c;
        final BlockingQueue<JSONObject> textos = new LinkedBlockingQueue<>();
        final BlockingQueue<byte[]> imagenes = new LinkedBlockingQueue<>();
        final AtomicBoolean confirmar = new AtomicBoolean(true);
        final Thread lector;

        Ventana(String movil, String token) throws IOException {
            c = CanalWs.abrir(baseLocal, "/ws/espejo?movil=" + movil, 5000);
            c.texto("{\"t\":\"auth\",\"token\":\"" + token + "\"}");
            lector = new Thread(() -> {
                try {
                    c.leer(new CanalWs.Oyente() {
                        @Override
                        public void texto(String t) {
                            try {
                                textos.add(new JSONObject(t));
                            } catch (Exception e) {
                                throw new IllegalStateException(e);
                            }
                        }

                        @Override
                        public void binario(byte[] d) {
                            imagenes.add(d);
                            if (confirmar.get()) mandar("{\"t\":\"ack\",\"n\":" + numero(d) + "}");
                        }
                    });
                } catch (IOException e) {
                    // cerrado
                }
            }, "ventana");
            lector.setDaemon(true);
            lector.start();
            cerrar.add(this);
        }

        void mandar(String s) {
            try {
                c.texto(s);
            } catch (IOException e) {
                throw new IllegalStateException(e);
            }
        }

        JSONObject esperar(String tipo, long ms) throws InterruptedException {
            long fin = System.currentTimeMillis() + ms;
            while (System.currentTimeMillis() < fin) {
                JSONObject o = textos.poll(100, TimeUnit.MILLISECONDS);
                if (o != null && o.optString("t").equals(tipo)) return o;
            }
            return null;
        }

        int cierre(long ms) throws InterruptedException {
            lector.join(ms);
            return c.codigoCierre;
        }

        @Override
        public void close() {
            c.close();
        }
    }

    static long numero(byte[] d) {
        return ((d[1] & 0xFFL) << 24) | ((d[2] & 0xFF) << 16) | ((d[3] & 0xFF) << 8) | (d[4] & 0xFF);
    }

    // ------------------------------------------------------------------- pruebas ----
    @Test
    public void verYManejarDePuntaAPunta() throws Exception {
        PcGuardado p = vincular("Móvil espejo");
        Movil m = new Movil(p);
        assertNotNull("conecta y espera a que el PC mire", m.esperarFase(Espejo.ESPERANDO, 15000));

        // el PC lo ve en su lista
        JSONArray lista = comoPc("GET", "/api/espejo", null).json().getJSONArray("moviles");
        JSONObject yo = null;
        for (int i = 0; i < lista.length(); i++) if (lista.getJSONObject(i).getString("id").equals(p.dispositivo)) yo = lista.getJSONObject(i);
        assertNotNull(yo);
        assertTrue("compartiendo", yo.getBoolean("compartiendo"));
        assertTrue("puede tocar", yo.getBoolean("toques"));
        assertEquals(34, yo.getInt("android"));

        // abrir la ventana: hola → config → el móvil empieza a mandar
        Ventana v = new Ventana(p.dispositivo, local);
        JSONObject hola = v.esperar("hola", 5000);
        assertNotNull(hola);
        assertTrue(hola.getBoolean("conectado"));
        assertTrue(hola.getBoolean("control"));
        assertEquals("Móvil espejo", hola.getJSONObject("movil").getString("nombre"));
        v.mandar("{\"t\":\"config\",\"codecs\":[\"h264\",\"vp8\",\"jpeg\"],\"calidad\":\"media\",\"fps\":30}");
        String ver = m.captura.llamadas.poll(5, TimeUnit.SECONDS);
        assertEquals("ver [h264, jpeg] media 30", ver);
        assertNotNull("pasa a «viendo»", m.esperarFase(Espejo.VIENDO, 5000));
        JSONObject video = v.esperar("video", 5000);
        assertNotNull(video);
        assertEquals("jpeg", video.getString("tipo"));
        assertEquals("media", video.getString("nivel"));
        assertTrue(video.getInt("mon_ancho") > 0);
        for (int i = 0; i < 20; i++) assertNotNull("imagen " + i, v.imagenes.poll(5, TimeUnit.SECONDS));
        byte[] una = v.imagenes.poll(5, TimeUnit.SECONDS);
        assertNotNull(una);
        assertEquals("tipo 3 = JPEG", 3, una[0]);
        assertEquals((byte) 0xFF, una[9]);
        assertEquals((byte) 0xD8, una[10]);
        JSONObject stats = v.esperar("stats", 5000);
        assertNotNull("el móvil cuenta cómo va", stats);
        assertTrue(stats.has("fps") && stats.has("rtt") && stats.has("kbps"));

        // sin acuses el móvil no manda más de 2 imágenes (JPEG) en vuelo
        v.confirmar.set(false);
        Thread.sleep(400);
        v.imagenes.clear();
        Thread.sleep(1200);
        assertTrue("como mucho 2 sin confirmar (" + v.imagenes.size() + ")", v.imagenes.size() <= 2);
        v.confirmar.set(true);
        for (byte[] d : v.imagenes) v.mandar("{\"t\":\"ack\",\"n\":" + numero(d) + "}");
        v.imagenes.clear();
        assertNotNull("y sigue al confirmar", v.imagenes.poll(5, TimeUnit.SECONDS));

        // ratón y teclado → manos del móvil (en orden), con tildes
        v.mandar("{\"t\":\"toque\",\"a\":\"abajo\",\"x\":0.25,\"y\":0.5}");
        v.mandar("{\"t\":\"toque\",\"a\":\"mover\",\"x\":0.3,\"y\":0.45}");
        v.mandar("{\"t\":\"toque\",\"a\":\"arriba\",\"x\":0.35,\"y\":0.4}");
        v.mandar("{\"t\":\"texto\",\"texto\":\"Hola, ¿qué tal? ñ 😀\"}");
        v.mandar("{\"t\":\"tecla\",\"k\":\"intro\"}");
        v.mandar("{\"t\":\"boton\",\"b\":\"inicio\"}");
        v.mandar("{\"t\":\"rueda\",\"x\":0.5,\"y\":0.5,\"dy\":2}");
        v.mandar("{\"t\":\"zoom\",\"x\":0.5,\"y\":0.5,\"factor\":1.6}");
        String[] esperado = {"toque abajo", "toque mover", "toque arriba", "texto", "tecla", "boton", "rueda", "zoom"};
        for (String e : esperado) {
            JSONObject o = m.manos.ordenes.poll(5, TimeUnit.SECONDS);
            assertNotNull(e, o);
            assertTrue(e + " ≠ " + o, (o.getString("t") + " " + o.optString("a")).trim().equals(e));
            if (o.getString("t").equals("texto")) assertEquals("Hola, ¿qué tal? ñ 😀", o.getString("texto"));
            if (o.getString("t").equals("toque") && o.getString("a").equals("abajo")) assertEquals(0.25, o.getDouble("x"), 1e-9);
        }
        // un aviso del móvil le llega a la ventana
        v.mandar("{\"t\":\"texto\",\"texto\":\"¿aviso?\"}");
        JSONObject aviso = v.esperar("aviso", 5000);
        assertNotNull(aviso);
        assertEquals("Toca primero un campo", aviso.getString("texto"));
        // pedir la accesibilidad
        v.mandar("{\"t\":\"accesibilidad\"}");
        long fin = System.currentTimeMillis() + 5000;
        while (m.oyente.accesibilidad.get() == 0 && System.currentTimeMillis() < fin) Thread.sleep(50);
        assertEquals(1, m.oyente.accesibilidad.get());

        // pedir imagen completa y cambiar calidad
        m.captura.llamadas.clear();
        v.mandar("{\"t\":\"clave\"}");
        assertEquals("clave", m.captura.llamadas.poll(5, TimeUnit.SECONDS));
        v.mandar("{\"t\":\"config\",\"calidad\":\"baja\"}");
        String cambio = m.captura.llamadas.poll(5, TimeUnit.SECONDS);
        assertNotNull(cambio);
        assertTrue(cambio, cambio.startsWith("ver [h264, jpeg] baja"));

        // la ventana pasa a segundo plano: el móvil deja de capturar; vuelve: sigue
        m.captura.llamadas.clear();
        v.mandar("{\"t\":\"pausa\",\"si\":true}");
        assertEquals("pausar", m.captura.llamadas.poll(5, TimeUnit.SECONDS));
        v.mandar("{\"t\":\"pausa\",\"si\":false}");
        String sigue = m.captura.llamadas.poll(5, TimeUnit.SECONDS);
        assertNotNull(sigue);
        assertTrue(sigue, sigue.startsWith("ver "));

        // el móvil se queda sin accesibilidad: la ventana se entera (solo ver)
        m.manos.activas = false;
        JSONObject cambioMovil = v.esperar("movil", 5000);
        assertNotNull("la ventana sabe que ya no se puede tocar", cambioMovil);
        assertFalse(cambioMovil.getBoolean("control"));
        m.manos.activas = true;
        cambioMovil = v.esperar("movil", 5000);
        assertNotNull(cambioMovil);
        assertTrue(cambioMovil.getBoolean("control"));

        // cerrar la ventana: el móvil deja de capturar pero sigue conectado
        m.captura.llamadas.clear();
        v.close();
        assertEquals("pausar", m.captura.llamadas.poll(5, TimeUnit.SECONDS));
        assertNotNull(m.esperarFase(Espejo.ESPERANDO, 5000));

        // otra ventana más tarde: se ve al momento
        Ventana v2 = new Ventana(p.dispositivo, local);
        assertNotNull(v2.esperar("hola", 5000));
        v2.mandar("{\"t\":\"config\",\"codecs\":[\"jpeg\"],\"calidad\":\"auto\",\"fps\":30}");
        assertNotNull(v2.esperar("video", 5000));
        assertNotNull(v2.imagenes.poll(5, TimeUnit.SECONDS));

        // «Dejar de compartir» desde el PC: el móvil termina y la ventana lo sabe
        assertTrue(comoPc("POST", "/api/espejo/parar", new JSONObject().put("movil", p.dispositivo)).ok());
        String finTexto = m.esperarFase(Espejo.FIN, 5000);
        assertNotNull(finTexto);
        assertTrue(finTexto, finTexto.contains("Se dejó de compartir desde el PC"));
        JSONObject seFue = v2.esperar("movil", 5000);
        assertNotNull(seFue);
        assertFalse(seFue.getBoolean("conectado"));
    }

    @Test
    public void elPcPideYDesvincularCortaTodo() throws Exception {
        PcGuardado p = vincular("Móvil desvincular");
        // pedirle a un móvil vinculado (sin la app abierta): el PC lo intenta con un aviso
        Http.Respuesta r = comoPc("POST", "/api/espejo/pedir", new JSONObject().put("movil", p.dispositivo));
        assertTrue(r.texto(), r.ok());
        assertFalse("la app no está abierta", r.json().getBoolean("abierta"));
        // y uno que no existe
        assertEquals(404, comoPc("POST", "/api/espejo/pedir", new JSONObject().put("movil", "no-existe")).estado);

        Movil m = new Movil(p);
        assertNotNull(m.esperarFase(Espejo.ESPERANDO, 15000));
        assertTrue("ya comparte", comoPc("POST", "/api/espejo/pedir", new JSONObject().put("movil", p.dispositivo)).json().optBoolean("ya"));
        Ventana v = new Ventana(p.dispositivo, local);
        assertNotNull(v.esperar("hola", 5000));

        // un móvil no puede mirar a otro
        Ventana otro = new Ventana(p.dispositivo, p.token);
        assertEquals(4403, otro.cierre(5000));

        // desvincular el móvil desde el PC corta al móvil (fin) y a la ventana
        assertTrue(comoPc("DELETE", "/api/dispositivos/" + p.dispositivo, null).ok());
        String fin = m.esperarFase(Espejo.FIN, 5000);
        assertNotNull(fin);
        assertTrue(fin, fin.contains("ya no está vinculado"));
        assertEquals(4401, v.cierre(5000));
    }

    @Test
    public void vuelveAConectarSiSeCorta() throws Exception {
        PcGuardado p = vincular("Móvil corte");
        Movil m = new Movil(p);
        assertNotNull(m.esperarFase(Espejo.ESPERANDO, 15000));
        Ventana v = new Ventana(p.dispositivo, local);
        assertNotNull(v.esperar("hola", 5000));
        v.mandar("{\"t\":\"config\",\"codecs\":[\"jpeg\"],\"calidad\":\"auto\",\"fps\":30}");
        assertNotNull(v.imagenes.poll(5, TimeUnit.SECONDS));

        // otra conexión del mismo móvil sustituye a la anterior (4409): eso sí es definitivo
        // (aquí, en cambio, cortamos «la red»: el canal se cae sin cierre y el móvil vuelve solo)
        java.lang.reflect.Field f = Espejo.class.getDeclaredField("canal");
        f.setAccessible(true);
        ((CanalWs) f.get(m.espejo)).close();
        assertNotNull("reconectando", m.esperarFase(Espejo.RECONECTANDO, 5000));
        JSONObject fuera = v.esperar("movil", 5000);
        assertNotNull(fuera);
        assertFalse(fuera.getBoolean("conectado"));
        JSONObject dentro = v.esperar("movil", 10000);
        assertNotNull("vuelve", dentro);
        assertTrue(dentro.getBoolean("conectado"));
        assertNotNull("y la ventana sigue viendo sin hacer nada", m.esperarFase(Espejo.VIENDO, 5000));
        v.imagenes.clear();
        assertNotNull(v.imagenes.poll(5, TimeUnit.SECONDS));
    }
}
