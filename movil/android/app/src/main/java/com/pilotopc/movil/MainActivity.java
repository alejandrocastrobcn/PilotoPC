package com.pilotopc.movil;

import com.pilotopc.movil.nucleo.Descubridor;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.inputmethod.EditorInfo;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * PilotoPC para Android: encuentra tu PC en la WiFi y abre su panel de control.
 * Todo el panel vive en el PC (se actualiza con él); esta app solo lo encuentra, lo recuerda y lo muestra.
 */
public class MainActivity extends Activity {
    private static final int FONDO = Color.parseColor("#0f1115");
    private static final int PANEL = Color.parseColor("#181b22");
    private static final int BORDE = Color.parseColor("#262a34");
    private static final int TEXTO = Color.parseColor("#e7e9ee");
    private static final int SUAVE = Color.parseColor("#9aa1ae");
    private static final int ACENTO = Color.parseColor("#3b82f6");

    private final Handler ui = new Handler(Looper.getMainLooper());
    private final ExecutorService fondo = Executors.newCachedThreadPool();
    private SharedPreferences prefs;

    private WebView web;
    private ScrollView vistaBusqueda;
    private ProgressBar rueda;
    private TextView estado;
    private TextView detalle;
    private LinearLayout lista;
    private EditText direccion;

    private Descubridor.Pc pcActual;
    private int busqueda;                 // para descartar resultados de búsquedas antiguas
    private boolean reconectando;
    private boolean avisadoVersion;

    // ------------------------------------------------------------------ ciclo de vida ----

    @Override
    protected void onCreate(Bundle guardado) {
        super.onCreate(guardado);
        prefs = getSharedPreferences("pilotopc", MODE_PRIVATE);
        construirVistas();
        if (!abrirEnlace(getIntent())) {
            arrancar();
        }
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        abrirEnlace(intent);
    }

    @Override
    protected void onResume() {
        super.onResume();
        web.onResume();
        if (pcActual != null && web.getVisibility() == View.VISIBLE) {
            comprobarConexion();  // al volver a la app: ¿sigue el PC donde estaba?
        }
    }

    @Override
    protected void onPause() {
        web.onPause();
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        fondo.shutdownNow();
        web.destroy();
        super.onDestroy();
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (web.getVisibility() == View.VISIBLE && web.canGoBack()) {
            web.goBack();
        } else if (web.getVisibility() != View.VISIBLE && pcActual != null) {
            mostrarPanel();
        } else {
            super.onBackPressed();
        }
    }

    // ------------------------------------------------------------------------ flujo ----

    /** Al abrir: probar el último PC; si no está, buscar en la WiFi. */
    private void arrancar() {
        String host = prefs.getString("host", null);
        int puerto = prefs.getInt("puerto", Descubridor.PUERTO_WEB);
        if (host == null) {
            buscar(false);
            return;
        }
        mostrarBusqueda("Conectando con " + prefs.getString("nombre", host) + "…", "", true);
        final int id = ++busqueda;
        fondo.execute(() -> {
            Descubridor.Pc pc = Descubridor.hola(host, puerto, 1500);
            ui.post(() -> {
                if (id != busqueda) {
                    return;
                }
                if (pc != null) {
                    conectar(pc, null);
                } else {
                    buscar(true);
                }
            });
        });
    }

    /** Busca PilotoPC en la WiFi y se conecta solo si lo tiene claro. */
    private void buscar(boolean trasFallo) {
        String nombreGuardado = prefs.getString("nombre", null);
        mostrarBusqueda(trasFallo && nombreGuardado != null
                        ? "Buscando " + nombreGuardado + " en tu WiFi…"
                        : "Buscando tu PC en la WiFi…",
                "Asegúrate de que PilotoPC está abierto en el PC y que el interruptor de la pestaña «Móvil» está activado.",
                true);
        final int id = ++busqueda;
        final int puertoGuardado = prefs.getInt("puerto", Descubridor.PUERTO_WEB);
        fondo.execute(() -> {
            List<Descubridor.Pc> pcs = Descubridor.buscar(puertoGuardado);
            ui.post(() -> {
                if (id == busqueda) {
                    resultados(pcs, nombreGuardado);
                }
            });
        });
    }

