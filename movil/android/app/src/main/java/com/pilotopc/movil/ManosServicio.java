package com.pilotopc.movil;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.GestureDescription;
import android.annotation.SuppressLint;
import android.annotation.TargetApi;
import android.content.Context;
import android.content.Intent;
import android.graphics.Path;
import android.hardware.display.DisplayManager;
import android.media.AudioManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.util.DisplayMetrics;
import android.view.Display;
import android.view.View;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;

import org.json.JSONObject;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;

/**
 * Las «manos» de PilotoPC: con el servicio de accesibilidad activado (Ajustes › Accesibilidad › PilotoPC), lo que se
 * hace con el ratón y el teclado del PC se convierte en toques, deslizamientos y texto en el móvil.
 *
 * <p>Solo actúa mientras el móvil está compartiendo su pantalla con el PC (lo decide su dueño cada vez, y Android
 * lo enseña). No lee ni guarda nada de lo que hay en pantalla: solo busca el campo de texto activo para escribir.
 */
public class ManosServicio extends AccessibilityService {

    static volatile ManosServicio activo;

    private final Handler ui = new Handler(Looper.getMainLooper());
    private Dedo dedo;
    private boolean ruedaEnCurso;
    private float ruedaPendiente;
    private float ruedaX;
    private float ruedaY;
    /** Lo escrito desde el PC en un campo de contraseña (Android no deja leerlo). */
    private AccessibilityNodeInfo campoClave;
    private final StringBuilder clave = new StringBuilder();

    @Override
    protected void onServiceConnected() {
        super.onServiceConnected();
        dedo = Build.VERSION.SDK_INT >= 26 ? new DedoContinuo() : new DedoDeUnaVez();
        activo = this;
        EspejoServicio.avisarCambio();
    }

    @Override
    public boolean onUnbind(Intent intent) {
        if (activo == this) activo = null;
        EspejoServicio.avisarCambio();
        return super.onUnbind(intent);
    }

    @Override
    public void onDestroy() {
        if (activo == this) activo = null;
        EspejoServicio.avisarCambio();
        super.onDestroy();
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent e) {
        // no hace falta: solo se actúa cuando lo pide el PC
    }

    @Override
    public void onInterrupt() {
        // nada
    }

    // ------------------------------------------------------------------ desde el PC ----
    /** Lo llama el espejo (hilo «espejo-dedos»). Devuelve un aviso para el PC o null. */
    String hacer(JSONObject o) {
        String t = o.optString("t");
        switch (t) {
            case "toque": {
                float[] p = punto(o);
                String a = o.optString("a");
                ui.post(() -> {
                    if (dedo == null) return;
                    switch (a) {
                        case "abajo":
                            dedo.abajo(p[0], p[1]);
                            break;
                        case "mover":
                            dedo.mover(p[0], p[1]);
                            break;
                        case "arriba":
                            dedo.arriba(p[0], p[1]);
                            break;
                        default:
                            dedo.cancelar();
                    }
                });
                return null;
            }
            case "rueda": {
                float[] p = punto(o);
                float dy = (float) o.optDouble("dy", 0);
                ui.post(() -> rueda(p[0], p[1], dy));
                return null;
            }
            case "zoom": {
                float[] p = punto(o);
                float f = (float) Math.max(0.3, Math.min(3, o.optDouble("factor", 1)));
                ui.post(() -> zoom(p[0], p[1], f));
                return null;
            }
            case "texto":
                return escribir(o.optString("texto"));
            case "tecla":
                return tecla(o.optString("k"));
            case "boton":
                return boton(o.optString("b"));
            default:
                return null;
        }
    }

    /** Medidas reales de la pantalla ahora (cambian al girar el móvil). */
    @SuppressWarnings("deprecation")
    private DisplayMetrics medidas() {
        DisplayMetrics m = new DisplayMetrics();
        DisplayManager dm = (DisplayManager) getSystemService(Context.DISPLAY_SERVICE);
        Display d = dm == null ? null : dm.getDisplay(Display.DEFAULT_DISPLAY);
        if (d != null) d.getRealMetrics(m);
        else m.setTo(getResources().getDisplayMetrics());
        return m;
    }

