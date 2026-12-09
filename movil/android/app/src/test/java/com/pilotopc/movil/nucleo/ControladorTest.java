package com.pilotopc.movil.nucleo;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;
import static org.junit.Assume.assumeTrue;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.After;
import org.junit.Before;
import org.junit.BeforeClass;
import org.junit.Test;

import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.BooleanSupplier;

import javax.net.ssl.SSLSocketFactory;

/**
 * El cerebro de la app contra un PilotoPC de verdad (túnel y ntfy de imitación): vincular, entrar, la huella,
 * perder la WiFi a mitad de sesión, volver a casa, el PC que desvincula el móvil… Solo con PILOTOPC_V2.
 */
public class ControladorTest {

    private static final String SECRETO = "secreto-de-prueba-0123456789";
    private static JSONObject cfg;
    private static String local;
    private static String baseLocal;
    private static String lan;
    private static SSLSocketFactory tls;
    private static PcGuardado comun;

    @BeforeClass
    public static void preparar() throws Exception {
        String ruta = System.getenv("PILOTOPC_V2");
        assumeTrue("Sin PilotoPC de prueba (PILOTOPC_V2)", ruta != null && !ruta.isEmpty() && new File(ruta).isFile());
        cfg = new JSONObject(new String(Files.readAllBytes(new File(ruta).toPath()), StandardCharsets.UTF_8));
        local = cfg.getString("local");
        baseLocal = "http://127.0.0.1:" + cfg.getInt("puerto");
        lan = Vinculo.sinBarra(cfg.getJSONArray("lan").getString(0));
        tls = IntegracionTest.confiarEnElTunel(cfg.getString("tunel"));
        comun = buscador().vincular(Vinculo.leer(qrNuevo().getString("texto")), "Pixel de prueba", "Google Pixel 8");
    }

    // ------------------------------------------------------------------- el teléfono falso ----
    static final class Plat implements Controlador.Plataforma {
        volatile String almacen;
        volatile boolean wifi = true;
        volatile boolean huella;
        volatile int version;
        final List<JSONObject> estados = new CopyOnWriteArrayList<>();
        final AtomicInteger abrirPc = new AtomicInteger();
        final AtomicInteger abrirLanzador = new AtomicInteger();
        volatile List<PcGuardado> avisos = new ArrayList<>();

        public String leer() {
            return almacen;
        }

        public void guardar(String json) {
            almacen = json;
        }

        public void estado(String json) {
            try {
                estados.add(new JSONObject(json));
            } catch (Exception e) {
                throw new AssertionError(e);
            }
        }

        public void abrirPc() {
            abrirPc.incrementAndGet();
        }

        public void abrirLanzador() {
            abrirLanzador.incrementAndGet();
        }

        public boolean hayWifi() {
            return wifi;
        }

        public String nombreMovil() {
            return "Móvil de Ana";
        }

        public String modelo() {
            return "Google Pixel 8";
        }

        public boolean huellaActiva() {
            return huella;
        }

        public int versionCode() {
            return version;
        }

        public void pcsCambiados(List<PcGuardado> pcs) {
            avisos = pcs;
        }

        public void log(String texto) {
            System.out.println("   · " + texto);
        }

        JSONObject ultimo() {
            return estados.get(estados.size() - 1);
        }

        List<String> fases() {
            List<String> l = new ArrayList<>();
            for (JSONObject o : estados) l.add(o.optString("fase"));
            return l;
        }
    }

    private Plat plat;
    private Pasarela pasarela;
    private Buscador buscador;
    private Controlador c;
    private final List<String> cortes = new CopyOnWriteArrayList<>();

    @Before
    public void montar() throws IOException {
        plat = new Plat();
        buscador = buscador();
        pasarela = new Pasarela(0, SECRETO, null, (d, motivo) -> {
            cortes.add(motivo);
            Controlador x = c;
            if (x != null) x.sinConexion();
        }, tls);
        c = new Controlador(plat, pasarela, buscador);
        c.msReintento = 1500;
        c.msMejora = 1000;
        c.msEspera = 500;
    }