    private void resultados(List<Descubridor.Pc> pcs, String nombreGuardado) {
        if (nombreGuardado != null) {
            for (Descubridor.Pc pc : pcs) {
                if (nombreGuardado.equals(pc.nombre)) {  // el mismo PC, quizá con otra IP
                    conectar(pc, null);
                    return;
                }
            }
        }
        Set<String> nombres = new LinkedHashSet<>();
        for (Descubridor.Pc pc : pcs) {
            nombres.add(pc.nombre);
        }
        if (nombres.size() == 1) {
            conectar(pcs.get(0), null);
            return;
        }
        if (pcs.isEmpty()) {
            mostrarBusqueda("No encuentro tu PC",
                    "• Abre PilotoPC en el PC y activa el interruptor de la pestaña «Móvil».\n"
                            + "• El móvil tiene que estar en la misma WiFi que el PC.\n"
                            + "• Si Windows preguntó por el Firewall, permite «Redes privadas».\n"
                            + "• O escribe abajo la dirección que aparece en la pestaña «Móvil».",
                    false);
            return;
        }
        mostrarBusqueda("Elige tu PC", "He encontrado varios PilotoPC en esta WiFi:", false);
        for (Descubridor.Pc pc : pcs) {
            Button b = boton(pc.nombre + "   ·   " + pc.host, false);
            b.setOnClickListener(v -> conectar(pc, null));
            lista.addView(b, anchoTotal());
        }
    }

    private void conectarManual() {
        String[] hp = Descubridor.separarDireccion(direccion.getText().toString());
        if (hp == null) {
            Toast.makeText(this, "Escribe la dirección como aparece en el PC, p. ej. 192.168.1.50:8765",
                    Toast.LENGTH_LONG).show();
            return;
        }
        String pin = Uri.parse(direccion.getText().toString().trim().startsWith("http")
                ? direccion.getText().toString().trim() : "http://x/").getQueryParameter("pin");
        String host = hp[0];
        int puerto = Integer.parseInt(hp[1]);
        mostrarBusqueda("Conectando con " + host + "…", "", true);
        final int id = ++busqueda;
        fondo.execute(() -> {
            Descubridor.Pc pc = Descubridor.hola(host, puerto, 3000);
            ui.post(() -> {
                if (id != busqueda) {
                    return;
                }
                if (pc != null) {
                    conectar(pc, pin);
                } else {
                    mostrarBusqueda("No hay respuesta en " + host + ":" + puerto,
                            "Revisa la dirección, que PilotoPC esté abierto y que el control desde el móvil esté activado.",
                            false);
                }
            });
        });
    }

    /** Abre un enlace http://IP:8765/?pin=… (por ejemplo, al escanear el QR del PC con la cámara). */
    private boolean abrirEnlace(Intent intent) {
        Uri u = intent == null ? null : intent.getData();
        if (u == null || u.getHost() == null || !"http".equalsIgnoreCase(u.getScheme())) {
            return false;
        }
        int puerto = u.getPort() > 0 ? u.getPort() : Descubridor.PUERTO_WEB;
        String pin = u.getQueryParameter("pin");
        String host = u.getHost();
        mostrarBusqueda("Conectando con " + host + "…", "", true);
        final int id = ++busqueda;
        fondo.execute(() -> {
            Descubridor.Pc pc = Descubridor.hola(host, puerto, 3000);
            ui.post(() -> {
                if (id != busqueda) {
                    return;
                }
                if (pc != null) {
                    conectar(pc, pin);
                } else {
                    buscar(false);
                }
            });
        });
        return true;
    }

    private void conectar(Descubridor.Pc pc, String pin) {
        ++busqueda;
        boolean mismoPc = pcActual != null && pcActual.clave().equals(pc.clave());
        pcActual = pc;
        prefs.edit().putString("host", pc.host).putInt("puerto", pc.puerto).putString("nombre", pc.nombre).apply();
        String url = pc.url();
        if (pin != null && !pin.isEmpty()) {
            url += "?pin=" + Uri.encode(pin);
        }
        mostrarPanel();
        if (!mismoPc || pin != null || web.getUrl() == null) {
            web.loadUrl(url);
        }
        avisarVersionNueva(pc);
    }

    /** El panel avisa de que lleva un rato sin respuesta (o volvemos a la app): ¿ha cambiado el PC de IP? */
    private void comprobarConexion() {
        if (reconectando || pcActual == null) {
            return;
        }
        reconectando = true;
        final Descubridor.Pc antes = pcActual;
        fondo.execute(() -> {
            Descubridor.Pc pc = Descubridor.hola(antes.host, antes.puerto, 2000);
            if (pc != null) {
                ui.post(() -> reconectando = false);
                return;
            }
            List<Descubridor.Pc> pcs = Descubridor.buscar(antes.puerto);
            ui.post(() -> {
                reconectando = false;
                for (Descubridor.Pc otro : pcs) {
                    if (otro.nombre.equals(antes.nombre) && !otro.clave().equals(antes.clave())) {
                        Toast.makeText(this, antes.nombre + " ha cambiado de dirección: reconectando", Toast.LENGTH_SHORT).show();
                        conectar(otro, null);
                        return;
                    }
                }
                // sigue sin aparecer: el panel muestra «sin conexión» y reintenta solo
            });
        });
    }

