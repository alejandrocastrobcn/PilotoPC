package com.pilotopc.movil;

import android.app.Notification;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.ClipData;
import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.database.Cursor;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.IBinder;
import android.os.SystemClock;
import android.provider.OpenableColumns;
import android.util.Log;

import com.pilotopc.movil.nucleo.Buscador;
import com.pilotopc.movil.nucleo.PcGuardado;
import com.pilotopc.movil.nucleo.Subidor;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Manda al PC lo que se comparte desde otras apps: textos a su portapapeles y archivos a Descargas › PilotoPC.
 * Por trozos y reanudable (Subidor): si se cae la WiFi a mitad, busca otro camino (Internet) y sigue.
 */
public class SubidaServicio extends Service {
    static final String EXTRA_PC = "pc";
    static final String EXTRA_TEXTO = "texto";
    static final String EXTRA_URIS = "uris";
    static final String CANCELAR = "com.pilotopc.movil.CANCELAR_ENVIO";
    private static final int ID_PROGRESO = 2;

    private final ExecutorService hilo = Executors.newSingleThreadExecutor();
    private final AtomicInteger pendientes = new AtomicInteger();
    private volatile boolean cancelado;
    private long ultimoAviso;

    static void enviar(Context c, String pc, String texto, ArrayList<Uri> uris) {
        Intent i = new Intent(c, SubidaServicio.class).putExtra(EXTRA_PC, pc);
        if (texto != null) i.putExtra(EXTRA_TEXTO, texto);
        if (uris != null && !uris.isEmpty()) {
            ClipData cd = ClipData.newRawUri("", uris.get(0));
            for (int n = 1; n < uris.size(); n++) cd.addItem(new ClipData.Item(uris.get(n)));
            i.setClipData(cd);
            i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            i.putParcelableArrayListExtra(EXTRA_URIS, uris);
        }
        if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(i);
        else c.startService(i);
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && CANCELAR.equals(intent.getAction())) {
            cancelado = true;
            return START_NOT_STICKY;
        }
        try {
            if (Build.VERSION.SDK_INT >= 34) {
                startForeground(ID_PROGRESO, progreso("Preparando el envío…", "", -1), ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
            } else {
                startForeground(ID_PROGRESO, progreso("Preparando el envío…", "", -1));
            }
        } catch (RuntimeException e) {
            Log.w(App.LOG, "Envío: sin servicio en primer plano", e);
        }
        if (intent == null) {
            if (pendientes.get() == 0) stopSelf(startId);
            return START_NOT_STICKY;
        }
        pendientes.incrementAndGet();
        hilo.execute(() -> {
            try {
                cancelado = false;
                trabajo(intent);
            } catch (RuntimeException e) {
                Log.e(App.LOG, "Envío", e);
                resultado("No se pudo enviar", "Algo falló en el móvil: " + e.getMessage(), false);
            } finally {
                if (pendientes.decrementAndGet() == 0) {
                    stopForeground(STOP_FOREGROUND_REMOVE);
                    stopSelf();
                }
            }
        });
        return START_NOT_STICKY;
    }

    @Override
    public void onDestroy() {
        hilo.shutdownNow();
        super.onDestroy();
    }

    // ---------------------------------------------------------------------- el envío ----
    private void trabajo(Intent intent) {
        String pcId = intent.getStringExtra(EXTRA_PC);
        PcGuardado p = null;
        for (PcGuardado x : PcGuardado.lista(Almacen.leer(this))) if (x.pc.equals(pcId)) p = x;
        if (p == null) {
            resultado("No se pudo enviar", "Ese PC ya no está vinculado en PilotoPC.", false);
            return;
        }
        PcGuardado pc = p;
        aviso("Buscando «" + pc.nombre + "»…", "", -1);
        Buscador b = new Buscador(t -> Log.i(App.LOG, t));
        b.hayWifi = Red.hayWifi(this);
        Buscador.Ruta[] ruta = new Buscador.Ruta[1];
        try {
            ruta[0] = b.buscar(pc);
        } catch (Buscador.Fallo f) {
            resultado("No llego a «" + pc.nombre + "»", f.getMessage(), false);
            b.cerrar();
            return;
        }
        Subidor.Conexion con = new Subidor.Conexion() {
            @Override
            public String base() {
                Buscador.Ruta r = ruta[0];
                return r == null ? null : r.base;
            }

            @Override
            public String token() {
                return pc.token;
            }

            @Override
            public void reconectar() {
                b.hayWifi = Red.hayWifi(SubidaServicio.this);
                try {
                    ruta[0] = b.buscar(pc);
                } catch (Buscador.Fallo f) {
                    ruta[0] = null;
                }
            }
        };
        try {
            String texto = intent.getStringExtra(EXTRA_TEXTO);
            ArrayList<Uri> uris = uris(intent);
            if (texto != null && uris.isEmpty()) {
                Subidor.texto(con, texto);
                resultado("Texto enviado a «" + pc.nombre + "»", "Ya está en su portapapeles: pega con Ctrl+V.", true);
                return;
            }
            int hechos = 0;
            String ultimo = "";
            for (int n = 0; n < uris.size(); n++) {
                if (cancelado) break;
                Uri u = uris.get(n);
                String[] info = info(u);
                String nombre = info[0];
                long tam = Long.parseLong(info[1]);
                File copia = null;
                if (tam < 0) {                                        // tamaño desconocido: copiarlo antes
                    copia = copiar(u);
                    tam = copia.length();
                }
                File fCopia = copia;
                String etiqueta = uris.size() > 1 ? (n + 1) + " de " + uris.size() + " · " : "";
                long total = tam;
                new Subidor().subir(con, nombre, tam, desde -> abrir(u, fCopia, desde), new Subidor.Progreso() {
                    @Override
                    public void avance(long enviado, long t) {
                        aviso("Enviando a «" + pc.nombre + "»", etiqueta + nombre, total <= 0 ? 100 : (int) (enviado * 100 / total));
                    }

                    @Override
                    public boolean cancelado() {
                        return cancelado;
                    }
                });
                if (copia != null && !copia.delete()) Log.w(App.LOG, "No pude borrar " + copia);
                hechos++;
                ultimo = nombre;
            }
            if (cancelado) {
                resultado("Envío cancelado", hechos == 0 ? "No se envió nada." : "Se enviaron " + hechos + " antes de cancelar.", false);
            } else if (hechos == 1) {
                resultado("Enviado a «" + pc.nombre + "»", ultimo + " · en Descargas › PilotoPC", true);
            } else {
                resultado("Enviados a «" + pc.nombre + "»", hechos + " archivos · en Descargas › PilotoPC", true);
            }
        } catch (Subidor.Error e) {
            resultado("No se pudo enviar", e.getMessage(), false);
        } catch (IOException e) {
            resultado("No se pudo enviar", "Se cortó la conexión con el PC (" + e.getMessage() + ").", false);
        } finally {
            b.cerrar();
        }
    }