    @After
    public void desmontar() {
        if (c != null) c.cerrar();
        if (pasarela != null) pasarela.close();
    }

    private static Buscador buscador() {
        Buscador b = new Buscador(t -> System.out.println("   · " + t));
        b.msWifi = 1500;
        b.msInternet = 8000;
        return b;
    }

    private static Http.Respuesta comoPc(String metodo, String ruta, JSONObject cuerpo) throws IOException {
        return Http.pedir(metodo, baseLocal + ruta, local, cuerpo, 5000, 15000);
    }

    private static JSONObject qrNuevo() throws Exception {
        Http.Respuesta r = comoPc("POST", "/api/dispositivos/codigo", new JSONObject().put("tipo", "movil"));
        assertTrue(r.texto(), r.ok());
        return r.json();
    }

    private static PcGuardado copia(PcGuardado p) {
        return PcGuardado.de(p.json());
    }

    private void guardados(PcGuardado... pcs) {
        List<PcGuardado> l = new ArrayList<>();
        Collections.addAll(l, pcs);
        plat.almacen = PcGuardado.json(l);
    }

    private static void esperar(String que, long ms, BooleanSupplier cond) {
        long fin = System.currentTimeMillis() + ms;
        while (!cond.getAsBoolean()) {
            if (System.currentTimeMillis() > fin) fail("Esperando: " + que);
            try {
                Thread.sleep(40);
            } catch (InterruptedException e) {
                throw new AssertionError(e);
            }
        }
    }

    private void esperarFase(String fase, long ms) {
        esperar("fase " + fase + " (va por " + c.fase() + ": " + c.estado() + ")", ms, () -> c.fase().equals(fase));
    }

    /** Una petición por la pasarela, como la haría la WebView (con la galleta secreta). */
    private Http.Respuesta porLaPasarela(String ruta, String token) throws IOException {
        HttpURLConnection h = (HttpURLConnection) new URL(pasarela.base() + ruta).openConnection(java.net.Proxy.NO_PROXY);
        h.setConnectTimeout(3000);
        h.setReadTimeout(15000);
        h.setRequestProperty("Cookie", Pasarela.GALLETA + "=" + SECRETO);
        if (token != null) h.setRequestProperty("Authorization", "Bearer " + token);
        int estado = h.getResponseCode();
        InputStream in = estado >= 400 ? h.getErrorStream() : h.getInputStream();
        byte[] cuerpo = in == null ? new byte[0] : Http.leer(in);
        h.disconnect();
        return new Http.Respuesta(estado, cuerpo);
    }

    // ----------------------------------------------------------------------------- vincular ----
    @Test
    public void sinNadaPideVincular() {
        c.arrancar();
        assertEquals(Controlador.VINCULAR, c.fase());
        assertEquals(0, plat.abrirPc.get());
        assertNull(c.config());
    }

    @Test
    public void vincularConElQrYEntrar() throws Exception {
        c.arrancar();
        c.vincular(qrNuevo().getString("texto"));
        esperarFase(Controlador.CONECTADO, 15000);
        assertTrue("enseña «vinculando» con el nombre del PC", plat.fases().contains(Controlador.VINCULANDO));
        for (JSONObject o : plat.estados) {
            if (o.optString("fase").equals(Controlador.VINCULANDO)) assertFalse(o.optString("vinculando").isEmpty());
        }
        assertEquals("pasa a la interfaz del PC una vez", 1, plat.abrirPc.get());
        assertEquals("por la WiFi", Pasarela.Destino.de(lan), pasarela.destino());

        JSONObject cf = new JSONObject(c.config());
        assertEquals("", cf.getString("base"));
        assertEquals(cfg.getString("pc"), cf.getString("pc"));
        assertEquals("wifi", cf.getString("ruta"));
        Http.Respuesta s = porLaPasarela("/api/sesion", cf.getString("token"));
        assertTrue("la llave vale por la pasarela: " + s.texto(), s.ok());

        List<PcGuardado> guardados = PcGuardado.lista(plat.almacen);
        assertEquals(1, guardados.size());
        assertEquals(cfg.getString("pc"), guardados.get(0).pc);
        assertEquals("el servicio de avisos se entera", 1, plat.avisos.size());

        esperar("aviso de app nueva", 8000, () -> c.actualizacion() != null);
        JSONObject e = new JSONObject(c.estado());
        assertEquals("/app.apk", e.getJSONObject("actualizacion").getString("url"));
        assertFalse("el estado no lleva la llave", e.toString().contains(cf.getString("token")));
    }