    private float[] punto(JSONObject o) {
        DisplayMetrics m = medidas();
        float x = (float) Math.max(0, Math.min(1, o.optDouble("x", 0.5)));
        float y = (float) Math.max(0, Math.min(1, o.optDouble("y", 0.5)));
        return new float[]{Math.min(m.widthPixels - 1, x * m.widthPixels), Math.min(m.heightPixels - 1, y * m.heightPixels)};
    }

    // ------------------------------------------------------------------- un dedo ----
    private abstract static class Dedo {
        abstract void abajo(float x, float y);

        abstract void mover(float x, float y);

        abstract void arriba(float x, float y);

        abstract void cancelar();
    }

    private boolean despachar(GestureDescription g, GestureResultCallback cb) {
        try {
            return dispatchGesture(g, cb, ui);
        } catch (RuntimeException e) {
            return false;
        }
    }

    /**
     * Android 8+: el dedo baja, se mueve y sube en tiempo real (trazos encadenados con «continueStroke»), así se
     * puede arrastrar, mantener pulsado o mover un icono como con el dedo de verdad.
     *
     * <p>Android solo hace un gesto a la vez (uno nuevo corta el que está en marcha), así que lo que llega del PC
     * espera en una cola: cada trozo sale cuando acaba el anterior y los movimientos que se juntan van en uno.
     * Así dos clics muy seguidos son dos toques enteros y el segundo no corta el «soltar» del primero.
     */
    @TargetApi(26)
    @SuppressLint("UseRequiresApi") // privada y solo se crea con SDK_INT >= 26 (ver onServiceConnected)
    private final class DedoContinuo extends Dedo {
        private static final int ABAJO = 0;
        private static final int MOVER = 1;
        private static final int ARRIBA = 2;
        private final ArrayDeque<float[]> cola = new ArrayDeque<>();     // {tipo, x, y}
        /** El trazo con el dedo puesto (null = dedo levantado). */
        private GestureDescription.StrokeDescription trazo;
        /** El trozo que Android está haciendo ahora (null = libre). */
        private GestureDescription actual;
        private float ux;
        private float uy;
        private long tUltimo;

        private final GestureResultCallback alAcabar = new GestureResultCallback() {
            @Override
            public void onCompleted(GestureDescription g) {
                if (g != actual) return;            // de un gesto ya sustituido
                actual = null;
                procesar();
            }

            @Override
            public void onCancelled(GestureDescription g) {
                if (g != actual) return;
                actual = null;
                trazo = null;                       // la persona tocó la pantalla o Android lo cortó: dedo fuera
                while (!cola.isEmpty() && cola.peekFirst()[0] != ABAJO) cola.pollFirst();
                procesar();
            }
        };

        @Override
        void abajo(float x, float y) {
            poner(ABAJO, x, y);
        }

        @Override
        void mover(float x, float y) {
            poner(MOVER, x, y);
        }

        @Override
        void arriba(float x, float y) {
            poner(ARRIBA, x, y);
        }

        @Override
        void cancelar() {
            float[] ultimo = cola.peekLast();
            poner(ARRIBA, ultimo != null ? ultimo[1] : ux, ultimo != null ? ultimo[2] : uy);
        }

        private void poner(int tipo, float x, float y) {
            if (cola.size() > 600) cola.pollFirst();       // nunca debería: el PC manda ~60 por segundo
            cola.add(new float[]{tipo, x, y});
            procesar();
        }

        private boolean mandar(GestureDescription.StrokeDescription s) {
            GestureDescription g = new GestureDescription.Builder().addStroke(s).build();
            actual = g;
            if (despachar(g, alAcabar)) return true;
            actual = null;
            return false;
        }