    private void cambiarDePc() {
        prefs.edit().remove("host").remove("nombre").apply();
        pcActual = null;
        web.loadUrl("about:blank");
        web.clearHistory();
        buscar(false);
    }

    private void avisarVersionNueva(Descubridor.Pc pc) {
        if (avisadoVersion || pc.apkVersion <= versionCode()) {
            return;
        }
        avisadoVersion = true;
        new AlertDialog.Builder(this)
                .setTitle("Nueva versión de la app")
                .setMessage("Tu PC tiene la versión " + (pc.apkNombre.isEmpty() ? String.valueOf(pc.apkVersion) : pc.apkNombre)
                        + " de la app PilotoPC (tienes la " + versionNombre() + ").\n\n"
                        + "Pulsa «Descargar» y después abre el archivo para instalarla. No perderás nada.")
                .setPositiveButton("Descargar", (d, w) -> abrirFuera(Uri.parse(pc.url() + "app.apk")))
                .setNegativeButton("Ahora no", null)
                .show();
    }

    // ------------------------------------------------------------------------ vistas ----

    @SuppressLint("SetJavaScriptEnabled")
    private void construirVistas() {
        FrameLayout raiz = new FrameLayout(this);
        raiz.setBackgroundColor(FONDO);
        raiz.setFitsSystemWindows(true);

        web = new WebView(this);
        web.setBackgroundColor(FONDO);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setUserAgentString(s.getUserAgentString() + " PilotoPCApp/" + versionNombre());
        web.addJavascriptInterface(new Puente(), "PilotoApp");
        web.setWebViewClient(new Cliente());
        web.setDownloadListener((url, agente, disposicion, tipo, largo) -> abrirFuera(Uri.parse(url)));
        web.setVisibility(View.GONE);
        raiz.addView(web, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        vistaBusqueda = new ScrollView(this);
        vistaBusqueda.setFillViewport(true);
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setGravity(Gravity.CENTER_HORIZONTAL);
        col.setPadding(dp(24), dp(48), dp(24), dp(24));
        vistaBusqueda.addView(col);

        ImageView logo = new ImageView(this);
        logo.setImageResource(R.mipmap.ic_launcher);
        logo.setContentDescription("PilotoPC");
        col.addView(logo, new LinearLayout.LayoutParams(dp(84), dp(84)));

        TextView titulo = texto("PilotoPC", 26, TEXTO);
        titulo.setTypeface(Typeface.DEFAULT_BOLD);
        titulo.setPadding(0, dp(8), 0, dp(20));
        col.addView(titulo);

        rueda = new ProgressBar(this);
        col.addView(rueda, new LinearLayout.LayoutParams(dp(40), dp(40)));

        estado = texto("", 18, TEXTO);
        estado.setTypeface(Typeface.DEFAULT_BOLD);
        estado.setGravity(Gravity.CENTER);
        estado.setPadding(0, dp(14), 0, dp(6));
        col.addView(estado, anchoTotal());

        detalle = texto("", 14, SUAVE);
        detalle.setLineSpacing(0, 1.2f);
        col.addView(detalle, anchoTotal());

        lista = new LinearLayout(this);
        lista.setOrientation(LinearLayout.VERTICAL);
        lista.setPadding(0, dp(12), 0, 0);
        col.addView(lista, anchoTotal());

        Button otraVez = boton("Buscar otra vez", true);
        otraVez.setOnClickListener(v -> buscar(false));
        LinearLayout.LayoutParams lp = anchoTotal();
        lp.topMargin = dp(16);
        col.addView(otraVez, lp);

        TextView ayuda = texto("¿No aparece? Escribe la dirección que sale en la pestaña «Móvil» del PC:", 13, SUAVE);
        ayuda.setPadding(0, dp(28), 0, dp(6));
        col.addView(ayuda, anchoTotal());

        direccion = new EditText(this);
        direccion.setHint("192.168.1.50:8765");
        direccion.setHintTextColor(Color.parseColor("#5c6370"));
        direccion.setTextColor(TEXTO);
        direccion.setSingleLine(true);
        direccion.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        direccion.setImeOptions(EditorInfo.IME_ACTION_GO);
        direccion.setBackground(fondoRedondeado(Color.parseColor("#10131a"), BORDE));
        direccion.setPadding(dp(14), dp(12), dp(14), dp(12));
        direccion.setOnEditorActionListener((v, accion, ev) -> {
            if (accion == EditorInfo.IME_ACTION_GO
                    || (ev != null && ev.getKeyCode() == KeyEvent.KEYCODE_ENTER && ev.getAction() == KeyEvent.ACTION_UP)) {
                conectarManual();
                return true;
            }
            return false;
        });
        col.addView(direccion, anchoTotal());

        Button conectar = boton("Conectar", false);
        conectar.setOnClickListener(v -> conectarManual());
        LinearLayout.LayoutParams lp2 = anchoTotal();
        lp2.topMargin = dp(8);
        col.addView(conectar, lp2);

        TextView version = texto("App " + versionNombre(), 12, Color.parseColor("#5c6370"));
        version.setPadding(0, dp(24), 0, 0);
        col.addView(version);

        raiz.addView(vistaBusqueda, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        setContentView(raiz);
    }

    private void mostrarBusqueda(String titulo, String texto, boolean buscando) {
        web.setVisibility(View.GONE);
        vistaBusqueda.setVisibility(View.VISIBLE);
        rueda.setVisibility(buscando ? View.VISIBLE : View.GONE);
        estado.setText(titulo);
        detalle.setText(texto);
        detalle.setVisibility(texto.isEmpty() ? View.GONE : View.VISIBLE);
        lista.removeAllViews();
    }

    private void mostrarPanel() {
        vistaBusqueda.setVisibility(View.GONE);
        web.setVisibility(View.VISIBLE);
    }

    private TextView texto(String t, int sp, int color) {
        TextView v = new TextView(this);
        v.setText(t);
        v.setTextColor(color);
        v.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        v.setGravity(Gravity.CENTER_HORIZONTAL);
        return v;
    }

    private Button boton(String t, boolean secundario) {
        Button b = new Button(this);
        b.setText(t);
        b.setAllCaps(false);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        b.setTextColor(secundario ? TEXTO : Color.WHITE);
        b.setBackground(fondoRedondeado(secundario ? PANEL : ACENTO, secundario ? BORDE : ACENTO));
        b.setPadding(dp(16), dp(12), dp(16), dp(12));
        b.setStateListAnimator(null);
        return b;
    }

    private GradientDrawable fondoRedondeado(int color, int borde) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(color);
        g.setCornerRadius(dp(12));
        g.setStroke(dp(1), borde);
        return g;
    }

    private LinearLayout.LayoutParams anchoTotal() {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(6);
        return lp;
    }

    private int dp(int v) {
        return Math.round(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics()));
    }