    @Test
    public void unQrQueNoEsDePilotoPc() throws Exception {
        c.arrancar();
        c.vincular("https://example.com/hola");
        assertEquals(Controlador.VINCULAR, c.fase());
        JSONObject e = plat.ultimo().optJSONObject("error");
        assertNotNull(e);
        assertEquals("qr", e.getString("codigo"));
    }

    @Test
    public void unQrYaUsado() throws Exception {
        String texto = qrNuevo().getString("texto");
        c.arrancar();
        c.vincular(texto);
        esperarFase(Controlador.CONECTADO, 15000);
        c.anadir();
        assertEquals(Controlador.VINCULAR, c.fase());
        c.vincular(texto);
        esperar("error", 15000, () -> c.fase().equals(Controlador.VINCULAR) && plat.ultimo().has("error"));
        assertEquals("codigo", plat.ultimo().getJSONObject("error").getString("codigo"));
        assertEquals("sigue habiendo un solo PC", 1, c.pcs().size());
    }

    @Test
    public void vincularConElCodigoCorto() throws Exception {
        c.arrancar();
        c.buscarEnWifi();
        assertTrue(plat.ultimo().getBoolean("buscandoWifi"));
        esperar("encontrar el PC en la WiFi", 6000, () -> !c.estado().contains("\"buscandoWifi\":true"));
        JSONArray e = new JSONObject(c.estado()).getJSONArray("encontrados");
        String base = null;
        for (int i = 0; i < e.length(); i++) if (e.getJSONObject(i).getString("pc").equals(cfg.getString("pc"))) base = e.getJSONObject(i).getString("base");
        assertNotNull("lo encuentra: " + e, base);

        c.vincularCodigo(base, "ZZZZ-ZZZZ");
        esperar("código malo", 10000, () -> c.fase().equals(Controlador.MANUAL) && plat.ultimo().has("error"));
        assertEquals("codigo", plat.ultimo().getJSONObject("error").getString("codigo"));

        String corto = qrNuevo().getString("corto");
        c.vincularCodigo(base, corto.toLowerCase().replace("-", " "));
        esperarFase(Controlador.CONECTADO, 15000);
        assertEquals(1, plat.abrirPc.get());
        PcGuardado p = c.actual();
        assertNotNull("con el código también se guarda la cita (para salir de casa)", p.cita);
        esperar("aprender el túnel", 8000, () -> c.actual().tun != null);
    }

    // ---------------------------------------------------------------------- entrar y huella ----
    @Test
    public void conHuella() throws Exception {
        guardados(copia(comun));
        plat.huella = true;
        c.arrancar();
        assertEquals(Controlador.BLOQUEADO, c.fase());
        assertNull("sin huella no hay llave", c.config());
        assertEquals(0, plat.abrirPc.get());

        c.desbloqueado();
        esperarFase(Controlador.CONECTADO, 15000);
        assertEquals(1, plat.abrirPc.get());
        assertNotNull(c.config());

        int lanzador = plat.abrirLanzador.get();
        c.bloquear();
        assertEquals(Controlador.BLOQUEADO, c.fase());
        assertNull(c.config());
        assertEquals("tapa la interfaz del PC", lanzador + 1, plat.abrirLanzador.get());

        c.desbloqueado();
        assertEquals("vuelve directo, sin buscar otra vez", Controlador.CONECTADO, c.fase());
        assertEquals(2, plat.abrirPc.get());
        assertNotNull(c.config());
    }