        private void procesar() {
            while (actual == null && !cola.isEmpty()) {
                float[] e = cola.peekFirst();
                long ahora = System.currentTimeMillis();
                if (e[0] == ABAJO) {
                    if (trazo != null) {
                        // no llegó el «arriba» del toque anterior: soltarlo antes de empezar otro
                        cola.addFirst(new float[]{ARRIBA, ux, uy});
                        continue;
                    }
                    cola.pollFirst();
                    Path p = new Path();
                    p.moveTo(e[1], e[2]);
                    ux = e[1];
                    uy = e[2];
                    tUltimo = ahora;
                    trazo = new GestureDescription.StrokeDescription(p, 0, 1, true);
                    if (!mandar(trazo)) trazo = null;
                    continue;
                }
                if (trazo == null) {                // mover o soltar sin dedo puesto: nada
                    cola.pollFirst();
                    continue;
                }
                // los movimientos seguidos (y el «arriba», si viene) van en un solo trozo
                Path p = new Path();
                p.moveTo(ux, uy);
                boolean soltar = false;
                while (!cola.isEmpty() && cola.peekFirst()[0] != ABAJO) {
                    float[] q = cola.pollFirst();
                    p.lineTo(q[1], q[2]);
                    ux = q[1];
                    uy = q[2];
                    if (q[0] == ARRIBA) {
                        soltar = true;
                        break;
                    }
                }
                long dur = Math.max(8, Math.min(120, ahora - tUltimo));
                tUltimo = ahora;
                GestureDescription.StrokeDescription s;
                try {
                    s = trazo.continueStroke(p, 0, dur, !soltar);
                } catch (RuntimeException ex) {
                    trazo = null;
                    continue;
                }
                trazo = soltar ? null : s;
                if (!mandar(s)) trazo = null;
            }
        }
    }

    /** Android 7: sin trazos encadenados; el gesto entero se hace al soltar (tocar, deslizar, mantener). */
    private final class DedoDeUnaVez extends Dedo {
        private final List<float[]> puntos = new ArrayList<>();
        private long t0;
        private boolean abajo;

        @Override
        void abajo(float x, float y) {
            puntos.clear();
            puntos.add(new float[]{x, y});
            t0 = System.currentTimeMillis();
            abajo = true;
        }

        @Override
        void mover(float x, float y) {
            if (abajo && puntos.size() < 400) puntos.add(new float[]{x, y});
        }

        @Override
        void arriba(float x, float y) {
            if (!abajo) return;
            abajo = false;
            puntos.add(new float[]{x, y});
            Path p = new Path();
            p.moveTo(puntos.get(0)[0], puntos.get(0)[1]);
            for (int i = 1; i < puntos.size(); i++) p.lineTo(puntos.get(i)[0], puntos.get(i)[1]);
            long dur = Math.max(40, Math.min(GestureDescription.getMaxGestureDuration() - 1, System.currentTimeMillis() - t0));
            despachar(new GestureDescription.Builder().addStroke(new GestureDescription.StrokeDescription(p, 0, dur)).build(), null);
        }

        @Override
        void cancelar() {
            abajo = false;
            puntos.clear();
        }
    }

    // ------------------------------------------------------------ rueda y zoom ----
    /** La rueda del ratón: un deslizamiento suave (lejos de los bordes, que son gestos del sistema). */
    private void rueda(float x, float y, float dy) {
        ruedaPendiente += dy;
        ruedaX = x;
        ruedaY = y;
        if (!ruedaEnCurso) soltarRueda();
    }

