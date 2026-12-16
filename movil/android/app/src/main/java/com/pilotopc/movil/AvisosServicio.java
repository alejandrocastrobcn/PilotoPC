package com.pilotopc.movil;

import android.app.Notification;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.graphics.Color;
import android.os.Build;
import android.os.IBinder;
import android.util.Log;

import com.pilotopc.movil.nucleo.OyenteAvisos;
import com.pilotopc.movil.nucleo.PcGuardado;

import org.json.JSONObject;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * Los avisos de tus PC (tarea terminada, archivo enviado al móvil, alguien intenta entrar…) aunque la app esté
 * cerrada: escucha el tema de avisos de cada PC en ntfy (cifrado con la clave de su cita) y los enseña como
 * notificaciones. Android exige una notificación fija mientras escucha (canal «Atento a los avisos», se puede
 * ocultar). Si la interfaz de ese PC está a la vista, no se duplica: ya sale en su campana.
 */
public class AvisosServicio extends Service {
    static final String ABRIR_AVISO = "com.pilotopc.movil.AVISO";
    static final String EXTRA_PC = "pc";
    private static final int ID_FIJA = 1;

    private final Map<String, OyenteAvisos> oyentes = new HashMap<>();
    private final Map<String, String> temas = new HashMap<>();
    private volatile List<PcGuardado> pcs = new ArrayList<>();

    /** Enciende o apaga el servicio según los ajustes, el permiso y los PC vinculados. */
    static void actualizar(Context c) {
        Intent i = new Intent(c, AvisosServicio.class);
        if (!Almacen.avisos(c) || !permitido(c) || conCita(PcGuardado.lista(Almacen.leer(c))).isEmpty()) {
            c.stopService(i);
            return;
        }
        try {
            if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(i);
            else c.startService(i);
        } catch (RuntimeException e) {
            // Android 12+ no deja empezarlo desde el fondo: ya se encenderá al abrir la app o al reiniciar el móvil
            Log.w(App.LOG, "No puedo encender los avisos ahora", e);
        }
    }

    static boolean permitido(Context c) {
        NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
        return nm != null && nm.areNotificationsEnabled();
    }

    private static List<PcGuardado> conCita(List<PcGuardado> l) {
        List<PcGuardado> r = new ArrayList<>();
        for (PcGuardado p : l) if (p.cita != null) r.add(p);
        return r;
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        pcs = conCita(PcGuardado.lista(Almacen.leer(this)));
        try {
            if (Build.VERSION.SDK_INT >= 34) {
                startForeground(ID_FIJA, fija(), ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
            } else {
                startForeground(ID_FIJA, fija());
            }
        } catch (RuntimeException e) {
            Log.w(App.LOG, "Avisos: sin servicio en primer plano", e);
            stopSelf();
            return START_NOT_STICKY;
        }
        if (pcs.isEmpty() || !Almacen.avisos(this)) {
            stopSelf();
            return START_NOT_STICKY;
        }
        recargar();
        return START_STICKY;
    }

    private synchronized void recargar() {
        Set<String> siguen = new HashSet<>();
        for (PcGuardado p : pcs) {
            siguen.add(p.pc);
            OyenteAvisos o = oyentes.get(p.pc);
            if (o != null && p.cita.tema.equals(temas.get(p.pc))) continue;     // ya escuchando ese mismo tema
            if (o != null) o.close();
            OyenteAvisos nuevo = new OyenteAvisos(p.cita, p.pc, Almacen.desde(this, p.pc), receptor(p));
            oyentes.put(p.pc, nuevo);
            temas.put(p.pc, p.cita.tema);
            nuevo.empezar();
        }
        for (String pc : new ArrayList<>(oyentes.keySet())) {
            if (siguen.contains(pc)) continue;
            OyenteAvisos o = oyentes.remove(pc);
            temas.remove(pc);
            if (o != null) o.close();
            Almacen.ajustes(this).edit().remove("desde_" + pc).apply();       // PC olvidado
        }
    }

    private OyenteAvisos.Receptor receptor(PcGuardado p) {
        return new OyenteAvisos.Receptor() {
            @Override
            public void aviso(JSONObject aviso) {
                mostrar(p, aviso);
            }

            @Override
            public void visto(String idNtfy) {
                Almacen.desde(AvisosServicio.this, p.pc, idNtfy);
            }

            @Override
            public void conectado(boolean si) {
                Log.i(App.LOG, "Avisos de " + p.nombre + (si ? ": conectado" : ": sin conexión, reintentando"));
            }
        };
    }

    @Override
    public synchronized void onDestroy() {
        for (OyenteAvisos o : oyentes.values()) o.close();
        oyentes.clear();
        temas.clear();
        super.onDestroy();
    }

    // ---------------------------------------------------------------- notificaciones ----
    private Notification fija() {
        String texto;
        if (pcs.size() == 1) texto = "Atento a los avisos de «" + pcs.get(0).nombre + "»";
        else texto = "Atento a los avisos de tus " + pcs.size() + " PC";
        Notification.Builder b = constructor(App.CANAL_SERVICIO)
                .setSmallIcon(R.drawable.ic_noti)
                .setContentTitle(texto)
                .setContentText("Toca para abrir PilotoPC · mantén pulsado para ocultar esta notificación")
                .setColor(Color.parseColor("#22D3EE"))
                .setOngoing(true)
                .setShowWhen(false)
                .setContentIntent(abrir(null));
        if (Build.VERSION.SDK_INT < 26) b.setPriority(Notification.PRIORITY_MIN);
        if (Build.VERSION.SDK_INT >= 31) b.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_DEFERRED);
        return b.build();
    }