    @Test
    public void bloqueadoNoDejaHacerNadaMasQueDesbloquear() throws Exception {
        guardados(copia(comun));
        plat.huella = true;
        c.arrancar();
        assertEquals(Controlador.BLOQUEADO, c.fase());
        c.verLista();
        c.anadir();
        c.buscarEnWifi();
        c.conectar(comun.pc);
        c.reintentar();
        c.cambiarPc();
        c.vincular(qrNuevo().getString("texto"));
        c.olvidar(comun.pc);
        timeout(1500);
        assertEquals(Controlador.BLOQUEADO, c.fase());
        assertEquals("no olvida nada", 1, PcGuardado.lista(plat.almacen).size());
        assertEquals(0, plat.abrirPc.get());
        assertNull(c.config());
        c.desbloqueado();
        esperarFase(Controlador.CONECTADO, 15000);
    }

    @Test
    public void sinHuellaEntraDirecto() {
        guardados(copia(comun));
        c.arrancar();
        assertEquals(Controlador.BUSCANDO, c.fase());
        esperarFase(Controlador.CONECTADO, 15000);
        c.bloquear();
        assertEquals("sin huella activada no se bloquea", Controlador.CONECTADO, c.fase());
    }

    // ------------------------------------------------------------------ cambios de red ----
    @Test
    public void fueraDeCasaYVueltaACasa() throws Exception {
        guardados(copia(comun));
        plat.wifi = false;
        c.arrancar();
        assertEquals("internet", plat.ultimo().getString("paso"));
        esperarFase(Controlador.CONECTADO, 20000);
        assertTrue(c.ruta().internet);
        assertEquals(Pasarela.Destino.de(cfg.getString("tunel")), pasarela.destino());
        String token = new JSONObject(c.config()).getString("token");
        assertEquals("internet", new JSONObject(c.config()).getString("ruta"));
        assertTrue("por el túnel", porLaPasarela("/api/sesion", token).ok());

        plat.wifi = true;
        c.msMejora = 600000;                                    // que lo haga el aviso de red, no la mejora
        c.redCambiada();
        esperar("pasar a la WiFi", 8000, () -> c.ruta() != null && !c.ruta().internet);
        assertEquals(Pasarela.Destino.de(lan), pasarela.destino());
        assertEquals("sin salir de la interfaz", 1, plat.abrirPc.get());
        assertEquals(Controlador.CONECTADO, c.fase());
        assertTrue(porLaPasarela("/api/sesion", token).ok());
    }

    @Test
    public void vuelveSolaALaWifi() throws Exception {
        guardados(copia(comun));
        plat.wifi = false;
        c.arrancar();
        esperarFase(Controlador.CONECTADO, 20000);
        assertTrue(c.ruta().internet);
        plat.wifi = true;                                      // sin aviso de red: lo ve la mejora periódica
        esperar("mejorar a la WiFi", 10000, () -> !c.ruta().internet);
        assertEquals(1, plat.abrirPc.get());
    }

