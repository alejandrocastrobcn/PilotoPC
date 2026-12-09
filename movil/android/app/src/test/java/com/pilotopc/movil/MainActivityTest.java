package com.pilotopc.movil;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;
import static org.junit.Assume.assumeTrue;
import static org.robolectric.Shadows.shadowOf;

import android.app.AlertDialog;
import android.app.Application;
import android.app.KeyguardManager;
import android.app.Notification;
import android.app.NotificationManager;
import android.content.Context;
import android.content.DialogInterface;
import android.content.Intent;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;
import android.net.Uri;
import android.os.Looper;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import com.pilotopc.movil.nucleo.Cita;
import com.pilotopc.movil.nucleo.Controlador;
import com.pilotopc.movil.nucleo.Http;
import com.pilotopc.movil.nucleo.PcGuardado;

import org.json.JSONObject;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowDialog;
import org.robolectric.shadows.ShadowNetworkCapabilities;
import org.robolectric.shadows.ShadowSystemClock;
import org.robolectric.shadows.ShadowToast;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.time.Duration;
import java.util.Arrays;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.function.BooleanSupplier;

import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;

/**
 * La actividad de verdad (en la JVM con Robolectric): puente con permisos por página, nada fuera de la pasarela,
 * almacén cifrado, compartir, lector QR… y, con un PilotoPC 2.0 de prueba (PILOTOPC_V2), vincular con el enlace
 * del QR, entrar en su interfaz por la pasarela y la huella al volver.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 35)
public class MainActivityTest {

    private static final SecretKey CLAVE;

    static {
        try {
            KeyGenerator g = KeyGenerator.getInstance("AES");
            g.init(256);
            CLAVE = g.generateKey();
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }

    private Application app;
    private ActivityController<MainActivity> ctl;

    @Before
    public void preparar() {
        Almacen.llavero = () -> CLAVE;           // Robolectric no tiene Android Keystore
        app = RuntimeEnvironment.getApplication();
        Almacen.guardar(app, null);
        Almacen.ajustes(app).edit().clear().commit();
        wifi();
    }

    @After
    public void cerrar() {
        if (ctl != null) {
            try {
                ctl.pause().stop().destroy();
            } catch (RuntimeException e) {
                // ya cerrada
            }
        }
    }

    /** El móvil de mentira está en una WiFi (para buscar el PC en la red de casa). */
    private void wifi() {
        ConnectivityManager cm = (ConnectivityManager) app.getSystemService(Context.CONNECTIVITY_SERVICE);
        NetworkCapabilities nc = ShadowNetworkCapabilities.newInstance();
        shadowOf(nc).addTransportType(NetworkCapabilities.TRANSPORT_WIFI);
        shadowOf(cm).setNetworkCapabilities(cm.getActiveNetwork(), nc);
    }

    private MainActivity abrir() {
        return abrir(null);
    }

    private MainActivity abrir(Intent i) {
        ctl = i == null ? Robolectric.buildActivity(MainActivity.class) : Robolectric.buildActivity(MainActivity.class, i);
        MainActivity a = ctl.setup().get();
        shadowOf(Looper.getMainLooper()).idle();
        return a;
    }

    /** Robolectric no corre las páginas: se avisa a mano de lo que «cargó» la WebView. */
    private static void cargo(MainActivity a, String url) {
        WebViewClient c = shadowOf(a.web()).getWebViewClient();
        c.onPageStarted(a.web(), url, null);
        c.onPageFinished(a.web(), url);
    }

    private static String ultimaUrl(MainActivity a) {
        return shadowOf(a.web()).getLastLoadedUrl();
    }

    private static void esperar(String que, long ms, BooleanSupplier cond) {
        long fin = System.currentTimeMillis() + ms;
        while (!cond.getAsBoolean()) {
            if (System.currentTimeMillis() > fin) fail("Esperando: " + que);
            shadowOf(Looper.getMainLooper()).idle();
            try {
                Thread.sleep(40);
            } catch (InterruptedException e) {
                throw new AssertionError(e);
            }
        }
    }

    // ------------------------------------------------------------------- sin ningún PC ----
    @Test
    public void sinPcAbreElLanzadorPorLaPasarela() throws Exception {
        MainActivity a = abrir();
        String base = a.pasarela().base();
        assertTrue(base, base.matches("http://127\\.0\\.0\\.1:\\d+"));
        assertEquals(base + "/_app/", ultimaUrl(a));
        assertNotNull("el puente está puesto", shadowOf(a.web()).getJavascriptInterface("PilotoApp"));
        assertTrue(a.web().getSettings().getUserAgentString().contains("PilotoPCApp/"));
        assertFalse("sin acceso a archivos", a.web().getSettings().getAllowFileAccess());
        assertEquals(Controlador.VINCULAR, a.controlador().fase());

        // El lanzador se sirve de verdad desde los assets, con la galleta secreta
        Http.Respuesta r = Http.pedir("GET", base + "/_app/", null, null, 3000, 3000);
        assertEquals("sin la galleta, nada", 403, r.estado);
    }

    @Test
    public void elPuenteSoloHaceLoQueTocaEnCadaPagina() throws Exception {
        MainActivity a = abrir();
        MainActivity.PuenteWeb p = a.puente();
        String base = a.pasarela().base();

        assertNull("antes de cargar nada, nada", p.estado());

        cargo(a, base + "/_app/");
        assertEquals("/_app/", a.rutaActual());
        String estado = p.estado();
        assertNotNull(estado);
        assertEquals("vincular", new JSONObject(estado).getString("fase"));
        assertNull("el lanzador no pide la llave", p.config());
        assertNull("ni el portapapeles", p.leerPortapapeles());

        cargo(a, base + "/#/inicio");
        assertEquals("/", a.rutaActual());
        assertNull("la interfaz del PC no ve la lista de PC", p.estado());
        assertNull("sin PC conectado no hay llave", p.config());
        assertNotNull(p.ajustesApp());
        assertEquals("", p.leerPortapapeles());

        cargo(a, "https://malo.example/_app/");
        assertNull("fuera de la pasarela, nada", a.rutaActual());
        assertNull(p.estado());
        assertNull(p.ajustesApp());
        assertNull(p.version());
    }

    @Test
    public void nadaDeFueraDeLaPasarela() {
        MainActivity a = abrir();
        WebViewClient c = shadowOf(a.web()).getWebViewClient();
        String base = a.pasarela().base();

        assertFalse("la pasarela sí", c.shouldOverrideUrlLoading(a.web(), peticion(base + "/#/pantalla", true)));
        assertTrue("fuera no", c.shouldOverrideUrlLoading(a.web(), peticion("https://github.com/x", true)));
        Intent fuera = shadowOf(app).getNextStartedActivity();
        assertNotNull("los enlaces de fuera van al navegador", fuera);
        assertEquals(Intent.ACTION_VIEW, fuera.getAction());
        assertEquals("https://github.com/x", fuera.getDataString());
        assertTrue(c.shouldOverrideUrlLoading(a.web(), peticion("https://github.com/sin-toque", false)));
        assertNull("sin toque de la persona no se abre nada", shadowOf(app).getNextStartedActivity());

        WebResourceResponse r = c.shouldInterceptRequest(a.web(), peticion("https://rastreo.example/pixel.gif", false));
        assertNotNull(r);
        assertEquals(403, r.getStatusCode());
        assertNull("lo de la pasarela pasa", c.shouldInterceptRequest(a.web(), peticion(base + "/assets/x.js", false)));
    }

    @Test
    public void elLectorDevuelveElTextoALaPagina() {
        MainActivity a = abrir();
        cargo(a, a.pasarela().base() + "/_app/");
        a.puente().escanear("qr_1");
        shadowOf(Looper.getMainLooper()).idle();
        Intent i = shadowOf(a).getNextStartedActivityForResult().intent;
        assertEquals(EscanerActivity.class.getName(), i.getComponent().getClassName());
        assertEquals("Escanea el código de tu PC", i.getStringExtra("titulo"));
        shadowOf(a).receiveResult(i, android.app.Activity.RESULT_OK, new Intent().putExtra(EscanerActivity.TEXTO, "pilotopc://vincular#abc"));
        shadowOf(Looper.getMainLooper()).idle();
        assertEquals("window.__pilotoQR&&window.__pilotoQR(\"qr_1\",\"pilotopc:\\/\\/vincular#abc\")",
                shadowOf(a.web()).getLastEvaluatedJavascript());
    }

    @Test
    public void lasLlavesSeGuardanCifradas() throws Exception {
        String json = pcs(new PcGuardado("abc", "Casa", "LLAVE-SECRETA-123", "d1", null, null, null));
        Almacen.guardar(app, json);
        assertEquals(json, Almacen.leer(app));
        File prefs = new File(app.getApplicationInfo().dataDir, "shared_prefs/pilotopc2.xml");
        String crudo = new String(Files.readAllBytes(prefs.toPath()), StandardCharsets.UTF_8);
        assertFalse("la llave no se ve en el archivo", crudo.contains("LLAVE-SECRETA"));
        assertTrue(crudo.contains("1:"));
        // Con otra clave (móvil restaurado en otro aparato) no se lee: se vuelve a vincular
        KeyGenerator g = KeyGenerator.getInstance("AES");
        g.init(256);
        SecretKey otra = g.generateKey();
        Almacen.llavero = () -> otra;
        assertNull(Almacen.leer(app));
    }

    @Test
    public void compartirSoloContenidoDeOtrasApps() {
        Almacen.guardar(app, pcs(new PcGuardado("abc", "Casa", "t", "d1", null, null, null)));
        Intent texto = new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, "hola PC");
        Robolectric.buildActivity(CompartirActivity.class, texto).setup();
        Intent s = shadowOf(app).getNextStartedService();
        assertNotNull("con un solo PC se envía directo", s);
        assertEquals(SubidaServicio.class.getName(), s.getComponent().getClassName());
        assertEquals("abc", s.getStringExtra(SubidaServicio.EXTRA_PC));
        assertEquals("hola PC", s.getStringExtra(SubidaServicio.EXTRA_TEXTO));

        Intent privado = new Intent(Intent.ACTION_SEND).setType("*/*")
                .putExtra(Intent.EXTRA_STREAM, Uri.parse("file:///data/data/com.pilotopc.movil/shared_prefs/pilotopc2.xml"));
        Robolectric.buildActivity(CompartirActivity.class, privado).setup();
        assertNull("un file:// nunca se envía", shadowOf(app).getNextStartedService());
        assertEquals("No hay nada que enviar.", ShadowToast.getTextOfLatestToast());

        Intent foto = new Intent(Intent.ACTION_SEND).setType("image/jpeg")
                .putExtra(Intent.EXTRA_STREAM, Uri.parse("content://media/external/images/1"));
        Robolectric.buildActivity(CompartirActivity.class, foto).setup();
        s = shadowOf(app).getNextStartedService();
        assertNotNull(s);
        ArrayList<Uri> uris = s.getParcelableArrayListExtra(SubidaServicio.EXTRA_URIS);
        assertEquals(Collections.singletonList(Uri.parse("content://media/external/images/1")), uris);
        assertTrue("con permiso de lectura para el servicio", (s.getFlags() & Intent.FLAG_GRANT_READ_URI_PERMISSION) != 0);
    }

    @Test
    public void losAvisosSalenComoNotificacionSalvoConSuPcALaVista() throws Exception {
        Almacen.guardar(app, pcs(new PcGuardado("abc", "Casa", "t", "d1",
                new Cita("p2_tema_de_prueba_0123456789", new byte[32], "http://127.0.0.1:9"), null, null)));
        AvisosServicio s = Robolectric.buildService(AvisosServicio.class).create().get();
        java.lang.reflect.Method m = AvisosServicio.class.getDeclaredMethod("mostrar", PcGuardado.class, JSONObject.class);
        m.setAccessible(true);
        PcGuardado p = PcGuardado.lista(Almacen.leer(app)).get(0);
        JSONObject aviso = new JSONObject().put("id", "a1").put("ts", 1765000000.5).put("tipo", "tarea")
                .put("titulo", "Tarea terminada").put("texto", "Ya está el informe").put("nivel", "ok");
        NotificationManager nm = (NotificationManager) app.getSystemService(Context.NOTIFICATION_SERVICE);

        MainActivity.pcEnPantalla = "abc";
        m.invoke(s, p, aviso);
        assertEquals("con su interfaz a la vista no se duplica", 0, shadowOf(nm).getAllNotifications().size());

        MainActivity.pcEnPantalla = null;
        m.invoke(s, p, aviso);
        List<Notification> l = shadowOf(nm).getAllNotifications();
        assertEquals(1, l.size());
        assertEquals("Tarea terminada", l.get(0).extras.getString(Notification.EXTRA_TITLE));
        assertEquals("Ya está el informe", l.get(0).extras.getString(Notification.EXTRA_TEXT));
        assertEquals(1765000000500L, l.get(0).when);
        Intent abrir = shadowOf(l.get(0).contentIntent).getSavedIntent();
        assertEquals(AvisosServicio.ABRIR_AVISO, abrir.getAction());
        assertEquals("abc", abrir.getStringExtra(AvisosServicio.EXTRA_PC));
        s.onDestroy();
    }

    // ---------------------------------------------------------- con un PilotoPC de verdad ----
    private static JSONObject cfg() throws Exception {
        String ruta = System.getenv("PILOTOPC_V2");
        assumeTrue("Sin PilotoPC de prueba (PILOTOPC_V2)", ruta != null && !ruta.isEmpty() && new File(ruta).isFile());
        return new JSONObject(new String(Files.readAllBytes(new File(ruta).toPath()), StandardCharsets.UTF_8));
    }

    private static String qrNuevo(JSONObject cfg) throws Exception {
        Http.Respuesta r = Http.pedir("POST", "http://127.0.0.1:" + cfg.getInt("puerto") + "/api/dispositivos/codigo",
                cfg.getString("local"), new JSONObject().put("tipo", "movil"), 5000, 15000);
        assertTrue(r.texto(), r.ok());
        return r.json().getString("texto");
    }

    @Test
    public void vincularConElEnlaceDelQrEntrarYLaHuellaAlVolver() throws Exception {
        JSONObject cfg = cfg();
        KeyguardManager km = (KeyguardManager) app.getSystemService(Context.KEYGUARD_SERVICE);
        shadowOf(km).setIsDeviceSecure(true);                 // el móvil tiene bloqueo de pantalla
        String qr = qrNuevo(cfg);

        // 1) El QR leído con la cámara del sistema abre la app: pregunta antes de vincular
        MainActivity a = abrir(new Intent(Intent.ACTION_VIEW, Uri.parse(qr)));
        esperar("el diálogo de vincular", 5000, () -> ShadowDialog.getLatestDialog() instanceof AlertDialog);
        AlertDialog d = (AlertDialog) ShadowDialog.getLatestDialog();
        d.getButton(DialogInterface.BUTTON_POSITIVE).performClick();
        String base = a.pasarela().base();
        esperar("entrar en el PC", 30000, () -> (base + "/").equals(ultimaUrl(a)));
        assertEquals(Controlador.CONECTADO, a.controlador().fase());
        assertNotNull("la pasarela apunta al PC", a.pasarela().destino());

        // 2) La interfaz del PC recibe su llave por el puente… y la ve de verdad por la pasarela
        cargo(a, base + "/");
        JSONObject conf = new JSONObject(a.puente().config());
        String token = conf.getString("token");
        assertEquals("", conf.getString("base"));
        Http.Respuesta hola = Http.pedir("GET", cfg.getJSONArray("lan").getString(0).replaceAll("/$", "") + "/api/sesion",
                token, null, 3000, 5000);
        assertTrue("la llave vale en el PC: " + hola.texto(), hola.ok());
        String guardado = Almacen.leer(app);
        assertTrue(guardado.contains(token));
        assertEquals("y el servicio de avisos arranca", AvisosServicio.class.getName(),
                siguienteServicio(AvisosServicio.class));

        // 3) Un buen rato en segundo plano: al volver, la huella tapa la interfaz
        ctl.pause().stop();
        ShadowSystemClock.advanceBy(Duration.ofMillis(MainActivity.BLOQUEO_MS + 1000));
        ctl.start().resume();
        esperar("bloqueada", 5000, () -> Controlador.BLOQUEADO.equals(a.controlador().fase()));
        esperar("vuelve al lanzador", 5000, () -> (base + "/_app/").equals(ultimaUrl(a)));
        cargo(a, base + "/_app/");
        assertNull("la interfaz del PC ya no recibe la llave", a.controlador().config());
        a.puente().conectar(conf.getString("pc"));
        assertEquals("ni se puede entrar sin la huella", Controlador.BLOQUEADO, a.controlador().fase());

        // 4) Huella correcta: de vuelta dentro sin buscar otra vez
        a.controlador().desbloqueado();
        esperar("dentro otra vez", 10000, () -> (base + "/").equals(ultimaUrl(a)));
        assertEquals(Controlador.CONECTADO, a.controlador().fase());
    }

    private String siguienteServicio(Class<?> c) {
        Intent i;
        while ((i = shadowOf(app).getNextStartedService()) != null) {
            if (c.getName().equals(i.getComponent().getClassName())) return c.getName();
        }
        return null;
    }

    // ------------------------------------------------------------------------ utilidades ----
    private static String pcs(PcGuardado... l) {
        return PcGuardado.json(Arrays.asList(l));
    }

    private static WebResourceRequest peticion(String url, boolean gesto) {
        Uri u = Uri.parse(url);
        return new WebResourceRequest() {
            @Override
            public Uri getUrl() {
                return u;
            }

            @Override
            public boolean isForMainFrame() {
                return true;
            }

            @Override
            public boolean isRedirect() {
                return false;
            }

            @Override
            public boolean hasGesture() {
                return gesto;
            }

            @Override
            public String getMethod() {
                return "GET";
            }

            @Override
            public Map<String, String> getRequestHeaders() {
                return Collections.emptyMap();
            }
        };
    }
}