    @SuppressWarnings("deprecation")
    private static ArrayList<Uri> uris(Intent i) {
        ArrayList<Uri> l = i.getParcelableArrayListExtra(EXTRA_URIS);
        return l == null ? new ArrayList<>() : l;
    }

    /** {nombre, tamaño o -1}. */
    private String[] info(Uri u) {
        String nombre = null;
        long tam = -1;
        try (Cursor c = getContentResolver().query(u, new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE}, null, null, null)) {
            if (c != null && c.moveToFirst()) {
                int iN = c.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                int iT = c.getColumnIndex(OpenableColumns.SIZE);
                if (iN >= 0) nombre = c.getString(iN);
                if (iT >= 0 && !c.isNull(iT)) tam = c.getLong(iT);
            }
        } catch (RuntimeException e) {
            Log.w(App.LOG, "Sin datos de " + u, e);
        }
        if (nombre == null || nombre.trim().isEmpty()) {
            String s = u.getLastPathSegment();
            nombre = s == null || s.isEmpty() ? "archivo" : s;
        }
        nombre = nombre.replaceAll("[\\\\/:*?\"<>|\\p{Cntrl}]", "_").trim();
        return new String[]{nombre.isEmpty() ? "archivo" : nombre, String.valueOf(tam)};
    }

    private InputStream abrir(Uri u, File copia, long desde) throws IOException {
        InputStream in = copia != null ? new FileInputStream(copia) : getContentResolver().openInputStream(u);
        if (in == null) throw new IOException("no se puede leer");
        long falta = desde;
        while (falta > 0) {
            long s = in.skip(falta);
            if (s <= 0) {
                if (in.read() < 0) {
                    in.close();
                    throw new IOException("el archivo cambió");
                }
                s = 1;
            }
            falta -= s;
        }
        return in;
    }

    private File copiar(Uri u) throws IOException {
        File dir = new File(getCacheDir(), "envios");
        if (!dir.isDirectory() && !dir.mkdirs()) throw new IOException("sin espacio");
        File f = File.createTempFile("envio", ".bin", dir);
        ContentResolver cr = getContentResolver();
        try (InputStream in = cr.openInputStream(u); OutputStream out = new FileOutputStream(f)) {
            if (in == null) throw new IOException("no se puede leer");
            byte[] b = new byte[64 * 1024];
            int r;
            while ((r = in.read(b)) > 0) {
                if (cancelado) throw new IOException("cancelado");
                out.write(b, 0, r);
            }
        }
        return f;
    }

    // ---------------------------------------------------------------- notificaciones ----
    private void aviso(String titulo, String texto, int pct) {
        long ahora = SystemClock.elapsedRealtime();
        if (pct >= 0 && pct < 100 && ahora - ultimoAviso < 700) return;     // no saturar las notificaciones
        ultimoAviso = ahora;
        NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm != null) nm.notify(ID_PROGRESO, progreso(titulo, texto, pct));
    }

    @SuppressWarnings("deprecation")
    private Notification.Builder constructor() {
        return Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(this, App.CANAL_ENVIOS) : new Notification.Builder(this);
    }

    private Notification progreso(String titulo, String texto, int pct) {
        PendingIntent cancelar = PendingIntent.getService(this, 1, new Intent(this, SubidaServicio.class).setAction(CANCELAR),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder b = constructor()
                .setSmallIcon(R.drawable.ic_noti)
                .setColor(Color.parseColor("#22D3EE"))
                .setContentTitle(titulo)
                .setContentText(texto)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setShowWhen(false)
                .setProgress(100, Math.max(pct, 0), pct < 0)
                .addAction(new Notification.Action.Builder(null, "Cancelar", cancelar).build());
        return b.build();
    }

    private void resultado(String titulo, String texto, boolean ok) {
        NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;
        Notification n = constructor()
                .setSmallIcon(R.drawable.ic_noti)
                .setColor(Color.parseColor(ok ? "#34D399" : "#F87171"))
                .setContentTitle(titulo)
                .setContentText(texto)
                .setStyle(new Notification.BigTextStyle().bigText(texto))
                .setAutoCancel(true)
                .build();
        try {
            nm.notify("envio", (int) SystemClock.elapsedRealtime(), n);
        } catch (SecurityException e) {
            Log.w(App.LOG, "Sin permiso para avisar", e);
        }
    }

    static List<String> nombres(List<PcGuardado> pcs) {
        List<String> l = new ArrayList<>();
        for (PcGuardado p : pcs) l.add(p.nombre);
        return l;
    }
}