    @Test
    public void seCortaLaWifiAMitadDeSesion() throws Exception {
        try (Puente router = new Puente(lan)) {
            PcGuardado p = copia(comun);
            p.lan = new ArrayList<>(Collections.singletonList(router.base()));
            p.ultimaRuta = router.base();
            guardados(p);
            buscador.difusion = false;
            c.arrancar();
            esperarFase(Controlador.CONECTADO, 15000);
            assertEquals(router.base(), c.ruta().base);
            String token = new JSONObject(c.config()).getString("token");
            assertTrue(porLaPasarela("/api/sesion", token).ok());
            int estados = plat.estados.size();

            plat.wifi = false;                                 // se sale de casa: la WiFi deja de llegar
            router.close();
            Http.Respuesta r = porLaPasarela("/api/sesion", token);
            assertEquals("la interfaz ve el corte", 502, r.estado);
            esperar("otro camino", 20000, () -> c.ruta() != null && c.ruta().internet);
            assertTrue("la pasarela avisó", !cortes.isEmpty());
            assertTrue("y ya va por el túnel", porLaPasarela("/api/sesion", token).ok());
            assertEquals("sin sacar a la persona de la interfaz", 1, plat.abrirPc.get());
            for (int i = estados; i < plat.estados.size(); i++) {
                assertEquals(Controlador.CONECTADO, plat.estados.get(i).getString("fase"));
            }
        }
    }

    @Test
    public void sinNingunCaminoExplicaYReintenta() throws Exception {
        PcGuardado v = copia(comun);
        Cita rota = new Cita(v.cita.tema, v.cita.clave, "http://127.0.0.1:9");
        PcGuardado p = new PcGuardado(v.pc, v.nombre, v.token, v.dispositivo, rota,
                Collections.singletonList("http://192.0.2.77:18840"), null);
        guardados(p);
        buscador.difusion = false;
        c.arrancar();
        esperarFase(Controlador.ERROR, 15000);
        assertEquals("sin_internet", plat.ultimo().getJSONObject("error").getString("codigo"));
        int buscandos = Collections.frequency(plat.fases(), Controlador.BUSCANDO);
        esperar("reintenta solo", 12000, () -> Collections.frequency(plat.fases(), Controlador.BUSCANDO) > buscandos);
        assertEquals(0, plat.abrirPc.get());
    }

    @Test
    public void seCaeElCaminoYNoHayOtro() throws Exception {
        Puente router = new Puente(lan);
        PcGuardado v = copia(comun);
        Cita rota = new Cita(v.cita.tema, v.cita.clave, "http://127.0.0.1:9");
        PcGuardado p = new PcGuardado(v.pc, v.nombre, v.token, v.dispositivo, rota,
                Collections.singletonList(router.base()), null);
        p.ultimaRuta = router.base();
        guardados(p);
        buscador.difusion = false;
        c.arrancar();
        esperarFase(Controlador.CONECTADO, 15000);
        esperar("ponerse al día", 8000, () -> c.actualizacion() != null);
        PcGuardado dentro = c.actual();                        // lo aprendido del PC, otra vez sin salida
        dentro.lan = new ArrayList<>(Collections.singletonList(router.base()));
        dentro.cita = rota;
        dentro.tun = null;
        int lanzador = plat.abrirLanzador.get();
        router.close();
        c.sinConexion();
        esperarFase(Controlador.ERROR, 30000);
        assertEquals("tras unos intentos lo explica en el lanzador", lanzador + 1, plat.abrirLanzador.get());
        assertNull(c.config());
    }

    @Test
    public void elPcDesvinculaEsteMovil() throws Exception {
        PcGuardado p = buscador().vincular(Vinculo.leer(qrNuevo().getString("texto")), "Para borrar", "x");
        guardados(p);
        c.arrancar();
        esperarFase(Controlador.CONECTADO, 15000);
        int lanzador = plat.abrirLanzador.get();
        assertTrue(comoPc("DELETE", "/api/dispositivos/" + p.dispositivo, null).ok());
        assertEquals(401, porLaPasarela("/api/sesion", p.token).estado);
        c.llaveRechazada();                                    // lo dice la interfaz del PC al ver «auth»
        esperarFase(Controlador.ERROR, 15000);
        assertEquals("desvinculado", plat.ultimo().getJSONObject("error").getString("codigo"));
        assertEquals(lanzador + 1, plat.abrirLanzador.get());
        timeout(2500);
        assertEquals("no reintenta con una llave que ya no vale", Controlador.ERROR, c.fase());
    }

