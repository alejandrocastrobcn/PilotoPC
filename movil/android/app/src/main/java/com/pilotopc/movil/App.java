package com.pilotopc.movil;

import android.app.Application;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.content.Context;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.os.Build;
import android.provider.Settings;
import android.util.Log;

import java.util.Locale;

/** Lo común a toda la app: canales de notificación, versión y nombre del móvil. */
public class App extends Application {
    static final String LOG = "PilotoPC";
    static final String CANAL_AVISOS = "avisos";
    static final String CANAL_SEGURIDAD = "seguridad";
    static final String CANAL_SERVICIO = "servicio";
    static final String CANAL_ENVIOS = "envios";
    static final String CANAL_ESPEJO = "espejo";
    static final String CANAL_PEDIDOS = "espejo_pedidos";

    @Override
    public void onCreate() {
        super.onCreate();
        crearCanales(this);
        Almacen.limpiarVersion1(this);
    }

    static void crearCanales(Context c) {
        if (Build.VERSION.SDK_INT < 26) return;
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm == null) return;
        NotificationChannel avisos = new NotificationChannel(CANAL_AVISOS, "Avisos del PC", NotificationManager.IMPORTANCE_DEFAULT);
        avisos.setDescription("Tareas terminadas, archivos enviados al móvil, el PC que se apaga…");
        NotificationChannel seguridad = new NotificationChannel(CANAL_SEGURIDAD, "Seguridad", NotificationManager.IMPORTANCE_HIGH);
        seguridad.setDescription("Alguien intenta entrar en tu PC o se vincula un dispositivo nuevo.");
        NotificationChannel servicio = new NotificationChannel(CANAL_SERVICIO, "Atento a los avisos", NotificationManager.IMPORTANCE_MIN);
        servicio.setDescription("La notificación fija que deja a la app recibir avisos con ella cerrada. Puedes ocultarla.");
        servicio.setShowBadge(false);
        NotificationChannel envios = new NotificationChannel(CANAL_ENVIOS, "Envíos al PC", NotificationManager.IMPORTANCE_LOW);
        envios.setDescription("El progreso de lo que compartes con tu PC.");
        envios.setShowBadge(false);
        nm.createNotificationChannel(avisos);
        nm.createNotificationChannel(seguridad);
        nm.createNotificationChannel(servicio);
        nm.createNotificationChannel(envios);
        NotificationChannel espejo = new NotificationChannel(CANAL_ESPEJO, "Compartir la pantalla con el PC", NotificationManager.IMPORTANCE_LOW);
        espejo.setDescription("Mientras el PC puede ver y manejar este móvil (con el botón para cortarlo).");
        espejo.setShowBadge(false);
        NotificationChannel pedidos = new NotificationChannel(CANAL_PEDIDOS, "El PC pide manejar el móvil", NotificationManager.IMPORTANCE_HIGH);
        pedidos.setDescription("Cuando pulsas «Conectar» en la sección «Móvil» del PC con la app cerrada.");
        nm.createNotificationChannel(espejo);
        nm.createNotificationChannel(pedidos);
    }

    static PackageInfo paquete(Context c) {
        try {
            return c.getPackageManager().getPackageInfo(c.getPackageName(), 0);
        } catch (PackageManager.NameNotFoundException e) {
            return null;
        }
    }

    @SuppressWarnings("deprecation")
    static int versionCode(Context c) {
        PackageInfo p = paquete(c);
        if (p == null) return 0;
        return Build.VERSION.SDK_INT >= 28 ? (int) p.getLongVersionCode() : p.versionCode;
    }

    static String version(Context c) {
        PackageInfo p = paquete(c);
        return p == null || p.versionName == null ? "?" : p.versionName;
    }

    /** «Google Pixel 8». */
    static String modelo() {
        String fab = Build.MANUFACTURER == null ? "" : Build.MANUFACTURER.trim();
        String mod = Build.MODEL == null ? "" : Build.MODEL.trim();
        if (!fab.isEmpty() && !mod.toLowerCase(Locale.ROOT).startsWith(fab.toLowerCase(Locale.ROOT))) {
            mod = Character.toUpperCase(fab.charAt(0)) + fab.substring(1) + " " + mod;
        }
        return mod.isEmpty() ? "Android" : mod;
    }

    /** El nombre que la persona puso al móvil (Ajustes › Acerca del teléfono), o el modelo. */
    static String nombreMovil(Context c) {
        if (Build.VERSION.SDK_INT < 25) return modelo();
        try {
            String n = Settings.Global.getString(c.getContentResolver(), Settings.Global.DEVICE_NAME);
            if (n != null && !n.trim().isEmpty()) return n.trim();
        } catch (RuntimeException e) {
            Log.w(LOG, "Sin nombre del móvil", e);
        }
        return modelo();
    }
}
