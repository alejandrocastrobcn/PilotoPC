package com.pilotopc.movil;

import android.app.Notification;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.media.Image;
import android.media.ImageReader;
import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaCodecList;
import android.media.MediaFormat;
import android.media.projection.MediaProjection;
import android.media.projection.MediaProjectionManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.os.PowerManager;
import android.provider.Settings;
import android.util.DisplayMetrics;
import android.util.Log;
import android.view.Display;
import android.view.Surface;

import com.pilotopc.movil.nucleo.Buscador;
import com.pilotopc.movil.nucleo.Espejo;
import com.pilotopc.movil.nucleo.PcGuardado;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.util.Locale;

/**
 * «Manejar el móvil desde el PC»: comparte la pantalla con el PC y recibe lo que se hace allí con el ratón y el
 * teclado (eso lo hacen las «manos», {@link ManosServicio}).
 *
 * <p>Empieza cuando la persona acepta en el móvil «compartir la pantalla» (Android lo pregunta cada vez y enseña
 * un aviso mientras dura) y termina con «Dejar de compartir» (notificación, la app o el PC). Si nadie mira en el
 * PC, no captura nada: solo espera conectado. El vídeo es H.264 (el codificador del móvil) o, si el PC no lo sabe
 * mostrar, imágenes JPEG. El ritmo lo marca el PC: cada imagen pintada se confirma.
 */
public class EspejoServicio extends Service implements Espejo.Captura, Espejo.Oyente {
    static final String EXTRA_RESULTADO = "resultado";
    static final String EXTRA_DATOS = "datos";
    static final String EXTRA_BASE = "base";
    static final String EXTRA_TOKEN = "token";
    static final String EXTRA_PC = "pc";
    static final String EXTRA_NOMBRE = "nombre";
    static final String PARAR = "com.pilotopc.movil.ESPEJO_PARAR";
    private static final int ID_NOTI = 3;
    private static final int ID_FIN = 4;
    private static final String H264 = MediaFormat.MIMETYPE_VIDEO_AVC;

    /** Lo que enseña la interfaz (la lee el puente de MainActivity). */
    static volatile String fase = "";
    static volatile String detalle = "";
    static volatile String pcId = "";
    static volatile String pcNombre = "";
    /** MainActivity lo pone para refrescar la interfaz cuando cambia algo. */
    static volatile Runnable oyente;

    static void avisarCambio() {
        Runnable r = oyente;
        if (r != null) r.run();
    }

