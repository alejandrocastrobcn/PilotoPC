package com.pilotopc.movil.nucleo;

import static org.junit.Assert.assertArrayEquals;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;
import static org.junit.Assume.assumeTrue;

import org.json.JSONObject;
import org.junit.BeforeClass;
import org.junit.Test;

import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.KeyStore;
import java.security.cert.Certificate;
import java.security.cert.X509Certificate;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Random;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.TrustManager;
import javax.net.ssl.TrustManagerFactory;
import javax.net.ssl.X509TrustManager;

/**
 * El núcleo de la app contra un PilotoPC de verdad (con túnel y ntfy de imitación). Solo si existe la variable
 * PILOTOPC_V2 con la ruta del v2.json que escribe el servidor de prueba; si no, se salta.
 */
public class IntegracionTest {

    private static JSONObject cfg;
    private static String local;
    private static String baseLocal;
    private static File casa;
    /** Vinculado una vez para casi todas las pruebas (el PC deja 10 vinculaciones por minuto). */
    private static PcGuardado comun;

    @BeforeClass
    public static void preparar() throws Exception {
        String ruta = System.getenv("PILOTOPC_V2");
        assumeTrue("Sin PilotoPC de prueba (PILOTOPC_V2)", ruta != null && !ruta.isEmpty() && new File(ruta).isFile());
        cfg = new JSONObject(new String(Files.readAllBytes(new File(ruta).toPath()), StandardCharsets.UTF_8));
        local = cfg.getString("local");
        baseLocal = "http://127.0.0.1:" + cfg.getInt("puerto");
        casa = new File(cfg.getString("casa"));
        confiarEnElTunel(cfg.getString("tunel"));
        comun = vinculado(buscador());
    }

