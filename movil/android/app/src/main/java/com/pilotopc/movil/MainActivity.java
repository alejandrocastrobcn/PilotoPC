package com.pilotopc.movil;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.DownloadManager;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.media.projection.MediaProjectionConfig;
import android.media.projection.MediaProjectionManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.Settings;
import android.util.Log;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.webkit.ConsoleMessage;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.TextView;
import android.widget.Toast;

import com.pilotopc.movil.nucleo.Acciones;
import com.pilotopc.movil.nucleo.Buscador;
import com.pilotopc.movil.nucleo.Controlador;
import com.pilotopc.movil.nucleo.Pasarela;
import com.pilotopc.movil.nucleo.PcGuardado;
import com.pilotopc.movil.nucleo.Vinculo;

import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.io.InputStream;
import java.security.SecureRandom;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * PilotoPC para Android 2.0: una sola pantalla (WebView) que enseña el lanzador de la app o la interfaz del PC,
 * las dos servidas por la pasarela local (http://127.0.0.1:47613): contexto seguro y mismo origen.
 *
 * <p>El cerebro (qué PC, por dónde, cuándo cambiar de camino) es {@link Controlador}; lo que las páginas pueden
 * pedir es {@link Acciones}, con permisos según la página a la vista. Aquí solo va lo que necesita Android.
 */
public class MainActivity extends Activity {
    /** El PC cuya interfaz está a la vista ahora (para no duplicar sus avisos en notificaciones). */
    static volatile String pcEnPantalla;

    private static final int PUERTO = 47613;
    /** Tras este rato en segundo plano, se vuelve a pedir la huella. */
    static final long BLOQUEO_MS = 60_000;
    private static final int PIDE_QR = 11;
    private static final int PIDE_ARCHIVOS = 12;
    private static final int PERMISO_MICRO = 13;
    private static final int PERMISO_AVISOS = 14;
    private static final int PERMISO_ESCRIBIR = 15;
    private static final int PIDE_CAPTURA = 16;
    static final String ABRIR_ESPEJO = "com.pilotopc.movil.ESPEJO";
    private static final int FONDO = Color.parseColor("#0B0D12");
    private static final String PC = "pc";
    private static final String LANZADOR = "lanzador";

    private final Handler ui = new Handler(Looper.getMainLooper());
    private final ExecutorService fondo = Executors.newCachedThreadPool();
    private FrameLayout raiz;
    private WebView web;
    private String secreto;
    private Pasarela pasarela;
    private Controlador c;
    private Acciones acciones;
    private Huella huella;
    private Voz voz;
    private Red red;

    /** Ruta de la página a la vista («/_app/», «/»…); null si no es de la pasarela. La lee el hilo del puente. */
    private volatile String ruta;
    /** Lo último que se pidió cargar (PC o LANZADOR), para no recargar lo que ya está. */
    private String pedida;
    private String fase = "";
    private boolean visible;
    private long fondoDesde;
    /** Se abrió otra pantalla a propósito (lector, archivos, huella): al volver no es «volver del fondo». */
    private boolean esperandoOtraApp;
    private boolean huellaAuto;
    private boolean completa;
    private ValueCallback<Uri[]> archivos;
    private String qrId;
    private String vozPendiente;
    private String[] descargaPendiente;
    private String abrirPendiente;
    private String pcPendiente;
    private String vinculoPendiente;
    /** El PC pidió (por un aviso) manejar el móvil: al entrar en él, se pregunta. */
    private String espejoPendiente;
    private PcGuardado espejoPara;
    private String espejoRuta;
    private final Runnable alCambiarEspejo = () -> ui.post(this::avisarEspejo);

    // ------------------------------------------------------------------ ciclo de vida ----
    @Override
    protected void onCreate(Bundle guardado) {
        super.onCreate(guardado);
        raiz = new FrameLayout(this);
        raiz.setBackgroundColor(FONDO);
        setContentView(raiz);
        huella = new Huella(this);
        voz = new Voz(this, (id, tipo, texto) -> ui.post(() -> js("window.__pilotoVoz&&window.__pilotoVoz(" + q(id) + ","
                + q(tipo) + "," + q(texto) + ")")));
        secreto = aleatorio();
        try {
            pasarela = new Pasarela(PUERTO, secreto, this::archivoDeLaApp, (d, motivo) -> {
                Controlador x = c;
                if (x != null) x.sinConexion();
            }, null);
        } catch (IOException e) {
            Log.e(App.LOG, "Pasarela", e);
            fatal("PilotoPC no puede arrancar (" + e.getMessage() + "). Cierra la app y vuelve a abrirla.");
            return;
        }
        c = new Controlador(new Telefono(), pasarela, new Buscador(t -> Log.i(App.LOG, t)));
        EspejoServicio.oyente = alCambiarEspejo;
        acciones = new Acciones(c, pasarela, new Nativo());
        red = new Red(this, () -> {
            Controlador x = c;
            if (x != null) x.redCambiada();
        });
        crearWeb();
        Actualizador.limpiar(this);
        CookieManager cm = CookieManager.getInstance();
        cm.setAcceptCookie(true);
        cm.setCookie(pasarela.base(), pasarela.galleta(), ok -> {
            cm.flush();
            if (isFinishing() || isDestroyed()) return;
            cargar(LANZADOR);
            c.arrancar();
            red.empezar();
            entrante(getIntent());
        });
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (c == null) return;
        entrante(intent);
    }

    @Override
    protected void onStart() {
        super.onStart();
        visible = true;
        if (web != null) web.onResume();
        if (c == null) return;
        long fuera = fondoDesde > 0 ? SystemClock.elapsedRealtime() - fondoDesde : 0;
        // Volver de una pantalla abierta a propósito (lector, archivos…) no cuenta, salvo que se tarde muchísimo
        if (fuera > BLOQUEO_MS && (!esperandoOtraApp || fuera > 10 * BLOQUEO_MS)) c.bloquear();
        fondoDesde = 0;
        if (Controlador.BLOQUEADO.equals(fase)) pedirHuella(true);
        AvisosServicio.actualizar(this);      // por si se cambió el permiso en los ajustes del móvil
        avisarAjustes();
        avisarEspejo();
        actualizarPcEnPantalla();
    }

    @Override
    protected void onStop() {
        visible = false;
        fondoDesde = SystemClock.elapsedRealtime();
        pcEnPantalla = null;
        huellaAuto = false;                   // al volver se vuelve a pedir sola
        if (voz != null) voz.parar();
        if (web != null) web.onPause();      // la página pasa a «oculta»: la pantalla remota deja de pedir vídeo
        super.onStop();
    }

    @Override
    protected void onDestroy() {
        pcEnPantalla = null;
        if (EspejoServicio.oyente == alCambiarEspejo) EspejoServicio.oyente = null;
        if (red != null) red.parar();
        if (voz != null) voz.cerrar();
        if (c != null) c.cerrar();
        if (pasarela != null) pasarela.close();
        fondo.shutdownNow();
        if (archivos != null) archivos.onReceiveValue(null);
        if (web != null) {
            raiz.removeView(web);
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (web == null) {
            super.onBackPressed();
            return;
        }
        // La página decide (cerrar un diálogo, salir de pantalla completa, volver a Inicio…); si no, al fondo
        web.evaluateJavascript("(function(){try{return window.__pilotoAtras?!!window.__pilotoAtras():false}catch(e){return false}})()",
                r -> {
                    if (!"true".equals(r)) moveTaskToBack(true);
                });
    }

    @Override
    protected void onActivityResult(int peticion, int codigo, Intent datos) {
        super.onActivityResult(peticion, codigo, datos);
        esperandoOtraApp = false;
        if (huella.resultado(peticion, codigo)) return;
        if (peticion == PIDE_QR) {
            String texto = codigo == RESULT_OK && datos != null ? datos.getStringExtra(EscanerActivity.TEXTO) : null;
            responderQr(texto);
        } else if (peticion == PIDE_ARCHIVOS) {
            ValueCallback<Uri[]> cb = archivos;
            archivos = null;
            if (cb != null) cb.onReceiveValue(codigo == RESULT_OK ? elegidos(datos) : null);
        } else if (peticion == PIDE_CAPTURA) {
            capturaAceptada(codigo, datos);
        }
    }

    @Override
    public void onRequestPermissionsResult(int peticion, String[] permisos, int[] resultados) {
        super.onRequestPermissionsResult(peticion, permisos, resultados);
        boolean si = resultados.length > 0 && resultados[0] == PackageManager.PERMISSION_GRANTED;
        if (peticion == PERMISO_MICRO) {
            String id = vozPendiente;
            vozPendiente = null;
            if (id == null) return;
            if (si) voz.escuchar(id);
            else voz.sinPermiso(id);
        } else if (peticion == PERMISO_AVISOS) {
            AvisosServicio.actualizar(this);
            avisarAjustes();
        } else if (peticion == PERMISO_ESCRIBIR) {
            String[] d = descargaPendiente;
            descargaPendiente = null;
            if (d == null) return;
            if (si) descargarYa(d[0], d[1]);
            else toast("Sin permiso para guardar en Descargas.");
        }
    }

    // ------------------------------------------------------------------------ WebView ----
    @SuppressLint("SetJavaScriptEnabled")
    private void crearWeb() {
        web = new WebView(this);
        web.setBackgroundColor(FONDO);
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);       // el sonido del PC empieza solo
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setSupportMultipleWindows(false);
        s.setJavaScriptCanOpenWindowsAutomatically(false);
        s.setGeolocationEnabled(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setDisplayZoomControls(false);
        // Letra del sistema más grande: se respeta, pero sin romper el diseño
        float escala = getResources().getConfiguration().fontScale;
        s.setTextZoom(Math.max(100, Math.min(120, Math.round(escala * 100))));
        if (Build.VERSION.SDK_INT >= 26) s.setSafeBrowsingEnabled(false);   // todo es local: nada que consultar
        s.setUserAgentString(s.getUserAgentString() + " PilotoPCApp/" + App.version(this));
        if (BuildConfig.DEBUG) WebView.setWebContentsDebuggingEnabled(true);
        web.addJavascriptInterface(new PuenteWeb(), "PilotoApp");
        web.setWebViewClient(new Cliente());
        web.setWebChromeClient(new Cromo());
        web.setDownloadListener((url, agente, disposicion, tipo, largo) -> {
            if (enPc()) acciones.descargar(url, URLUtil.guessFileName(url, disposicion, tipo));
        });
        raiz.addView(web, 0, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    /** Enseña la interfaz del PC o el lanzador (si ya está, no recarga). */
    private void cargar(String que) {
        if (web == null || que.equals(pedida)) return;
        pedida = que;
        web.loadUrl(pasarela.base() + (PC.equals(que) ? "/" : "/_app/"));
    }

    private InputStream archivoDeLaApp(String r) throws IOException {
        try {
            return getAssets().open("app/" + r);
        } catch (FileNotFoundException e) {
            return null;
        }
    }

    private boolean esNuestra(Uri u) {
        return u != null && "http".equals(u.getScheme()) && "127.0.0.1".equals(u.getHost()) && pasarela != null
                && u.getPort() == pasarela.puerto();
    }

    private void verPagina(String url) {
        Uri u = url == null ? null : Uri.parse(url);
        if (esNuestra(u)) {
            String p = u.getPath();
            ruta = p == null || p.isEmpty() ? "/" : p;
            pedida = Acciones.esLanzador(ruta) ? LANZADOR : PC;
        } else {
            ruta = null;
        }
        actualizarPcEnPantalla();
    }

    private boolean enLanzador() {
        String r = ruta;
        return r != null && Acciones.esLanzador(r);
    }

    private boolean enPc() {
        String r = ruta;
        return r != null && !Acciones.esLanzador(r);
    }

    private final class Cliente extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest req) {
            Uri u = req.getUrl();
            if (esNuestra(u)) return false;
            String s = u.getScheme() == null ? "" : u.getScheme().toLowerCase(Locale.ROOT);
            if (s.equals("pilotopc")) {
                vinculoEntrante(u.toString());
            } else if ((s.equals("http") || s.equals("https") || s.equals("mailto")) && req.hasGesture()) {
                abrirFuera(u);                                  // enlaces a fuera (GitHub…): al navegador
            }
            return true;
        }

        /** Nada fuera de la pasarela: ni scripts, ni imágenes, ni rastreadores. */
        @Override
        public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest req) {
            Uri u = req.getUrl();
            String s = u.getScheme() == null ? "" : u.getScheme();
            if ((s.equals("http") || s.equals("https")) && !esNuestra(u)) {
                return new WebResourceResponse("text/plain", "utf-8", 403, "Prohibido", Collections.emptyMap(),
                        new ByteArrayInputStream(new byte[0]));
            }
            return null;
        }

        @Override
        public void onPageStarted(WebView v, String url, android.graphics.Bitmap icono) {
            verPagina(url);
        }

        @Override
        public void doUpdateVisitedHistory(WebView v, String url, boolean recarga) {
            verPagina(url);
        }

        @Override
        public void onPageFinished(WebView v, String url) {
            v.clearHistory();                                   // «atrás» nunca vuelve a la página anterior
            if (enPc() && abrirPendiente != null) llamarAbrir(0);
            if (enLanzador()) {
                if (completa) ponerPantallaCompleta(false, false);
                pantallaEncendida(false);
            }
        }

        @Override
        public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail detalle) {
            // El motor de la página se cerró (memoria): otra WebView, sin cerrar la app
            if (v != web) return true;
            raiz.removeView(web);
            web.destroy();
            web = null;
            ruta = null;
            pedida = null;
            crearWeb();
            cargar(Controlador.CONECTADO.equals(c.fase()) && !c.bloqueado() ? PC : LANZADOR);
            return true;
        }
    }

    private final class Cromo extends WebChromeClient {
        @Override
        public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
            if (archivos != null) archivos.onReceiveValue(null);
            archivos = cb;
            Intent i = p.createIntent();
            if (p.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE) i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
            try {
                esperandoOtraApp = true;
                startActivityForResult(i, PIDE_ARCHIVOS);
                return true;
            } catch (ActivityNotFoundException e) {
                archivos = null;
                esperandoOtraApp = false;
                toast("No hay ninguna app para elegir archivos.");
                return false;
            }
        }

        /** Cámara, micrófono…: la página nunca los pide directamente (la voz y el QR van por la app). */
        @Override
        public void onPermissionRequest(PermissionRequest p) {
            p.deny();
        }

        @Override
        public boolean onConsoleMessage(ConsoleMessage m) {
            if (BuildConfig.DEBUG) Log.d(App.LOG, "web: " + m.message() + " (" + m.sourceId() + ":" + m.lineNumber() + ")");
            return true;
        }
    }

    private static Uri[] elegidos(Intent datos) {
        if (datos == null) return null;
        ClipData cd = datos.getClipData();
        if (cd != null && cd.getItemCount() > 0) {
            Uri[] l = new Uri[cd.getItemCount()];
            for (int n = 0; n < l.length; n++) l[n] = cd.getItemAt(n).getUri();
            return l;
        }
        return datos.getData() == null ? null : new Uri[]{datos.getData()};
    }

    // ------------------------------------------------------------- del núcleo a Android ----
    private final class Telefono implements Controlador.Plataforma {
        @Override
        public String leer() {
            return Almacen.leer(MainActivity.this);
        }

        @Override
        public void guardar(String json) {
            Almacen.guardar(MainActivity.this, json);
        }

        @Override
        public void estado(String json) {
            ui.post(() -> alEstado(json));
        }

        @Override
        public void abrirPc() {
            ui.post(() -> cargar(PC));
        }

        @Override
        public void abrirLanzador() {
            ui.post(() -> {
                if (completa) ponerPantallaCompleta(false, false);
                pantallaEncendida(false);
                cargar(LANZADOR);
            });
        }

        @Override
        public boolean hayWifi() {
            return Red.hayWifi(MainActivity.this);
        }

        @Override
        public int despertar(java.util.List<com.pilotopc.movil.nucleo.Despertador.Tarjeta> tarjetas) {
            android.net.Network n = Red.wifi(MainActivity.this);     // por la WiFi aunque no tenga Internet
            return com.pilotopc.movil.nucleo.Despertador.enviar(tarjetas, n == null ? null : n::bindSocket);
        }

        @Override
        public String nombreMovil() {
            return App.nombreMovil(MainActivity.this);
        }

        @Override
        public String modelo() {
            return App.modelo();
        }

        @Override
        public boolean huellaActiva() {
            return Almacen.huella(MainActivity.this) && Huella.posible(MainActivity.this);
        }

        @Override
        public int versionCode() {
            return App.versionCode(MainActivity.this);
        }

        @Override
        public void pcsCambiados(List<PcGuardado> pcs) {
            AvisosServicio.actualizar(MainActivity.this);
            if (!pcs.isEmpty()) ui.post(MainActivity.this::pedirPermisoAvisosUnaVez);
        }

        @Override
        public void log(String texto) {
            Log.i(App.LOG, texto);
        }
    }

    private void alEstado(String json) {
        String antes = fase;
        try {
            fase = new JSONObject(json).optString("fase");
        } catch (Exception e) {
            fase = "";
        }
        if (enLanzador()) js("window.__pilotoApp&&window.__pilotoApp(" + q(json) + ")");
        if (Controlador.BLOQUEADO.equals(fase)) {
            if (!antes.equals(fase)) huellaAuto = false;
            if (visible) pedirHuella(true);
        } else if (Controlador.BLOQUEADO.equals(antes)) {
            // Recién desbloqueado: lo que esperaba a la huella
            String v = vinculoPendiente;
            vinculoPendiente = null;
            if (v != null) vinculoEntrante(v);
            String p = pcPendiente;
            pcPendiente = null;
            if (p != null) abrirAvisos(p);
        }
        String e = espejoPendiente;
        PcGuardado act = c.actual();
        if (e != null && Controlador.CONECTADO.equals(fase) && act != null && act.pc.equals(e)) {
            espejoPendiente = null;
            ui.postDelayed(this::empezarEspejo, 600);       // que se vea primero la interfaz del PC
        }
        actualizarPcEnPantalla();
    }

    private void actualizarPcEnPantalla() {
        PcGuardado a = c == null ? null : c.actual();
        pcEnPantalla = visible && enPc() && Controlador.CONECTADO.equals(fase) && a != null ? a.pc : null;
    }

    // ------------------------------------------------------------------------ huella ----
    private void pedirHuella(boolean sola) {
        if (sola && huellaAuto) return;                         // una vez sola; luego con el botón
        if (!c.bloqueado() || huella.pidiendo()) return;
        huellaAuto = true;
        esperandoOtraApp = true;
        huella.pedir("Desbloquear PilotoPC", "Usa tu huella o el bloqueo de pantalla del móvil", new Huella.Resultado() {
            @Override
            public void ok() {
                esperandoOtraApp = false;
                c.desbloqueado();
            }

            @Override
            public void no(String motivo) {
                esperandoOtraApp = false;
                if (motivo != null) toast(motivo);
            }
        });
    }

    private void cambiarHuella(boolean si) {
        if (si) {
            if (Huella.posible(this)) Almacen.huella(this, true);
            else toast("Pon primero un bloqueo de pantalla (PIN, patrón o huella) en los ajustes del móvil.");
            avisarAjustes();
            return;
        }
        esperandoOtraApp = true;
        huella.pedir("Quitar la huella", "Confirma que eres tú", new Huella.Resultado() {
            @Override
            public void ok() {
                esperandoOtraApp = false;
                Almacen.huella(MainActivity.this, false);
                avisarAjustes();
            }

            @Override
            public void no(String motivo) {
                esperandoOtraApp = false;
                if (motivo != null) toast(motivo);
                avisarAjustes();
            }
        });
    }

    // ------------------------------------------------------------------------ avisos ----
    private void cambiarAvisos(boolean si) {
        Almacen.avisos(this, si);
        if (si && !AvisosServicio.permitido(this)) {
            if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
                    && (!Almacen.permisoAvisosPedido(this) || shouldShowRequestPermissionRationale(Manifest.permission.POST_NOTIFICATIONS))) {
                Almacen.permisoAvisosPedido(this, true);
                requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, PERMISO_AVISOS);
                return;
            }
            abrirAjustesAvisos();                               // ya se dijo que no: solo desde los ajustes
        }
        AvisosServicio.actualizar(this);
        avisarAjustes();
    }

    private void pedirPermisoAvisosUnaVez() {
        if (Build.VERSION.SDK_INT < 33 || !visible || !Almacen.avisos(this) || Almacen.permisoAvisosPedido(this)) return;
        if (checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED) return;
        Almacen.permisoAvisosPedido(this, true);
        requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, PERMISO_AVISOS);
    }

    private void abrirAjustesAvisos() {
        Intent i;
        if (Build.VERSION.SDK_INT >= 26) {
            i = new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, getPackageName());
        } else {
            i = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName()));
        }
        try {
            startActivity(i);
        } catch (ActivityNotFoundException e) {
            toast("Permite las notificaciones de PilotoPC en los ajustes del móvil.");
        }
    }

    /** Los ajustes de «Esta app» cambiaron (huella, avisos…): que la interfaz del PC lo vea. */
    private void avisarAjustes() {
        if (acciones != null && enPc()) {
            js("window.__pilotoAjustesApp&&window.__pilotoAjustesApp(" + q(acciones.ajustesApp()) + ")");
        }
    }

    /** Tocar una notificación de aviso: entrar en ese PC y abrir su campana. */
    private void abrirAvisos(String pc) {
        if (pc == null) return;
        if (c.bloqueado()) {
            pcPendiente = pc;
            return;
        }
        abrirPendiente = "avisos";
        PcGuardado a = c.actual();
        if (a != null && a.pc.equals(pc) && Controlador.CONECTADO.equals(c.fase())) {
            if (enPc()) llamarAbrir(0);
            else cargar(PC);
        } else {
            c.conectar(pc);
        }
    }

    private void llamarAbrir(int intento) {
        if (web == null || abrirPendiente == null) return;
        String que = abrirPendiente;
        web.evaluateJavascript("(function(){if(window.__pilotoAbrir){window.__pilotoAbrir(" + q(que) + ");return true}return false})()",
                r -> {
                    if ("true".equals(r)) abrirPendiente = null;
                    else if (intento < 20) ui.postDelayed(() -> llamarAbrir(intento + 1), 500);
                    else abrirPendiente = null;
                });
    }

    // ------------------------------------------------------------- lo que llega de fuera ----
    private void entrante(Intent i) {
        if (i == null || (i.getFlags() & Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) != 0) return;
        String a = i.getAction();
        if (Actualizador.INSTALADO.equals(a)) {
            String m = Actualizador.resultado(this, i);
            if (m != null) toast(m);
        } else if (AvisosServicio.ABRIR_AVISO.equals(a)) {
            abrirAvisos(i.getStringExtra(AvisosServicio.EXTRA_PC));
        } else if (ABRIR_ESPEJO.equals(a)) {
            espejoDesdeAviso(i.getStringExtra(AvisosServicio.EXTRA_PC));
        } else if (Intent.ACTION_VIEW.equals(a) && i.getData() != null && "pilotopc".equals(i.getData().getScheme())) {
            vinculoEntrante(i.getDataString());
        }
        setIntent(new Intent(Intent.ACTION_MAIN));            // no repetirlo si se recrea la actividad
    }

    /** Un enlace «pilotopc://vincular#…» (QR leído con la cámara del sistema): preguntar antes de vincular. */
    private void vinculoEntrante(String texto) {
        Vinculo v;
        try {
            v = Vinculo.leer(texto);
        } catch (Vinculo.NoVale e) {
            toast(e.getMessage());
            return;
        }
        if (c.bloqueado()) {
            vinculoPendiente = texto;
            return;
        }
        new AlertDialog.Builder(this, R.style.Tema_Dialogo)
                .setTitle("¿Vincular con «" + v.nombre + "»?")
                .setMessage("Este móvil podrá ver y controlar ese PC. Hazlo solo si es tuyo y acabas de abrir su código.")
                .setPositiveButton("Vincular", (d, w) -> c.vincular(texto))
                .setNegativeButton("Cancelar", null)
                .show();
    }

    private void abrirFuera(Uri u) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, u).addCategory(Intent.CATEGORY_BROWSABLE));
        } catch (ActivityNotFoundException e) {
            toast("No hay ningún navegador para abrir el enlace.");
        }
    }

    // --------------------------------------------------------- manejar el móvil ----
    /** Que la interfaz del PC (dentro de la app) sepa cómo va «Manejar el móvil desde el PC». */
    private void avisarEspejo() {
        if (enPc()) js("window.__pilotoEspejo&&window.__pilotoEspejo(" + q(EspejoServicio.estado()) + ")");
    }

    /** Tocar el aviso «el PC quiere manejar tu móvil»: entrar en ese PC y preguntar. */
    private void espejoDesdeAviso(String pc) {
        if (pc == null) return;
        PcGuardado a = c.actual();
        if (!c.bloqueado() && a != null && a.pc.equals(pc) && Controlador.CONECTADO.equals(c.fase())) {
            if (!enPc()) cargar(PC);
            ui.postDelayed(this::empezarEspejo, 600);
            return;
        }
        espejoPendiente = pc;
        if (!c.bloqueado()) c.conectar(pc);
    }

    /** Android pregunta «¿Compartir la pantalla?» (siempre: no se puede saltar). */
    private void empezarEspejo() {
        PcGuardado a = c.actual();
        Buscador.Ruta r = c.ruta();
        if (a == null || r == null || !Controlador.CONECTADO.equals(c.fase())) {
            toast("Entra primero en tu PC.");
            return;
        }
        if (EspejoServicio.activo() && a.pc.equals(EspejoServicio.pcId)) {
            avisarEspejo();
            return;
        }
        MediaProjectionManager mpm = (MediaProjectionManager) getSystemService(Context.MEDIA_PROJECTION_SERVICE);
        if (mpm == null) {
            toast("Este móvil no deja compartir la pantalla.");
            return;
        }
        Intent i = Build.VERSION.SDK_INT >= 34
                ? mpm.createScreenCaptureIntent(MediaProjectionConfig.createConfigForDefaultDisplay())
                : mpm.createScreenCaptureIntent();
        espejoPara = a;
        espejoRuta = r.base;
        esperandoOtraApp = true;
        try {
            startActivityForResult(i, PIDE_CAPTURA);
        } catch (ActivityNotFoundException e) {
            esperandoOtraApp = false;
            toast("Este móvil no deja compartir la pantalla.");
        }
    }

    private void capturaAceptada(int codigo, Intent datos) {
        PcGuardado a = espejoPara;
        String base = espejoRuta;
        espejoPara = null;
        espejoRuta = null;
        if (codigo != RESULT_OK || datos == null || a == null || base == null) {
            EspejoServicio.detalle = "No se compartió la pantalla (cancelado en el móvil).";
            avisarEspejo();
            return;
        }
        Intent s = new Intent(this, EspejoServicio.class)
                .putExtra(EspejoServicio.EXTRA_RESULTADO, codigo)
                .putExtra(EspejoServicio.EXTRA_DATOS, datos)
                .putExtra(EspejoServicio.EXTRA_BASE, base)
                .putExtra(EspejoServicio.EXTRA_TOKEN, a.token)
                .putExtra(EspejoServicio.EXTRA_PC, a.pc)
                .putExtra(EspejoServicio.EXTRA_NOMBRE, a.nombre);
        try {
            if (Build.VERSION.SDK_INT >= 26) startForegroundService(s);
            else startService(s);
        } catch (RuntimeException e) {
            Log.w(App.LOG, "Espejo", e);
            toast("No se pudo empezar a compartir: " + e.getMessage());
        }
    }

    private void pararEspejo() {
        if (!EspejoServicio.activo()) return;
        startService(new Intent(this, EspejoServicio.class).setAction(EspejoServicio.PARAR));
    }

    private void abrirAjuste(Intent i) {
        esperandoOtraApp = true;
        try {
            startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        } catch (ActivityNotFoundException e) {
            esperandoOtraApp = false;
            toast("No encuentro ese ajuste en este móvil.");
        }
    }

    // ------------------------------------------------------------ cosas del teléfono ----
    @SuppressWarnings("deprecation")
    private void ponerPantallaCompleta(boolean si, boolean horizontal) {
        Window w = getWindow();
        if (Build.VERSION.SDK_INT >= 30) {
            WindowInsetsController ic = w.getInsetsController();
            if (ic != null) {
                if (si) {
                    ic.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
                    ic.hide(WindowInsets.Type.systemBars());
                } else {
                    ic.show(WindowInsets.Type.systemBars());
                }
            }
        } else {
            w.getDecorView().setSystemUiVisibility(si ? View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN
                    | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                    | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_STABLE : 0);
        }
        if (Build.VERSION.SDK_INT >= 28) {
            WindowManager.LayoutParams lp = w.getAttributes();
            lp.layoutInDisplayCutoutMode = si ? WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
                    : WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_DEFAULT;
            w.setAttributes(lp);
        }
        setRequestedOrientation(si && horizontal ? ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
                : ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED);
        completa = si;
    }

    private void pantallaEncendida(boolean si) {
        if (si) getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
    }

    private void escanear(String id) {
        if (qrId != null) responderQr(null);                   // uno a la vez
        if (c.bloqueado()) {
            ui.post(() -> js("window.__pilotoQR&&window.__pilotoQR(" + q(id) + ",null)"));
            return;
        }
        qrId = id;
        Intent i = new Intent(this, EscanerActivity.class);
        if (enLanzador()) {
            i.putExtra("titulo", "Escanea el código de tu PC");
            i.putExtra("pista", "En el PC: PilotoPC › Dispositivos › Vincular un móvil");
        } else {
            i.putExtra("titulo", "Escanea el código");
            i.putExtra("pista", "Apunta a la pantalla donde se ve el código QR.");
        }
        esperandoOtraApp = true;
        startActivityForResult(i, PIDE_QR);
    }

    private void responderQr(String texto) {
        String id = qrId;
        qrId = null;
        if (id != null) js("window.__pilotoQR&&window.__pilotoQR(" + q(id) + "," + (texto == null ? "null" : q(texto)) + ")");
    }

    private void descargar(String url, String nombre) {
        if (Build.VERSION.SDK_INT <= 28 && checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED) {
            descargaPendiente = new String[]{url, nombre};
            requestPermissions(new String[]{Manifest.permission.WRITE_EXTERNAL_STORAGE}, PERMISO_ESCRIBIR);
            return;
        }
        descargarYa(url, nombre);
    }

    private void descargarYa(String url, String nombre) {
        DownloadManager dm = (DownloadManager) getSystemService(Context.DOWNLOAD_SERVICE);
        if (dm == null) {
            toast("Este móvil no tiene gestor de descargas.");
            return;
        }
        try {
            DownloadManager.Request r = new DownloadManager.Request(Uri.parse(url))
                    .setTitle(nombre)
                    .setDescription("Desde tu PC")
                    .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
                    .setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, "PilotoPC/" + nombre);
            dm.enqueue(r);
            toast("Descargando «" + nombre + "» en Descargas › PilotoPC");
        } catch (RuntimeException e) {
            Log.w(App.LOG, "Descarga", e);
            toast("No se pudo descargar: " + e.getMessage());
        }
    }

    private void actualizar() {
        Buscador.Ruta r = c.ruta();
        String base;
        String galleta = "";
        if (pasarela.destino() != null) {
            base = pasarela.base();
            galleta = Pasarela.GALLETA + "=" + secreto;
        } else if (r != null) {
            base = r.base;
        } else {
            toast("Entra en tu PC para traer la versión nueva.");
            return;
        }
        toast("Trayendo la versión nueva del PC…");
        String b = base;
        String g = galleta;
        fondo.execute(() -> Actualizador.actualizar(this, b, g, error -> ui.post(() -> {
            if (error != null) toast(error);
        })));
    }

    private String leerPortapapeles() {
        try {
            ClipboardManager cb = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
            ClipData d = cb == null ? null : cb.getPrimaryClip();
            if (d == null || d.getItemCount() == 0) return "";
            CharSequence t = d.getItemAt(0).coerceToText(this);
            return t == null ? "" : t.toString();
        } catch (RuntimeException e) {
            Log.w(App.LOG, "Portapapeles", e);
            return "";
        }
    }

    private void copiar(String texto) {
        ClipboardManager cb = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
        if (cb == null) return;
        cb.setPrimaryClip(ClipData.newPlainText("PilotoPC", texto));
        if (Build.VERSION.SDK_INT < 33) toast("Copiado");       // Android 13+ ya lo enseña él
    }

    private void escuchar(String id) {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
            voz.escuchar(id);
            return;
        }
        if (vozPendiente != null) voz.sinPermiso(vozPendiente);
        vozPendiente = id;
        requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, PERMISO_MICRO);
    }

    // ------------------------------------------------------------------- el puente JS ----
    /** Lo que Android hace para Acciones (se llama desde el hilo del puente). */
    private final class Nativo implements Acciones.Nativo {
        @Override
        public void escanear(String id) {
            ui.post(() -> MainActivity.this.escanear(id));
        }

        @Override
        public void desbloquear() {
            ui.post(() -> pedirHuella(false));
        }

        @Override
        public void actualizar() {
            ui.post(MainActivity.this::actualizar);
        }

        @Override
        public void pantallaCompleta(boolean si, boolean horizontal) {
            ui.post(() -> ponerPantallaCompleta(si, horizontal));
        }

        @Override
        public void mantenerEncendida(boolean si) {
            ui.post(() -> pantallaEncendida(si));
        }

        @Override
        public String leerPortapapeles() {
            return MainActivity.this.leerPortapapeles();
        }

        @Override
        public void copiar(String texto) {
            ui.post(() -> MainActivity.this.copiar(texto));
        }

        @Override
        public void descargar(String url, String nombre) {
            ui.post(() -> MainActivity.this.descargar(url, nombre));
        }

        @Override
        public void escuchar(String id) {
            ui.post(() -> MainActivity.this.escuchar(id));
        }

        @Override
        public void pararEscucha() {
            ui.post(voz::parar);
        }

        @Override
        public void hablar(String texto) {
            ui.post(() -> voz.hablar(texto));
        }

        @Override
        public void callar() {
            ui.post(voz::callar);
        }

        @Override
        public boolean huella() {
            return Almacen.huella(MainActivity.this) && Huella.posible(MainActivity.this);
        }

        @Override
        public boolean huellaPosible() {
            return Huella.posible(MainActivity.this);
        }

        @Override
        public void ponerHuella(boolean si) {
            ui.post(() -> cambiarHuella(si));
        }

        @Override
        public boolean avisos() {
            return Almacen.avisos(MainActivity.this);
        }

        @Override
        public boolean avisosPermitidos() {
            return AvisosServicio.permitido(MainActivity.this);
        }

        @Override
        public void ponerAvisos(boolean si) {
            ui.post(() -> cambiarAvisos(si));
        }

        @Override
        public String version() {
            return App.version(MainActivity.this);
        }

        @Override
        public int versionCode() {
            return App.versionCode(MainActivity.this);
        }

        @Override
        public String espejoEstado() {
            return EspejoServicio.estado();
        }

        @Override
        public void espejoEmpezar() {
            ui.post(MainActivity.this::empezarEspejo);
        }

        @Override
        public void espejoParar() {
            ui.post(MainActivity.this::pararEspejo);
        }

        @Override
        public void espejoAccesibilidad() {
            ui.post(() -> abrirAjuste(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)));
        }

        @Override
        public void espejoInfoApp() {
            ui.post(() -> abrirAjuste(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                    Uri.parse("package:" + getPackageName()))));
        }
    }

    /**
     * window.PilotoApp. Cada método mira si la página a la vista puede usarlo (Acciones.permitido): el lanzador
     * (/_app/) vincula y elige PC; la interfaz del PC solo lo suyo. Fuera de la pasarela, nada.
     */
    final class PuenteWeb {
        private boolean puede(String metodo) {
            boolean ok = Acciones.permitido(metodo, ruta);
            if (!ok) Log.w(App.LOG, "Puente: «" + metodo + "» no está permitido en " + ruta);
            return ok;
        }

        // ---- lanzador
        @JavascriptInterface
        public String estado() {
            return puede("estado") ? acciones.estado() : null;
        }

        @JavascriptInterface
        public String version() {
            return puede("version") ? acciones.version() : null;
        }

        @JavascriptInterface
        public void vincular(String texto) {
            if (puede("vincular")) acciones.vincular(texto);
        }

        @JavascriptInterface
        public void escanear(String id) {
            if (puede("escanear")) acciones.escanear(id);
        }

        @JavascriptInterface
        public void buscarEnWifi() {
            if (puede("buscarEnWifi")) acciones.buscarEnWifi();
        }

        @JavascriptInterface
        public void vincularCodigo(String base, String codigo) {
            if (puede("vincularCodigo")) acciones.vincularCodigo(base, codigo);
        }

        @JavascriptInterface
        public void anadir() {
            if (puede("anadir")) acciones.anadir();
        }

        @JavascriptInterface
        public void conectar(String pc) {
            if (puede("conectar")) acciones.conectar(pc);
        }

        @JavascriptInterface
        public void reintentar() {
            if (puede("reintentar")) acciones.reintentar();
        }

        @JavascriptInterface
        public void encender(String pc) {
            if (puede("encender")) acciones.encender(pc);
        }

        @JavascriptInterface
        public void verLista() {
            if (puede("verLista")) acciones.verLista();
        }

        @JavascriptInterface
        public void olvidar(String pc) {
            if (puede("olvidar")) acciones.olvidar(pc);
        }

        @JavascriptInterface
        public void desbloquear() {
            if (puede("desbloquear")) acciones.desbloquear();
        }

        @JavascriptInterface
        public void actualizar() {
            if (puede("actualizar")) acciones.actualizar();
        }

        // ---- interfaz del PC
        @JavascriptInterface
        public String config() {
            return puede("config") ? acciones.config() : null;
        }

        @JavascriptInterface
        public void llaveRechazada() {
            if (puede("llaveRechazada")) acciones.llaveRechazada();
        }

        @JavascriptInterface
        public void cambiarPc() {
            if (puede("cambiarPc")) acciones.cambiarPc();
        }

        @JavascriptInterface
        public void olvidarEste() {
            if (puede("olvidarEste")) acciones.olvidarEste();
        }

        @JavascriptInterface
        public void pantallaCompleta(boolean si, boolean horizontal) {
            if (puede("pantallaCompleta")) acciones.pantallaCompleta(si, horizontal);
        }

        @JavascriptInterface
        public void mantenerEncendida(boolean si) {
            if (puede("mantenerEncendida")) acciones.mantenerEncendida(si);
        }

        @JavascriptInterface
        public String ajustesApp() {
            return puede("ajustesApp") ? acciones.ajustesApp() : null;
        }

        @JavascriptInterface
        public void cambiarAjusteApp(String clave, boolean valor) {
            if (puede("cambiarAjusteApp")) acciones.cambiarAjusteApp(clave, valor);
        }

        @JavascriptInterface
        public String leerPortapapeles() {
            return puede("leerPortapapeles") ? acciones.leerPortapapeles() : null;
        }

        @JavascriptInterface
        public void copiar(String texto) {
            if (puede("copiar")) acciones.copiar(texto);
        }

        @JavascriptInterface
        public void descargar(String url, String nombre) {
            if (puede("descargar")) acciones.descargar(url, nombre);
        }

        @JavascriptInterface
        public void escuchar(String id) {
            if (puede("escuchar")) acciones.escuchar(id);
        }

        @JavascriptInterface
        public void pararEscucha() {
            if (puede("pararEscucha")) acciones.pararEscucha();
        }

        @JavascriptInterface
        public void hablar(String texto) {
            if (puede("hablar")) acciones.hablar(texto);
        }

        @JavascriptInterface
        public void callar() {
            if (puede("callar")) acciones.callar();
        }

        // ---- manejar el móvil desde el PC
        @JavascriptInterface
        public String espejoEstado() {
            return puede("espejoEstado") ? acciones.espejoEstado() : null;
        }

        @JavascriptInterface
        public void espejoEmpezar() {
            if (puede("espejoEmpezar")) acciones.espejoEmpezar();
        }

        @JavascriptInterface
        public void espejoParar() {
            if (puede("espejoParar")) acciones.espejoParar();
        }

        @JavascriptInterface
        public void espejoAccesibilidad() {
            if (puede("espejoAccesibilidad")) acciones.espejoAccesibilidad();
        }

        @JavascriptInterface
        public void espejoInfoApp() {
            if (puede("espejoInfoApp")) acciones.espejoInfoApp();
        }
    }

    // ---------------------------------------------------------------------- utilidades ----
    private void js(String codigo) {
        if (web != null) web.evaluateJavascript(codigo, null);
    }

    private static String q(String s) {
        return JSONObject.quote(s == null ? "" : s);
    }

    private void toast(String t) {
        Toast.makeText(this, t, Toast.LENGTH_LONG).show();
    }

    private static String aleatorio() {
        byte[] b = new byte[24];
        new SecureRandom().nextBytes(b);
        StringBuilder s = new StringBuilder();
        for (byte x : b) s.append(String.format(Locale.ROOT, "%02x", x));
        return s.toString();
    }

    private void fatal(String texto) {
        TextView t = new TextView(this);
        t.setText(texto);
        t.setTextColor(Color.parseColor("#E8EAF0"));
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17);
        t.setGravity(Gravity.CENTER);
        int p = Math.round(28 * getResources().getDisplayMetrics().density);
        t.setPadding(p, p, p, p);
        raiz.addView(t, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    // Para las pruebas
    Controlador controlador() {
        return c;
    }

    Pasarela pasarela() {
        return pasarela;
    }

    WebView web() {
        return web;
    }

    String rutaActual() {
        return ruta;
    }

    PuenteWeb puente() {
        return new PuenteWeb();
    }
}