    @SuppressWarnings("deprecation")
    private Notification.Builder constructor(String canal) {
        return Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(this, canal) : new Notification.Builder(this);
    }

    private PendingIntent abrir(String pc) {
        Intent i = new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        if (pc != null) i.setAction(ABRIR_AVISO).putExtra(EXTRA_PC, pc);
        return PendingIntent.getActivity(this, pc == null ? 0 : pc.hashCode(), i,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    @SuppressWarnings("deprecation")
    private void mostrar(PcGuardado p, JSONObject a) {
        if (p.pc.equals(MainActivity.pcEnPantalla)) return;              // ya lo enseña la interfaz del PC
        NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;
        String tipo = a.optString("tipo", "pc");
        if ("espejo".equals(tipo)) {
            pedidoEspejo(nm, p, a);
            return;
        }
        String titulo = a.optString("titulo", "PilotoPC");
        String texto = a.optString("texto", "");
        boolean seguridad = "seguridad".equals(tipo);
        double ts = a.optDouble("ts", 0);
        long cuando = ts <= 0 ? System.currentTimeMillis() : ts < 1e12 ? (long) (ts * 1000) : (long) ts;
        Notification.Builder b = constructor(seguridad ? App.CANAL_SEGURIDAD : App.CANAL_AVISOS)
                .setSmallIcon(R.drawable.ic_noti)
                .setContentTitle(titulo)
                .setContentText(texto)
                .setStyle(new Notification.BigTextStyle().bigText(texto))
                .setColor(color(a.optString("nivel")))
                .setWhen(cuando)
                .setShowWhen(true)
                .setAutoCancel(true)
                .setGroup("pc_" + p.pc)
                .setContentIntent(abrir(p.pc));
        if (pcs.size() > 1) b.setSubText(p.nombre);
        if (Build.VERSION.SDK_INT < 26) b.setPriority(seguridad ? Notification.PRIORITY_HIGH : Notification.PRIORITY_DEFAULT);
        if (seguridad) b.setCategory(Notification.CATEGORY_STATUS);
        String id = a.optString("id", String.valueOf(cuando));
        try {
            nm.notify("aviso", (p.pc + id).hashCode(), b.build());
        } catch (SecurityException e) {
            Log.w(App.LOG, "Sin permiso para avisar", e);
        }
    }

    /** «El PC quiere manejar tu móvil»: solo en el móvil al que va (lleva «para»), y al tocarlo se pregunta. */
    @SuppressWarnings("deprecation")
    private void pedidoEspejo(NotificationManager nm, PcGuardado p, JSONObject a) {
        String para = a.optString("para", "");
        if (!para.isEmpty() && !para.equals(p.dispositivo)) return;
        if (EspejoServicio.activo() && p.pc.equals(EspejoServicio.pcId)) return;       // ya está compartiendo
        double ts = a.optDouble("ts", 0);
        long cuando = ts <= 0 ? System.currentTimeMillis() : ts < 1e12 ? (long) (ts * 1000) : (long) ts;
        if (System.currentTimeMillis() - cuando > 10 * 60_000) return;                    // pedido viejo: ya no vale
        Intent i = new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP)
                .setAction(MainActivity.ABRIR_ESPEJO).putExtra(EXTRA_PC, p.pc);
        PendingIntent pi = PendingIntent.getActivity(this, ("espejo" + p.pc).hashCode(), i,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        String texto = a.optString("texto", "Toca aquí para permitirlo.");
        Notification.Builder b = constructor(App.CANAL_PEDIDOS)
                .setSmallIcon(R.drawable.ic_noti)
                .setContentTitle(a.optString("titulo", "Tu PC quiere manejar este móvil"))
                .setContentText(texto)
                .setStyle(new Notification.BigTextStyle().bigText(texto))
                .setColor(Color.parseColor("#22D3EE"))
                .setWhen(cuando)
                .setShowWhen(true)
                .setAutoCancel(true)
                .setContentIntent(pi);
        if (Build.VERSION.SDK_INT >= 26) b.setTimeoutAfter(120_000);
        else b.setPriority(Notification.PRIORITY_HIGH);
        try {
            nm.notify("espejo", p.pc.hashCode(), b.build());
        } catch (SecurityException e) {
            Log.w(App.LOG, "Sin permiso para avisar", e);
        }
    }

    private static int color(String nivel) {
        switch (nivel) {
            case "ok":
                return Color.parseColor("#34D399");
            case "aviso":
                return Color.parseColor("#FBBF24");
            case "error":
                return Color.parseColor("#F87171");
            default:
                return Color.parseColor("#22D3EE");
        }
    }
}