    /** El túnel de imitación tiene un certificado propio: confiar en ese (y solo en ese). */
    static javax.net.ssl.SSLSocketFactory confiarEnElTunel(String tunel) throws Exception {
        URL u = new URL(tunel);
        SSLContext todo = SSLContext.getInstance("TLS");
        todo.init(null, new TrustManager[]{new X509TrustManager() {
            public void checkClientTrusted(X509Certificate[] c, String a) { }

            public void checkServerTrusted(X509Certificate[] c, String a) { }

            public X509Certificate[] getAcceptedIssuers() {
                return new X509Certificate[0];
            }
        }}, null);
        Certificate[] cadena;
        try (SSLSocket s = (SSLSocket) todo.getSocketFactory().createSocket(u.getHost(), u.getPort())) {
            s.startHandshake();
            cadena = s.getSession().getPeerCertificates();
        }
        KeyStore ks = KeyStore.getInstance(KeyStore.getDefaultType());
        ks.load(null, null);
        ks.setCertificateEntry("tunel", cadena[0]);
        TrustManagerFactory tmf = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());
        tmf.init(ks);
        SSLContext ctx = SSLContext.getInstance("TLS");
        ctx.init(null, tmf.getTrustManagers(), null);
        HttpsURLConnection.setDefaultSSLSocketFactory(ctx.getSocketFactory());
        return ctx.getSocketFactory();
    }

    private static Http.Respuesta comoPc(String metodo, String ruta, JSONObject cuerpo) throws IOException {
        return Http.pedir(metodo, baseLocal + ruta, local, cuerpo, 5000, 15000);
    }

    /** Un QR nuevo de «Vincular un móvil», como el que enseña el PC. */
    private static String qrNuevo() throws Exception {
        Http.Respuesta r = comoPc("POST", "/api/dispositivos/codigo", new JSONObject().put("tipo", "movil"));
        assertTrue(r.texto(), r.ok());
        return r.json().getString("texto");
    }

    private static Buscador buscador() {
        Buscador b = new Buscador(t -> System.out.println("   · " + t));
        b.msWifi = 1500;
        b.msInternet = 8000;
        return b;
    }

    private static PcGuardado vinculado(Buscador b) throws Exception {
        return b.vincular(Vinculo.leer(qrNuevo()), "Pixel de prueba", "Google Pixel 8");
    }

    private static PcGuardado copia(PcGuardado p) {
        return PcGuardado.de(p.json());
    }

    private static PcGuardado comun() {
        return copia(comun);
    }

    // ------------------------------------------------------------------------- vincular ----
    @Test
    public void vincularConElQr() throws Exception {
        Buscador b = buscador();
        Vinculo v = Vinculo.leer(qrNuevo());
        assertEquals(cfg.getString("pc"), v.pc);
        assertEquals("el QR trae la WiFi", 1, v.lan.size());
        assertNotNull("y el túnel", v.tun);
        assertNotNull("y la cita", v.cita);
        PcGuardado p = b.vincular(v, "Pixel de prueba", "Google Pixel 8");
        assertFalse(p.token.isEmpty());
        assertFalse(p.dispositivo.isEmpty());
        assertEquals("por la WiFi", v.lan.get(0), p.ultimaRuta);
        Http.Respuesta d = comoPc("GET", "/api/dispositivos", null);
        assertTrue("el PC lo apunta con su nombre", d.texto().contains("Pixel de prueba"));
        try {
            b.vincular(v, "Otro", "x");
            fail("el código es de un solo uso");
        } catch (Buscador.Fallo e) {
            assertEquals("codigo", e.codigo);
        }
    }

    @Test
    public void vincularDesdeDatosMoviles() throws Exception {
        Buscador b = buscador();
        b.hayWifi = false;
        PcGuardado p = vinculado(b);
        assertTrue("por el túnel: " + p.ultimaRuta, p.ultimaRuta.startsWith("https://"));
    }

    // --------------------------------------------------------------------------- buscar ----
    @Test
    public void buscarEnCasa() throws Exception {
        Buscador b = buscador();
        PcGuardado p = comun();
        Buscador.Ruta r = b.buscar(p);
        assertFalse(r.internet);
        assertEquals(p.lan.get(0).replaceAll("/$", ""), r.base);
    }

    @Test
    public void elPcCambioDeIp() throws Exception {
        Buscador b = buscador();
        b.difusion = false;
        PcGuardado p = comun();
        String buena = p.lan.get(0);
        p.lan = new ArrayList<>(Collections.singletonList("http://192.0.2.77:18840"));   // la IP vieja ya no es
        p.ultimaRuta = null;
        Buscador.Ruta r = b.buscar(p);
        assertFalse("sigue por la WiFi", r.internet);
        assertEquals(buena, r.base);
        assertEquals("aprende la IP nueva por la cita", buena, p.lan.get(0));
    }

    @Test
    public void elPcCambioDeIpYNoHayCita() throws Exception {
        Buscador b = buscador();
        PcGuardado v = comun();
        PcGuardado p = new PcGuardado(v.pc, v.nombre, v.token, v.dispositivo, null,
                Collections.singletonList("http://192.0.2.77:18840"), null);
        Buscador.Ruta r = b.buscar(p);                       // preguntando a la red (UDP)
        assertFalse(r.internet);
        assertEquals(v.ultimaRuta, r.base);
    }

    @Test
    public void fueraDeCasa() throws Exception {
        Buscador b = buscador();
        PcGuardado p = comun();
        b.hayWifi = false;
        Buscador.Ruta r = b.buscar(p);
        assertTrue("por el túnel, que dice la cita", r.internet);
        assertEquals(cfg.getString("tunel"), r.base);
        assertEquals(r.base, p.tun);
        assertEquals(r.base, p.ultimaRuta);
        b.hayWifi = true;
        Buscador.Ruta casaOtraVez = b.wifi(p);
        assertNotNull("al volver a casa se ve que hay WiFi", casaOtraVez);
        assertFalse(casaOtraVez.internet);
    }

    @Test
    public void sinInternetNiWifi() throws Exception {
        Buscador b = buscador();
        b.difusion = false;
        PcGuardado v = comun();
        Cita rota = new Cita(v.cita.tema, v.cita.clave, "http://127.0.0.1:9");
        PcGuardado p = new PcGuardado(v.pc, v.nombre, v.token, v.dispositivo, rota,
                Collections.singletonList("http://192.0.2.77:18840"), null);
        try {
            b.buscar(p);
            fail();
        } catch (Buscador.Fallo e) {
            assertEquals("sin_internet", e.codigo);
            assertTrue(e.getMessage(), e.getMessage().contains("no hay Internet"));
        }
    }

    @Test
    public void otroPcEnLaMismaDireccionNoVale() throws Exception {
        Buscador b = buscador();
        PcGuardado v = comun();
        PcGuardado p = new PcGuardado("otro-pc-distinto", v.nombre, v.token, v.dispositivo, null, v.lan, null);
        b.difusion = false;
        try {
            b.buscar(p);
            fail("no se fía de un PilotoPC que no es el suyo");
        } catch (Buscador.Fallo e) {
            assertEquals("no_encontrado", e.codigo);
        }
    }

    @Test
    public void desvinculadoDesdeElPc() throws Exception {
        Buscador b = buscador();
        PcGuardado p = vinculado(b);
        assertTrue(comoPc("DELETE", "/api/dispositivos/" + p.dispositivo, null).ok());
        try {
            b.buscar(p);
            fail();
        } catch (Buscador.Fallo e) {
            assertEquals("desvinculado", e.codigo);
            assertTrue(e.getMessage().contains("Vuelve a escanear"));
        }
    }

    // ---------------------------------------------------------------------------- subir ----
    private static Subidor.Conexion conexion(String base, String token, AtomicInteger reconexiones) {
        return new Subidor.Conexion() {
            public String base() {
                return base;
            }

            public String token() {
                return token;
            }

            public void reconectar() {
                reconexiones.incrementAndGet();
            }
        };
    }

    private static byte[] datos(int n, long semilla) {
        byte[] b = new byte[n];
        new Random(semilla).nextBytes(b);
        return b;
    }

    @Test
    public void subirUnArchivoGrande() throws Exception {
        Buscador b = buscador();
        PcGuardado p = comun();
        byte[] d = datos(9 * 1024 * 1024 + 123, 1);
        List<Long> avances = new CopyOnWriteArrayList<>();
        JSONObject r = new Subidor().subir(conexion(p.ultimaRuta, p.token, new AtomicInteger()), "vídeo de prueba.mp4", d.length,
                desde -> new ByteArrayInputStream(d, (int) desde, d.length - (int) desde),
                new Subidor.Progreso() {
                    public void avance(long enviado, long total) {
                        avances.add(enviado);
                    }

                    public boolean cancelado() {
                        return false;
                    }
                });
        assertTrue(r.toString(), r.optBoolean("completo"));
        File f = new File(casa, "Downloads/PilotoPC/vídeo de prueba.mp4");
        assertTrue("llega a Descargas › PilotoPC", f.isFile());
        assertArrayEquals("entero y sin cambios", d, Files.readAllBytes(f.toPath()));
        assertEquals((long) d.length, (long) avances.get(avances.size() - 1));
    }

    @Test
    public void subirAunqueSeCorte() throws Exception {
        Buscador b = buscador();
        PcGuardado p = comun();
        byte[] d = datos(10 * 1024 * 1024, 2);
        AtomicBoolean cortado = new AtomicBoolean();
        AtomicInteger aperturas = new AtomicInteger();
        Subidor s = new Subidor();
        s.esperaBase = 50;
        JSONObject r = s.subir(conexion(p.ultimaRuta, p.token, new AtomicInteger()), "corte.bin", d.length, desde -> {
            aperturas.incrementAndGet();
            InputStream in = new ByteArrayInputStream(d, (int) desde, d.length - (int) desde);
            if (desde > 0 && cortado.compareAndSet(false, true)) {
                return new InputStream() {                       // se corta a mitad del segundo trozo
                    int n;

                    public int read() throws IOException {
                        if (++n > 1_000_000) throw new IOException("se cayó la WiFi");
                        return in.read();
                    }

                    public int read(byte[] x, int o, int l) throws IOException {
                        if (n > 1_000_000) throw new IOException("se cayó la WiFi");
                        int k = in.read(x, o, Math.min(l, 1_000_001 - n));
                        n += Math.max(k, 0);
                        return k;
                    }
                };
            }
            return in;
        }, null);
        assertTrue(r.optBoolean("completo"));
        assertTrue("se cortó de verdad", cortado.get());
        assertTrue(aperturas.get() >= 4);
        assertArrayEquals(d, Files.readAllBytes(new File(casa, "Downloads/PilotoPC/corte.bin").toPath()));
    }

    @Test
    public void subirPorElTunel() throws Exception {
        Buscador b = buscador();
        b.hayWifi = false;
        PcGuardado p = vinculado(b);
        byte[] d = datos(5 * 1024 * 1024 + 7, 3);
        JSONObject r = new Subidor().subir(conexion(p.ultimaRuta, p.token, new AtomicInteger()), "desde el 4G.bin", d.length,
                desde -> new ByteArrayInputStream(d, (int) desde, d.length - (int) desde), null);
        assertTrue(r.optBoolean("completo"));
        assertArrayEquals(d, Files.readAllBytes(new File(casa, "Downloads/PilotoPC/desde el 4G.bin").toPath()));
    }

    @Test
    public void subirSinLlaveNoSeReintentaParaSiempre() throws Exception {
        Subidor s = new Subidor();
        s.esperaBase = 10;
        try {
            s.subir(conexion(cfg.getJSONArray("lan").getString(0).replaceAll("/$", ""), "llave-falsa", new AtomicInteger()), "x.bin", 10,
                    desde -> new ByteArrayInputStream(new byte[10]), null);
            fail();
        } catch (Subidor.Error e) {
            assertTrue(e.getMessage(), e.getMessage().contains("vincular"));
        }
    }

    @Test
    public void compartirTexto() throws Exception {
        Buscador b = buscador();
        PcGuardado p = comun();
        String texto = "Compartido desde el móvil ✓ " + System.nanoTime();
        Subidor.texto(conexion(p.ultimaRuta, p.token, new AtomicInteger()), texto);
        Http.Respuesta r = comoPc("GET", "/api/portapapeles", null);
        assertTrue(r.texto(), r.texto().contains(texto.substring(0, 20)));
    }

    // ---------------------------------------------------------------------------- avisos ----
    @Test
    public void avisosAunqueLaAppEsteCerrada() throws Exception {
        Buscador b = buscador();
        PcGuardado p = comun();
        List<JSONObject> llegados = new CopyOnWriteArrayList<>();
        List<String> ids = new CopyOnWriteArrayList<>();
        AtomicBoolean conectado = new AtomicBoolean();
        OyenteAvisos.Receptor rec = new OyenteAvisos.Receptor() {
            public void aviso(JSONObject a) {
                llegados.add(a);
            }

            public void visto(String id) {
                ids.add(id);
            }

            public void conectado(boolean si) {
                conectado.set(si);
            }
        };
        OyenteAvisos o = new OyenteAvisos(p.cita, p.pc, null, rec);
        o.empezar();
        esperar(conectado::get, 8000);
        assertTrue("conecta con ntfy", conectado.get());
        JSONObject probar = comoPc("POST", "/api/avisos/probar", null).json();
        assertTrue(probar.toString(), probar.optBoolean("enviado"));
        esperar(() -> !llegados.isEmpty(), 10000);
        assertEquals(1, llegados.size());
        assertEquals("Aviso de prueba", llegados.get(0).optString("titulo"));
        assertEquals(p.pc, llegados.get(0).optString("pc"));
        String desde = o.desde();
        o.close();

        // con la app parada llegan dos avisos más; al volver a escuchar desde donde se quedó, llegan los dos
        assertTrue(comoPc("POST", "/api/avisos/probar", null).json().optBoolean("enviado"));
        Thread.sleep(4500);                                  // el PC deja ~4 s entre envíos
        assertTrue(comoPc("POST", "/api/avisos/probar", null).json().optBoolean("enviado"));
        List<JSONObject> despues = new CopyOnWriteArrayList<>();
        OyenteAvisos o2 = new OyenteAvisos(p.cita, p.pc, desde, new OyenteAvisos.Receptor() {
            public void aviso(JSONObject a) {
                despues.add(a);
            }

            public void visto(String id) { }

            public void conectado(boolean si) { }
        });
        o2.empezar();
        esperar(() -> despues.size() >= 2, 10000);
        o2.close();
        assertEquals("ni se pierden ni se repiten", 2, despues.size());
        assertFalse(despues.get(0).optString("id").equals(despues.get(1).optString("id")));
    }

    @Test
    public void avisosDeOtraClaveNoSeEnsenan() throws Exception {
        Buscador b = buscador();
        PcGuardado p = comun();
        byte[] otra = p.cita.clave.clone();
        otra[3] ^= 0x55;
        Cita falsa = new Cita(p.cita.tema, otra, p.cita.servidor);
        List<JSONObject> llegados = new CopyOnWriteArrayList<>();
        AtomicBoolean conectado = new AtomicBoolean();
        OyenteAvisos o = new OyenteAvisos(falsa, p.pc, null, new OyenteAvisos.Receptor() {
            public void aviso(JSONObject a) {
                llegados.add(a);
            }

            public void visto(String id) { }

            public void conectado(boolean si) {
                conectado.set(si);
            }
        });
        o.empezar();
        esperar(conectado::get, 8000);
        Thread.sleep(4500);
        assertTrue(comoPc("POST", "/api/avisos/probar", null).json().optBoolean("enviado"));
        Thread.sleep(2500);
        o.close();
        assertTrue("con otra clave no se descifra nada", llegados.isEmpty());
    }

    private static void esperar(java.util.function.BooleanSupplier c, long ms) throws InterruptedException {
        long fin = System.currentTimeMillis() + ms;
        while (!c.getAsBoolean() && System.currentTimeMillis() < fin) Thread.sleep(50);
    }
}