    private void soltarRueda() {
        float pasos = ruedaPendiente;
        ruedaPendiente = 0;
        if (Math.abs(pasos) < 0.01f) return;
        DisplayMetrics m = medidas();
        float alto = m.heightPixels;
        float ancho = m.widthPixels;
        float dist = Math.max(-0.55f, Math.min(0.55f, pasos * 0.12f)) * alto;   // rueda hacia abajo = dedo hacia arriba
        float x = Math.max(ancho * 0.08f, Math.min(ancho * 0.92f, ruedaX));
        float y0 = Math.max(alto * 0.18f, Math.min(alto * 0.82f, ruedaY));
        float y1 = y0 - dist;
        if (y1 < alto * 0.15f) {
            y0 += alto * 0.15f - y1;
            y1 = alto * 0.15f;
        } else if (y1 > alto * 0.85f) {
            y0 -= y1 - alto * 0.85f;
            y1 = alto * 0.85f;
        }
        y0 = Math.max(alto * 0.12f, Math.min(alto * 0.88f, y0));
        Path p = new Path();
        p.moveTo(x, y0);
        p.lineTo(x, y1);
        ruedaEnCurso = despachar(new GestureDescription.Builder()
                .addStroke(new GestureDescription.StrokeDescription(p, 0, 260)).build(), new GestureResultCallback() {
            @Override
            public void onCompleted(GestureDescription g) {
                ruedaEnCurso = false;
                soltarRueda();
            }

            @Override
            public void onCancelled(GestureDescription g) {
                ruedaEnCurso = false;
                ruedaPendiente = 0;
            }
        });
    }

    /** Ctrl + rueda: pellizcar con dos dedos (acercar si factor > 1). */
    private void zoom(float x, float y, float factor) {
        DisplayMetrics m = medidas();
        float base = Math.min(m.widthPixels, m.heightPixels) * (factor >= 1 ? 0.08f : 0.25f);
        float fin = Math.max(20, Math.min(Math.min(m.widthPixels, m.heightPixels) * 0.45f, base * factor * (factor >= 1 ? 2.5f : 0.4f)));
        float cx = Math.max(fin + 4, Math.min(m.widthPixels - fin - 4, x));
        float cy = Math.max(fin + 4, Math.min(m.heightPixels - fin - 4, y));
        Path a = new Path();
        a.moveTo(cx - base, cy);
        a.lineTo(cx - fin, cy);
        Path b = new Path();
        b.moveTo(cx + base, cy);
        b.lineTo(cx + fin, cy);
        despachar(new GestureDescription.Builder()
                .addStroke(new GestureDescription.StrokeDescription(a, 0, 300))
                .addStroke(new GestureDescription.StrokeDescription(b, 0, 300)).build(), null);
    }

    // -------------------------------------------------------------- texto ----
    private AccessibilityNodeInfo campo() {
        AccessibilityNodeInfo n = null;
        try {
            n = findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
            if (n == null) {
                AccessibilityNodeInfo raiz = getRootInActiveWindow();
                if (raiz != null) n = raiz.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
            }
        } catch (RuntimeException e) {
            return null;
        }
        return n != null && n.isEditable() ? n : null;
    }

    private CharSequence textoDe(AccessibilityNodeInfo n) {
        if (Build.VERSION.SDK_INT >= 26 && n.isShowingHintText()) return "";
        CharSequence t = n.getText();
        if (t == null) t = "";
        if (n.isPassword()) {
            if (campoClave != null && campoClave.equals(n) && t.length() == clave.length()) return clave.toString();
            clave.setLength(0);
            campoClave = n;
            if (t.length() > 0) {
                // no se puede leer lo que había: se empieza de cero (como si se borrara)
                return "";
            }
        }
        return t;
    }

    private static int[] seleccion(AccessibilityNodeInfo n, int largo) {
        int s = n.getTextSelectionStart();
        int e = n.getTextSelectionEnd();
        if (s < 0 || e < 0 || s > largo || e > largo) {
            s = largo;
            e = largo;
        }
        return new int[]{Math.min(s, e), Math.max(s, e)};
    }