    // ---------------------------------------------------------------------- utilidades ----

    private void abrirFuera(Uri u) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, u));
        } catch (ActivityNotFoundException e) {
            Toast.makeText(this, "No hay ningún navegador para abrir " + u, Toast.LENGTH_LONG).show();
        }
    }

    private PackageInfo paquete() {
        try {
            return getPackageManager().getPackageInfo(getPackageName(), 0);
        } catch (PackageManager.NameNotFoundException e) {
            return null;
        }
    }

    @SuppressWarnings("deprecation")
    private int versionCode() {
        PackageInfo p = paquete();
        if (p == null) {
            return 0;
        }
        return Build.VERSION.SDK_INT >= 28 ? (int) p.getLongVersionCode() : p.versionCode;
    }

    private String versionNombre() {
        PackageInfo p = paquete();
        return p == null || p.versionName == null ? "?" : p.versionName;
    }

    private boolean esDelPc(Uri u) {
        return pcActual != null && u != null && pcActual.host.equalsIgnoreCase(u.getHost())
                && (u.getPort() > 0 ? u.getPort() : 80) == pcActual.puerto;
    }

    /** Lo que el panel web puede pedir a la app (solo se carga el panel de tu PC). */
    private final class Puente {
        @JavascriptInterface
        public void cambiarPC() {
            ui.post(MainActivity.this::cambiarDePc);
        }

        @JavascriptInterface
        public void sinConexion() {
            ui.post(MainActivity.this::comprobarConexion);
        }

        @JavascriptInterface
        public String version() {
            return versionNombre();
        }
    }

    private final class Cliente extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView vista, WebResourceRequest peticion) {
            Uri u = peticion.getUrl();
            if (esDelPc(u) && !u.getPath().endsWith(".apk")) {
                return false;
            }
            abrirFuera(u);  // enlaces de fuera y descargas: en el navegador
            return true;
        }

        @Override
        public void onReceivedError(WebView vista, WebResourceRequest peticion, WebResourceError error) {
            if (!peticion.isForMainFrame() || pcActual == null) {
                return;
            }
            vista.loadUrl("about:blank");
            String nombre = pcActual.nombre;
            pcActual = null;
            mostrarBusqueda("Se perdió la conexión con " + nombre, "", true);
            ui.postDelayed(() -> buscar(true), 600);
        }
    }
}