    // ----------------------------------------------------------------- varios PC y olvidar ----
    @Test
    public void elegirEntreVariosPc() throws Exception {
        PcGuardado bueno = copia(comun);
        bueno.ultimoUso = 1000;
        PcGuardado otro = new PcGuardado("pc-de-la-oficina", "Oficina", "llave", "d1", null,
                Collections.singletonList("http://192.0.2.77:18840"), null);
        otro.ultimoUso = 2000;
        guardados(bueno, otro);
        buscador.difusion = false;
        c.arrancar();
        assertEquals("entra en el último usado", "pc-de-la-oficina", c.actual().pc);
        esperarFase(Controlador.ERROR, 15000);

        c.cambiarPc();
        assertEquals(Controlador.LISTA, c.fase());
        JSONArray l = new JSONObject(c.estado()).getJSONArray("pcs");
        assertEquals(2, l.length());
        assertEquals("pc-de-la-oficina", l.getJSONObject(0).getString("pc"));
        assertFalse("la lista no lleva llaves", l.toString().contains("llave"));
        timeout(2000);
        assertEquals("sin reintentos mientras se elige", Controlador.LISTA, c.fase());

        c.conectar(bueno.pc);
        esperarFase(Controlador.CONECTADO, 15000);
        assertEquals(comun.pc, c.actual().pc);
        assertEquals(comun.pc, new JSONObject(c.estado()).getJSONArray("pcs").getJSONObject(0).getString("pc"));
    }

    @Test
    public void olvidarElPcActual() throws Exception {
        guardados(copia(comun));
        c.arrancar();
        esperarFase(Controlador.CONECTADO, 15000);
        c.olvidar(comun.pc);
        assertEquals(Controlador.VINCULAR, c.fase());
        assertNull(pasarela.destino());
        assertNull(c.config());
        assertTrue(PcGuardado.lista(plat.almacen).isEmpty());
        assertTrue(plat.avisos.isEmpty());
        assertEquals(503, porLaPasarela("/api/sesion", null).estado);
    }

    private static void timeout(long ms) throws InterruptedException {
        Thread.sleep(ms);
    }

    // ------------------------------------------------------- un «router» que se puede apagar ----
    /** Reenvía TCP a un destino; al cerrarlo corta todo, como al salir del alcance de la WiFi. */
    static final class Puente implements AutoCloseable {
        private final ServerSocket ss;
        private final List<Socket> abiertos = new CopyOnWriteArrayList<>();

        Puente(String destino) throws IOException {
            URL u = new URL(destino);
            ss = new ServerSocket(0, 50, InetAddress.getByName("127.0.0.1"));
            Thread t = new Thread(() -> {
                while (!ss.isClosed()) {
                    try {
                        Socket a = ss.accept();
                        Socket b = new Socket(u.getHost(), u.getPort());
                        abiertos.add(a);
                        abiertos.add(b);
                        copiar(a, b);
                        copiar(b, a);
                    } catch (IOException e) {
                        return;
                    }
                }
            });
            t.setDaemon(true);
            t.start();
        }

        String base() {
            return "http://127.0.0.1:" + ss.getLocalPort();
        }

        private void copiar(Socket de, Socket a) {
            Thread t = new Thread(() -> {
                byte[] b = new byte[16384];
                try (InputStream in = de.getInputStream(); OutputStream out = a.getOutputStream()) {
                    int n;
                    while ((n = in.read(b)) > 0) {
                        out.write(b, 0, n);
                        out.flush();
                    }
                } catch (IOException ignorada) {
                    // cortado
                } finally {
                    try {
                        a.close();
                    } catch (IOException ignorada) {
                        // nada
                    }
                }
            });
            t.setDaemon(true);
            t.start();
        }

        @Override
        public void close() throws IOException {
            ss.close();
            for (Socket s : abiertos) s.close();
        }
    }
}