    private boolean poner(AccessibilityNodeInfo n, String texto, int cursor) {
        Bundle b = new Bundle();
        b.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, texto);
        boolean ok = n.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, b);
        if (!ok) return false;
        if (n.isPassword()) {
            clave.setLength(0);
            clave.append(texto);
            campoClave = n;
        }
        mover(n, cursor, cursor);
        return true;
    }

    private static void mover(AccessibilityNodeInfo n, int desde, int hasta) {
        Bundle s = new Bundle();
        s.putInt(AccessibilityNodeInfo.ACTION_ARGUMENT_SELECTION_START_INT, desde);
        s.putInt(AccessibilityNodeInfo.ACTION_ARGUMENT_SELECTION_END_INT, hasta);
        n.performAction(AccessibilityNodeInfo.ACTION_SET_SELECTION, s);
    }

    private static final String SIN_CAMPO = "Toca primero un campo de texto en el móvil para escribir.";

    private String escribir(String t) {
        if (t == null || t.isEmpty()) return null;
        if (t.length() > 20000) t = t.substring(0, 20000);
        AccessibilityNodeInfo n = campo();
        if (n == null) return SIN_CAMPO;
        if (t.equals("\n")) return tecla("intro");
        CharSequence actual = textoDe(n);
        int[] sel = seleccion(n, actual.length());
        String nuevo = actual.subSequence(0, sel[0]) + t + actual.subSequence(sel[1], actual.length());
        return poner(n, nuevo, sel[0] + t.length()) ? null : "Ese campo no deja escribir desde fuera.";
    }

    private String tecla(String k) {
        switch (k) {
            case "esc":
                return boton("atras");
            case "copiar":
            case "cortar":
            case "pegar": {
                AccessibilityNodeInfo n = campo();
                if (n == null) return k.equals("pegar") ? SIN_CAMPO : null;
                int accion = k.equals("copiar") ? AccessibilityNodeInfo.ACTION_COPY
                        : k.equals("cortar") ? AccessibilityNodeInfo.ACTION_CUT : AccessibilityNodeInfo.ACTION_PASTE;
                n.performAction(accion);
                return null;
            }
            default:
                break;
        }
        AccessibilityNodeInfo n = campo();
        if (n == null) return k.equals("intro") || k.equals("borrar") || k.equals("suprimir") ? SIN_CAMPO : null;
        CharSequence t = textoDe(n);
        int largo = t.length();
        int[] sel = seleccion(n, largo);
        switch (k) {
            case "borrar":
                if (sel[0] != sel[1]) {
                    poner(n, "" + t.subSequence(0, sel[0]) + t.subSequence(sel[1], largo), sel[0]);
                    return null;
                }
                if (sel[0] == 0) return null;
                int antes = Character.offsetByCodePoints(t, sel[0], -1);
                poner(n, "" + t.subSequence(0, antes) + t.subSequence(sel[0], largo), antes);
                return null;
            case "suprimir":
                if (sel[0] != sel[1]) {
                    poner(n, "" + t.subSequence(0, sel[0]) + t.subSequence(sel[1], largo), sel[0]);
                    return null;
                }
                if (sel[1] >= largo) return null;
                int despues = Character.offsetByCodePoints(t, sel[1], 1);
                poner(n, "" + t.subSequence(0, sel[0]) + t.subSequence(despues, largo), sel[0]);
                return null;
            case "izquierda":
                if (sel[0] != sel[1]) mover(n, sel[0], sel[0]);
                else if (sel[0] > 0) {
                    int i = Character.offsetByCodePoints(t, sel[0], -1);
                    mover(n, i, i);
                }
                return null;
            case "derecha":
                if (sel[0] != sel[1]) mover(n, sel[1], sel[1]);
                else if (sel[1] < largo) {
                    int i = Character.offsetByCodePoints(t, sel[1], 1);
                    mover(n, i, i);
                }
                return null;
            case "inicio_linea":
                mover(n, 0, 0);
                return null;
            case "fin_linea":
                mover(n, largo, largo);
                return null;
            case "todo":
                mover(n, 0, largo);
                return null;
            case "intro":
                if (Build.VERSION.SDK_INT >= 30) {
                    for (AccessibilityNodeInfo.AccessibilityAction a : n.getActionList()) {
                        if (a.getId() == android.R.id.accessibilityActionImeEnter) {
                            n.performAction(android.R.id.accessibilityActionImeEnter);
                            return null;
                        }
                    }
                }
                if (n.isMultiLine()) {
                    poner(n, "" + t.subSequence(0, sel[0]) + "\n" + t.subSequence(sel[1], largo), sel[0] + 1);
                    return null;
                }
                return Build.VERSION.SDK_INT >= 30 ? null : "En este móvil (Android 10 o anterior) «Intro» solo funciona en campos de varias líneas: toca el botón de buscar o enviar.";
            case "tab": {
                AccessibilityNodeInfo sig = n.focusSearch(View.FOCUS_FORWARD);
                if (sig != null) sig.performAction(AccessibilityNodeInfo.ACTION_FOCUS);
                return null;
            }
            default:
                return null;
        }
    }

    // ------------------------------------------------------------- botones ----
    String boton(String b) {
        switch (b) {
            case "atras":
                return global(GLOBAL_ACTION_BACK);
            case "inicio":
                return global(GLOBAL_ACTION_HOME);
            case "recientes":
                return global(GLOBAL_ACTION_RECENTS);
            case "notificaciones":
                return global(GLOBAL_ACTION_NOTIFICATIONS);
            case "ajustes":
                return global(GLOBAL_ACTION_QUICK_SETTINGS);
            case "apagar":
                return global(GLOBAL_ACTION_POWER_DIALOG);
            case "bloquear":
                return Build.VERSION.SDK_INT >= 28 ? global(GLOBAL_ACTION_LOCK_SCREEN) : "Bloquear desde el PC necesita Android 9 o más nuevo.";
            case "captura":
                return Build.VERSION.SDK_INT >= 28 ? global(GLOBAL_ACTION_TAKE_SCREENSHOT) : "Las capturas desde el PC necesitan Android 9 o más nuevo.";
            default:
                return sinManos(this, b);
        }
    }

    private String global(int accion) {
        return performGlobalAction(accion) ? null : "El móvil no dejó hacerlo.";
    }

    /** Lo que se puede hacer aunque la accesibilidad esté apagada: el volumen y encender la pantalla. */
    @SuppressWarnings("deprecation")
    static String sinManos(Context c, String b) {
        AudioManager am = (AudioManager) c.getSystemService(Context.AUDIO_SERVICE);
        switch (b) {
            case "subir_volumen":
                if (am != null) am.adjustSuggestedStreamVolume(AudioManager.ADJUST_RAISE, AudioManager.USE_DEFAULT_STREAM_TYPE, AudioManager.FLAG_SHOW_UI);
                return null;
            case "bajar_volumen":
                if (am != null) am.adjustSuggestedStreamVolume(AudioManager.ADJUST_LOWER, AudioManager.USE_DEFAULT_STREAM_TYPE, AudioManager.FLAG_SHOW_UI);
                return null;
            case "silencio":
                if (am != null) am.adjustSuggestedStreamVolume(AudioManager.ADJUST_TOGGLE_MUTE, AudioManager.USE_DEFAULT_STREAM_TYPE, AudioManager.FLAG_SHOW_UI);
                return null;
            case "despertar": {
                PowerManager pm = (PowerManager) c.getSystemService(Context.POWER_SERVICE);
                if (pm == null) return null;
                PowerManager.WakeLock w = pm.newWakeLock(PowerManager.SCREEN_BRIGHT_WAKE_LOCK | PowerManager.ACQUIRE_CAUSES_WAKEUP
                        | PowerManager.ON_AFTER_RELEASE, "PilotoPC:despertar");
                w.acquire(3000);
                return null;
            }
            default:
                return null;
        }
    }
}