    /** Para la interfaz: {fase, detalle, pc, nombre, toques, android}. */
    static String estado() {
        try {
            return new JSONObject().put("fase", fase).put("detalle", detalle).put("pc", pcId).put("nombre", pcNombre)
                    .put("toques", ManosServicio.activo != null).put("android", Build.VERSION.SDK_INT).toString();
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }

    static boolean activo() {
        return !fase.isEmpty() && !Espejo.FIN.equals(fase);
    }

    private HandlerThread hilo;
    private Handler h;
    private MediaProjection mp;
    private MediaProjection.Callback alParar;
    private VirtualDisplay vd;
    private DisplayManager.DisplayListener alGirar;
    private volatile Espejo espejo;
    private Video video;
    private Fotos fotos;
    private Espejo.Config cfg;
    private int nivel = 2;
    private boolean h264Roto;
    private PowerManager.WakeLock despierto;
    private int anchoReal;
    private int altoReal;
    private int dpi;
    private long ultimoSinManos;
    private boolean cortadoPorMi;

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public void onCreate() {
        super.onCreate();
        hilo = new HandlerThread("espejo-captura");
        hilo.start();
        h = new Handler(hilo.getLooper());
    }

    @Override
    @SuppressWarnings("deprecation")
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null) {                        // Android reinició el servicio: la captura no se puede recuperar
            stopSelf();
            return START_NOT_STICKY;
        }
        if (PARAR.equals(intent.getAction())) {
            h.post(() -> detener(null));
            return START_NOT_STICKY;
        }
        int resultado = intent.getIntExtra(EXTRA_RESULTADO, 0);
        Intent datos = Build.VERSION.SDK_INT >= 33 ? intent.getParcelableExtra(EXTRA_DATOS, Intent.class)
                : intent.getParcelableExtra(EXTRA_DATOS);
        String base = intent.getStringExtra(EXTRA_BASE);
        String token = intent.getStringExtra(EXTRA_TOKEN);
        String pc = intent.getStringExtra(EXTRA_PC);
        String nombre = intent.getStringExtra(EXTRA_NOMBRE);
        if (datos == null || base == null || token == null || pc == null) {
            stopSelf();
            return START_NOT_STICKY;
        }
        pcId = pc;
        pcNombre = nombre == null ? "tu PC" : nombre;
        fase = Espejo.CONECTANDO;
        detalle = "";
        try {
            if (Build.VERSION.SDK_INT >= 29) {
                startForeground(ID_NOTI, noti(), ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION);
            } else {
                startForeground(ID_NOTI, noti());
            }
        } catch (RuntimeException e) {
            Log.w(App.LOG, "Espejo: sin servicio en primer plano", e);
            terminar("Android no dejó compartir la pantalla (" + e.getMessage() + ").");
            stopSelf();
            return START_NOT_STICKY;
        }
        h.post(() -> empezar(resultado, datos, base, token));
        return START_NOT_STICKY;
    }

    private void empezar(int resultado, Intent datos, String base, String token) {
        if (espejo != null || mp != null) cerrarTodo();
        cortadoPorMi = false;
        MediaProjectionManager mpm = (MediaProjectionManager) getSystemService(Context.MEDIA_PROJECTION_SERVICE);
        try {
            mp = mpm == null ? null : mpm.getMediaProjection(resultado, datos);
        } catch (RuntimeException e) {
            Log.w(App.LOG, "Espejo: getMediaProjection", e);
            mp = null;
        }
        if (mp == null) {
            detener("Android no dejó compartir la pantalla. Inténtalo otra vez.");
            return;
        }
        alParar = new MediaProjection.Callback() {
            @Override
            public void onStop() {
                h.post(() -> {
                    if (!cortadoPorMi) detener(null);
                });
            }
        };
        mp.registerCallback(alParar, h);
        medir();
        alGirar = new DisplayManager.DisplayListener() {
            @Override
            public void onDisplayAdded(int id) {
            }

            @Override
            public void onDisplayRemoved(int id) {
            }

            @Override
            public void onDisplayChanged(int id) {
                if (id == Display.DEFAULT_DISPLAY) girado();
            }
        };
        DisplayManager dm = (DisplayManager) getSystemService(Context.DISPLAY_SERVICE);
        if (dm != null) dm.registerDisplayListener(alGirar, h);
        JSONObject info = new JSONObject();
        try {
            info.put("ancho", anchoReal).put("alto", altoReal).put("densidad", dpi).put("modelo", App.modelo())
                    .put("android", Build.VERSION.RELEASE).put("app", App.version(this))
                    .put("codecs", hayH264() ? new JSONArray().put("h264").put("jpeg") : new JSONArray().put("jpeg"));
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
        Espejo e = new Espejo(base, token, info, this, manos, this);
        espejo = e;
        e.empezar();
    }

    // ------------------------------------------------------------------- medidas ----
    @SuppressWarnings("deprecation")
    private boolean medir() {
        DisplayMetrics m = new DisplayMetrics();
        DisplayManager dm = (DisplayManager) getSystemService(Context.DISPLAY_SERVICE);
        Display d = dm == null ? null : dm.getDisplay(Display.DEFAULT_DISPLAY);
        if (d != null) d.getRealMetrics(m);
        else m.setTo(getResources().getDisplayMetrics());
        boolean cambio = m.widthPixels != anchoReal || m.heightPixels != altoReal;
        anchoReal = m.widthPixels;
        altoReal = m.heightPixels;
        dpi = m.densityDpi;
        return cambio;
    }

    /** Tamaño de envío: el lado largo como mucho {@code lado}, con la misma forma y múltiplo de {@code paso}. */
    private int[] tam(int lado, int paso) {
        double f = Math.min(1.0, lado / (double) Math.max(anchoReal, altoReal));
        int w = Math.max(paso, (int) Math.round(anchoReal * f / paso) * paso);
        int hh = Math.max(paso, (int) Math.round(altoReal * f / paso) * paso);
        return new int[]{w, hh};
    }

    private static int lado(String calidad, boolean h264) {
        switch (calidad) {
            case "alta":
                return 1920;
            case "baja":
                return 1280;
            case "minima":
                return 960;
            case "media":
                return 1600;
            default:
                return h264 ? 1600 : 1280;
        }
    }

    private static int bits(int nivel) {
        int[] b = {700_000, 1_500_000, 3_500_000, 7_000_000};
        return b[Math.max(0, Math.min(3, nivel))];
    }

    private static int calidadJpeg(int nivel) {
        int[] q = {40, 52, 64, 78};
        return q[Math.max(0, Math.min(3, nivel))];
    }

    /** El codificador H.264 del móvil (el preferido) y los tamaños que acepta. */
    private static volatile String codificador;
    private static volatile MediaCodecInfo.VideoCapabilities capacidades;

    private static boolean hayH264() {
        if (codificador != null) return true;
        try {
            for (MediaCodecInfo i : new MediaCodecList(MediaCodecList.REGULAR_CODECS).getCodecInfos()) {
                if (!i.isEncoder()) continue;
                for (String t : i.getSupportedTypes()) {
                    if (!t.equalsIgnoreCase(H264)) continue;
                    try {
                        capacidades = i.getCapabilitiesForType(t).getVideoCapabilities();
                    } catch (RuntimeException e) {
                        capacidades = null;
                    }
                    codificador = i.getName();
                    return true;
                }
            }
        } catch (RuntimeException e) {
            return false;
        }
        return false;
    }

    /**
     * Un tamaño que el codificador acepte: muchos no pasan de 1920×1088 y, con el móvil en vertical, 1600 de alto
     * ya es demasiado. Se baja hasta que vale (múltiplo de 16, que es lo que mejor llevan todos).
     */
    private int[] tamH264(int lado) {
        MediaCodecInfo.VideoCapabilities c = capacidades;
        for (int l : new int[]{lado, 1600, 1440, 1280, 1088, 960, 864, 720, 640}) {
            if (l > lado) continue;
            int[] t = tam(l, 16);
            if (c == null) return t;
            try {
                if (c.isSizeSupported(t[0], t[1])) return t;
            } catch (RuntimeException e) {
                return t;
            }
        }
        return tam(480, 16);
    }

    private void girado() {
        if (!medir()) return;
        Espejo e = espejo;
        if (e != null) {
            try {
                e.estadoMovil(new JSONObject().put("ancho", anchoReal).put("alto", altoReal));
            } catch (JSONException ignorada) {
                // nada
            }
        }
        if ((video != null || fotos != null) && cfg != null) {
            cerrarCaptura();
            verYa(cfg);
        }
    }

    // ------------------------------------------------------------ Espejo.Captura ----
    @Override
    public void ver(Espejo.Config c) {
        h.post(() -> verYa(c));
    }

    @Override
    public void pausar() {
        h.post(() -> {
            cerrarCaptura();
            despierto(false);
        });
    }

    @Override
    public void pedirClave() {
        h.post(() -> {
            if (video != null) video.pedirClave();
            if (fotos != null) fotos.otraVez();
        });
    }

    @Override
    public void libre() {
        h.post(() -> {
            if (video != null) video.libre();
            if (fotos != null) fotos.intentar();
        });
    }

    @Override
    public void nivel(int n) {
        h.post(() -> {
            nivel = n;
            if (video != null) video.bits(bits(n));
            if (fotos != null) fotos.calidad = calidadJpeg(n);
        });
    }

    private void verYa(Espejo.Config c) {
        if (mp == null || espejo == null) return;
        cfg = c;
        if (!"auto".equals(c.calidad)) nivel = java.util.Arrays.asList(Espejo.NIVELES).indexOf(c.calidad);
        boolean quiereH264 = c.codecs.contains("h264") && !h264Roto && hayH264();
        int[] t = quiereH264 ? tamH264(lado(c.calidad, true)) : tam(lado(c.calidad, false), 16);
        boolean igual = quiereH264 ? video != null && video.w == t[0] && video.alto == t[1]
                : fotos != null && fotos.w == t[0] && fotos.alto == t[1];
        if (igual) {
            if (video != null) video.pedirClave();
            if (fotos != null) fotos.otraVez();
            despierto(true);
            return;
        }
        cerrarCaptura();
        Surface s;
        try {
            if (quiereH264) {
                video = new Video(t[0], t[1], bits(nivel), c.fps);
                s = video.entrada;
            } else {
                fotos = new Fotos(t[0], t[1], c.fps);
                s = fotos.lector.getSurface();
            }
        } catch (IOException | RuntimeException ex) {
            Log.w(App.LOG, "Espejo: no se pudo preparar " + (quiereH264 ? "H.264" : "JPEG"), ex);
            cerrarCaptura();
            if (quiereH264) {
                h264Roto = true;           // este móvil no codifica bien: imágenes JPEG
                verYa(c);
            }
            return;
        }
        try {
            if (vd == null) {
                vd = mp.createVirtualDisplay("PilotoPC", t[0], t[1], dpi, DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
                        s, null, h);
            } else {
                vd.resize(t[0], t[1], dpi);
                vd.setSurface(s);
            }
        } catch (RuntimeException ex) {
            Log.w(App.LOG, "Espejo: pantalla virtual", ex);
            detener("Android no dejó capturar la pantalla (" + ex.getMessage() + ").");
            return;
        }
        if (fotos != null) {
            try {
                espejo.video(new JSONObject().put("codec", "jpeg").put("tipo", "jpeg").put("ancho", t[0]).put("alto", t[1])
                        .put("mon_ancho", anchoReal).put("mon_alto", altoReal).put("motor", "JPEG (móvil)"));
            } catch (JSONException ignorada) {
                // nada
            }
        }
        despierto(true);
    }

    private void cerrarCaptura() {
        if (vd != null && (video != null || fotos != null)) {
            try {
                vd.setSurface(null);                // que la pantalla virtual no pinte en algo ya cerrado
            } catch (RuntimeException ignorada) {
                // nada
            }
        }
        if (video != null) {
            video.cerrar();
            video = null;
        }
        if (fotos != null) {
            fotos.cerrar();
            fotos = null;
        }
    }

    /** Mientras el PC mira, la pantalla del móvil no se apaga sola. */
    @SuppressWarnings("deprecation")
    private void despierto(boolean si) {
        if (si) {
            if (despierto == null) {
                PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
                if (pm == null) return;
                despierto = pm.newWakeLock(PowerManager.SCREEN_BRIGHT_WAKE_LOCK, "PilotoPC:espejo");
                despierto.setReferenceCounted(false);
            }
            despierto.acquire(60 * 60_000L);
        } else if (despierto != null && despierto.isHeld()) {
            despierto.release();
        }
    }

    // ------------------------------------------------------------- Espejo.Oyente ----
    @Override
    public void estado(String f, String d) {
        fase = f;
        if (d != null) detalle = d;
        if (Espejo.ESPERANDO.equals(f) || Espejo.VIENDO.equals(f)) detalle = "";
        if (Espejo.FIN.equals(f)) {
            String motivo = d;
            h.post(() -> detener(motivo));
            return;
        }
        NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm != null) {
            try {
                nm.notify(ID_NOTI, noti());
            } catch (RuntimeException e) {
                Log.w(App.LOG, "Espejo: notificación", e);
            }
        }
        avisarCambio();
    }

    @Override
    public void pedirAccesibilidad() {
        Intent i = new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        PendingIntent pi = PendingIntent.getActivity(this, 7, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        avisoSuelto(ID_FIN + 1, "Deja que el PC toque la pantalla",
                "Toca aquí y activa «PilotoPC» en Accesibilidad (está en «Apps instaladas» o «Servicios descargados»).", pi);
    }

    @Override
    public String otraRuta() {
        PcGuardado p = null;
        for (PcGuardado x : PcGuardado.lista(Almacen.leer(this))) if (x.pc.equals(pcId)) p = x;
        if (p == null) return null;
        Buscador b = new Buscador(t -> Log.i(App.LOG, "Espejo: " + t));
        try {
            return b.buscar(p).base;
        } catch (Buscador.Fallo | RuntimeException e) {
            return null;
        } finally {
            b.cerrar();
        }
    }

    private final Espejo.Manos manos = new Espejo.Manos() {
        @Override
        public boolean activas() {
            return ManosServicio.activo != null;
        }

        @Override
        public String hacer(JSONObject o) {
            String t = o.optString("t");
            String b = o.optString("b");
            if ("boton".equals(t) && (b.equals("subir_volumen") || b.equals("bajar_volumen") || b.equals("silencio")
                    || b.equals("despertar"))) {
                return ManosServicio.sinManos(EspejoServicio.this, b);
            }
            if ("toque".equals(t) && "abajo".equals(o.optString("a"))) {
                PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
                if (pm != null && !pm.isInteractive()) {             // pantalla apagada: el primer toque la enciende
                    ManosServicio.sinManos(EspejoServicio.this, "despertar");
                    return null;
                }
            }
            ManosServicio m = ManosServicio.activo;
            if (m == null) {
                long ahora = System.currentTimeMillis();
                if (ahora - ultimoSinManos < 4000) return null;
                ultimoSinManos = ahora;
                return "Para tocar desde el PC, activa «PilotoPC» en Ajustes › Accesibilidad del móvil.";
            }
            return m.hacer(o);
        }
    };

    // --------------------------------------------------------------------- parar ----
    private void detener(String motivo) {
        boolean habia = espejo != null || mp != null;
        cerrarTodo();
        terminar(motivo);
        if (habia && motivo != null) {
            avisoSuelto(ID_FIN, "Se dejó de compartir la pantalla", motivo, abrirApp());
        }
        stopForeground(true);
        stopSelf();
    }

    private void terminar(String motivo) {
        fase = "";
        detalle = motivo == null ? "" : motivo;
        avisarCambio();
    }

    private void cerrarTodo() {
        Espejo e = espejo;
        espejo = null;
        if (e != null) e.cerrar();
        cerrarCaptura();
        despierto(false);
        if (alGirar != null) {
            DisplayManager dm = (DisplayManager) getSystemService(Context.DISPLAY_SERVICE);
            if (dm != null) dm.unregisterDisplayListener(alGirar);
            alGirar = null;
        }
        if (vd != null) {
            vd.release();
            vd = null;
        }
        if (mp != null) {
            cortadoPorMi = true;
            if (alParar != null) mp.unregisterCallback(alParar);
            mp.stop();
            mp = null;
        }
    }

    @Override
    public void onDestroy() {
        cerrarTodo();
        if (activo()) terminar(null);
        hilo.quitSafely();
        super.onDestroy();
    }

    // ------------------------------------------------------------ notificaciones ----
    @SuppressWarnings("deprecation")
    private Notification.Builder constructor(String canal) {
        return Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(this, canal) : new Notification.Builder(this);
    }

    private PendingIntent abrirApp() {
        Intent i = new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        return PendingIntent.getActivity(this, 5, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    private Notification noti() {
        boolean viendo = Espejo.VIENDO.equals(fase);
        String titulo = viendo ? "«" + pcNombre + "» está manejando este móvil" : "Compartiendo la pantalla con «" + pcNombre + "»";
        String texto;
        if (Espejo.CONECTANDO.equals(fase)) texto = "Conectando con el PC…";
        else if (Espejo.RECONECTANDO.equals(fase)) texto = "Se cortó la conexión con el PC: volviendo a conectar…";
        else if (viendo) texto = "Lo que hagas en el PC pasa aquí. Toca «Dejar de compartir» para cortarlo.";
        else texto = "Listo: ábrelo en el PC, en la sección «Móvil».";
        Intent parar = new Intent(this, EspejoServicio.class).setAction(PARAR);
        PendingIntent pp = PendingIntent.getService(this, 6, parar, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder b = constructor(App.CANAL_ESPEJO)
                .setSmallIcon(R.drawable.ic_noti)
                .setContentTitle(titulo)
                .setContentText(texto)
                .setStyle(new Notification.BigTextStyle().bigText(texto))
                .setColor(Color.parseColor("#22D3EE"))
                .setOngoing(true)
                .setShowWhen(false)
                .setOnlyAlertOnce(true)
                .setContentIntent(abrirApp())
                .addAction(new Notification.Action.Builder(null, "Dejar de compartir", pp).build());
        if (Build.VERSION.SDK_INT >= 31) b.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE);
        return b.build();
    }

    private void avisoSuelto(int id, String titulo, String texto, PendingIntent pi) {
        NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;
        Notification n = constructor(App.CANAL_AVISOS)
                .setSmallIcon(R.drawable.ic_noti)
                .setContentTitle(titulo)
                .setContentText(texto)
                .setStyle(new Notification.BigTextStyle().bigText(texto))
                .setColor(Color.parseColor("#22D3EE"))
                .setAutoCancel(true)
                .setContentIntent(pi)
                .build();
        try {
            nm.notify(id, n);
        } catch (RuntimeException e) {
            Log.w(App.LOG, "Espejo: aviso", e);
        }
    }

    // ------------------------------------------------------------------ H.264 ----
    /** El codificador del móvil: la pantalla virtual pinta en su superficie y sale H.264 (Annex B). */
    private final class Video {
        final int w;
        final int alto;
        final MediaCodec mc;
        final Surface entrada;
        private final Thread salida;
        private volatile boolean vivo = true;
        private volatile boolean necesitaClave = true;
        private byte[] cabecera;
        private byte[] buf = new byte[256 * 1024];
        private long ultimaPeticion;

        Video(int w, int alto, int bits, int fps) throws IOException {
            this.w = w;
            this.alto = alto;
            MediaFormat f = MediaFormat.createVideoFormat(H264, w, alto);
            f.setInteger(MediaFormat.KEY_COLOR_FORMAT, MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface);
            f.setInteger(MediaFormat.KEY_BIT_RATE, bits);
            f.setInteger(MediaFormat.KEY_FRAME_RATE, fps);
            f.setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 10);
            f.setLong(MediaFormat.KEY_REPEAT_PREVIOUS_FRAME_AFTER, 100_000);    // pantalla quieta: que siga saliendo
            if (Build.VERSION.SDK_INT >= 29) f.setFloat(MediaFormat.KEY_MAX_FPS_TO_ENCODER, fps);
            String nombre = codificador;
            mc = nombre != null ? MediaCodec.createByCodecName(nombre) : MediaCodec.createEncoderByType(H264);
            try {
                mc.configure(f, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE);
                entrada = mc.createInputSurface();
                mc.start();
            } catch (RuntimeException e) {
                mc.release();
                throw e;
            }
            salida = new Thread(this::sacar, "espejo-h264");
            salida.start();
        }

        private void sacar() {
            MediaCodec.BufferInfo bi = new MediaCodec.BufferInfo();
            while (vivo) {
                int i;
                try {
                    i = mc.dequeueOutputBuffer(bi, 100_000);
                } catch (IllegalStateException e) {
                    return;
                }
                if (i < 0) continue;
                try {
                    ByteBuffer b = mc.getOutputBuffer(i);
                    if (b != null && bi.size > 0) {
                        b.position(bi.offset);
                        b.limit(bi.offset + bi.size);
                        if ((bi.flags & MediaCodec.BUFFER_FLAG_CODEC_CONFIG) != 0) {
                            cabecera = new byte[bi.size];
                            b.get(cabecera);
                            anunciar();
                        } else {
                            foto((bi.flags & MediaCodec.BUFFER_FLAG_KEY_FRAME) != 0, b, bi.size);
                        }
                    }
                } catch (IllegalStateException e) {
                    return;
                } finally {
                    try {
                        mc.releaseOutputBuffer(i, false);
                    } catch (IllegalStateException e) {
                        vivo = false;
                    }
                }
            }
        }

        private void anunciar() {
            Espejo e = espejo;
            if (e == null) return;
            necesitaClave = true;
            try {
                e.video(new JSONObject().put("codec", codecDe(cabecera)).put("tipo", "h264").put("ancho", w)
                        .put("alto", alto).put("mon_ancho", anchoReal).put("mon_alto", altoReal)
                        .put("motor", "H.264 del móvil (" + mc.getName() + ")"));
            } catch (JSONException ignorada) {
                // nada
            }
        }

        private void foto(boolean clave, ByteBuffer b, int n) {
            Espejo e = espejo;
            if (e == null || !e.viendo()) return;
            if (necesitaClave && !clave) {
                e.descartada();
                if (System.currentTimeMillis() - ultimaPeticion > 1000) pedir();
                return;
            }
            if (!e.hueco()) {
                e.descartada();
                necesitaClave = true;               // las siguientes dependen de esta: hará falta otra completa
                return;
            }
            int extra = clave && cabecera != null ? cabecera.length : 0;
            if (buf.length < extra + n) buf = new byte[extra + n + 65536];
            if (extra > 0) System.arraycopy(cabecera, 0, buf, 0, extra);
            b.get(buf, extra, n);
            if (e.enviar(clave ? 1 : 2, buf, 0, extra + n)) {
                if (clave) necesitaClave = false;
            } else {
                necesitaClave = true;
            }
        }

        void pedirClave() {
            necesitaClave = true;
            pedir();
        }

        void libre() {
            if (necesitaClave) pedir();
        }

        private void pedir() {
            ultimaPeticion = System.currentTimeMillis();
            Bundle p = new Bundle();
            p.putInt(MediaCodec.PARAMETER_KEY_REQUEST_SYNC_FRAME, 0);
            try {
                mc.setParameters(p);
            } catch (IllegalStateException ignorada) {
                // cerrándose
            }
        }

        void bits(int b) {
            Bundle p = new Bundle();
            p.putInt(MediaCodec.PARAMETER_KEY_VIDEO_BITRATE, b);
            try {
                mc.setParameters(p);
            } catch (IllegalStateException ignorada) {
                // cerrándose
            }
        }

        void cerrar() {
            vivo = false;
            try {
                salida.join(600);
            } catch (InterruptedException ignorada) {
                Thread.currentThread().interrupt();
            }
            try {
                mc.stop();
            } catch (IllegalStateException ignorada) {
                // ya parado
            }
            mc.release();
            entrada.release();
        }
    }

    /** «avc1.PPCCLL» a partir del SPS (perfil, restricciones y nivel), para el descodificador del PC. */
    static String codecDe(byte[] cab) {
        if (cab != null) {
            for (int i = 0; i + 6 < cab.length; i++) {
                if (cab[i] == 0 && cab[i + 1] == 0 && cab[i + 2] == 1 && (cab[i + 3] & 0x1F) == 7) {
                    return String.format(Locale.ROOT, "avc1.%02X%02X%02X", cab[i + 4] & 0xFF, cab[i + 5] & 0xFF, cab[i + 6] & 0xFF);
                }
            }
        }
        return "avc1.42E01F";
    }

    // ------------------------------------------------------------------- JPEG ----
    /** Sin H.264 (o si el PC no lo sabe mostrar): imágenes JPEG, como mucho {@code fps} por segundo. */
    private final class Fotos implements ImageReader.OnImageAvailableListener {
        final int w;
        final int alto;
        final ImageReader lector;
        int calidad = calidadJpeg(nivel);
        private final long msEntre;
        private Bitmap bmp;
        private boolean recorte;
        private boolean pendiente;
        private long ultimo;
        private final Salida jpg = new Salida();
        private final Runnable reintento = this::intentar;

        Fotos(int w, int alto, int fps) {
            this.w = w;
            this.alto = alto;
            this.msEntre = 1000L / Math.max(1, Math.min(30, fps));
            lector = ImageReader.newInstance(w, alto, PixelFormat.RGBA_8888, 2);
            lector.setOnImageAvailableListener(this, h);
        }

        @Override
        public void onImageAvailable(ImageReader r) {
            Image img;
            try {
                img = r.acquireLatestImage();
            } catch (RuntimeException e) {
                return;
            }
            if (img == null) return;
            try {
                copiar(img);
                pendiente = true;
            } catch (RuntimeException e) {
                Log.w(App.LOG, "Espejo: imagen", e);
            } finally {
                img.close();
            }
            intentar();
        }

        private void copiar(Image img) {
            Image.Plane p = img.getPlanes()[0];
            ByteBuffer b = p.getBuffer();
            int ancho = p.getRowStride() / p.getPixelStride();
            if (bmp == null || bmp.getWidth() != ancho || bmp.getHeight() != alto) {
                bmp = Bitmap.createBitmap(ancho, alto, Bitmap.Config.ARGB_8888);
            }
            b.rewind();
            if (b.remaining() >= ancho * alto * 4) {
                bmp.copyPixelsFromBuffer(b);
            } else {
                ByteBuffer t = ByteBuffer.allocate(ancho * alto * 4);
                t.put(b);
                t.rewind();
                bmp.copyPixelsFromBuffer(t);
            }
            recorte = ancho != w;
        }

        void intentar() {
            if (!pendiente || bmp == null) return;
            Espejo e = espejo;
            if (e == null || !e.viendo()) return;
            long falta = ultimo + msEntre - System.currentTimeMillis();
            if (falta > 0) {
                h.removeCallbacks(reintento);
                h.postDelayed(reintento, falta);
                return;
            }
            if (!e.hueco()) {
                e.descartada();
                return;                       // al confirmar el PC (libre) se vuelve a intentar
            }
            pendiente = false;
            ultimo = System.currentTimeMillis();
            jpg.reset();
            Bitmap fuente = recorte ? Bitmap.createBitmap(bmp, 0, 0, w, alto) : bmp;
            fuente.compress(Bitmap.CompressFormat.JPEG, calidad, jpg);
            if (fuente != bmp) fuente.recycle();
            e.enviar(3, jpg.datos(), 0, jpg.size());
        }

        void otraVez() {
            pendiente = bmp != null;
            intentar();
        }

        void cerrar() {
            h.removeCallbacks(reintento);
            lector.setOnImageAvailableListener(null, null);
            lector.close();
        }
    }

    private static final class Salida extends ByteArrayOutputStream {
        Salida() {
            super(256 * 1024);
        }

        byte[] datos() {
            return buf;
        }
    }
}
