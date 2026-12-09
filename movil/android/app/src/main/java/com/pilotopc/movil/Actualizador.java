package com.pilotopc.movil;

import android.app.ActivityOptions;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.os.Build;
import android.os.Bundle;
import android.util.Log;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/**
 * Pone al día la app con la APK que trae el PC (/app.apk), por la pasarela: llega igual por la WiFi que por
 * Internet. Antes de instalar comprueba que es PilotoPC y más nueva; el sistema enseña su «¿Actualizar?» y
 * Android comprueba que está firmada con la misma clave.
 */
final class Actualizador {
    static final String INSTALADO = "com.pilotopc.movil.INSTALADO";
    private static final long MAX = 200L * 1024 * 1024;

    interface Fin {
        /** @param error null = ya está en manos del sistema (su diálogo de instalar) */
        void listo(String error);
    }

    private Actualizador() {
    }

    /** En un hilo de fondo. */
    static void actualizar(Context c, String base, String galleta, Fin fin) {
        File apk = new File(new File(c.getCacheDir(), "actualizacion"), "PilotoPC.apk");
        try {
            descargar(base + "/app.apk", galleta, apk);
            String problema = comprobar(c, apk);
            if (problema != null) {
                fin.listo(problema);
                return;
            }
            instalar(c, apk);
            fin.listo(null);
        } catch (IOException | RuntimeException e) {
            Log.w(App.LOG, "Actualizar", e);
            fin.listo("No pude traer la versión nueva del PC (" + e.getMessage() + "). Vuelve a probar.");
        }
    }

    private static void descargar(String url, String galleta, File destino) throws IOException {
        File dir = destino.getParentFile();
        if (dir != null && !dir.isDirectory() && !dir.mkdirs()) throw new IOException("sin espacio");
        HttpURLConnection h = (HttpURLConnection) new URL(url).openConnection();
        h.setConnectTimeout(10000);
        h.setReadTimeout(60000);
        h.setRequestProperty("Cookie", galleta);
        try {
            int codigo = h.getResponseCode();
            if (codigo == 404) throw new IOException("el PC no tiene la app");
            if (codigo != 200) throw new IOException("el PC respondió " + codigo);
            long total = h.getContentLengthLong();
            if (total > MAX) throw new IOException("demasiado grande");
            File tmp = new File(destino.getPath() + ".part");
            long n = 0;
            try (InputStream in = h.getInputStream(); OutputStream out = new FileOutputStream(tmp)) {
                byte[] b = new byte[64 * 1024];
                int r;
                while ((r = in.read(b)) > 0) {
                    n += r;
                    if (n > MAX) throw new IOException("demasiado grande");
                    out.write(b, 0, r);
                }
            }
            if (total >= 0 && n != total) throw new IOException("descarga cortada");
            if (destino.exists() && !destino.delete()) throw new IOException("no puedo reemplazar la descarga anterior");
            if (!tmp.renameTo(destino)) throw new IOException("no puedo guardar la descarga");
        } finally {
            h.disconnect();
        }
    }

    /** null si se puede instalar; si no, por qué no (para la persona). */
    @SuppressWarnings("deprecation")
    static String comprobar(Context c, File apk) {
        PackageInfo nueva = c.getPackageManager().getPackageArchiveInfo(apk.getPath(), 0);
        if (nueva == null) return "Lo que trae el PC no es una app de Android.";
        if (!c.getPackageName().equals(nueva.packageName)) return "Lo que trae el PC no es la app de PilotoPC.";
        long codigo = Build.VERSION.SDK_INT >= 28 ? nueva.getLongVersionCode() : nueva.versionCode;
        if (codigo <= App.versionCode(c)) return "Ya tienes la versión más nueva que tiene el PC.";
        return null;
    }

    private static void instalar(Context c, File apk) throws IOException {
        PackageInstaller pi = c.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams p = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        p.setAppPackageName(c.getPackageName());
        p.setSize(apk.length());
        if (Build.VERSION.SDK_INT >= 31) p.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED);
        int id = pi.createSession(p);
        try (PackageInstaller.Session s = pi.openSession(id)) {
            try (InputStream in = new FileInputStream(apk); OutputStream out = s.openWrite("PilotoPC.apk", 0, apk.length())) {
                byte[] b = new byte[64 * 1024];
                int r;
                while ((r = in.read(b)) > 0) out.write(b, 0, r);
                s.fsync(out);
            }
            Intent vuelta = new Intent(c, MainActivity.class).setAction(INSTALADO).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP);
            int flags = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0);
            PendingIntent pend;
            if (Build.VERSION.SDK_INT >= 34) {
                Bundle op = ActivityOptions.makeBasic().setPendingIntentCreatorBackgroundActivityStartMode(
                        ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_ALLOWED).toBundle();
                pend = PendingIntent.getActivity(c, 7, vuelta, flags, op);
            } else {
                pend = PendingIntent.getActivity(c, 7, vuelta, flags);
            }
            s.commit(pend.getIntentSender());
        } catch (IOException | RuntimeException e) {
            pi.abandonSession(id);
            throw e;
        }
    }

    /** Lo que dice el instalador (llega a la actividad con la acción INSTALADO). null = nada que decir. */
    @SuppressWarnings("deprecation")
    static String resultado(Context c, Intent i) {
        int estado = i.getIntExtra(PackageInstaller.EXTRA_STATUS, Integer.MIN_VALUE);
        if (estado == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            Intent confirmar = i.getParcelableExtra(Intent.EXTRA_INTENT);
            if (confirmar != null) {
                confirmar.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                try {
                    c.startActivity(confirmar);
                } catch (RuntimeException e) {
                    return "No pude abrir el instalador de Android.";
                }
            }
            return null;
        }
        if (estado == PackageInstaller.STATUS_SUCCESS) return null;
        if (estado == PackageInstaller.STATUS_FAILURE_ABORTED) return null;      // «Cancelar» en el diálogo
        if (estado == PackageInstaller.STATUS_FAILURE_CONFLICT || estado == PackageInstaller.STATUS_FAILURE_INCOMPATIBLE) {
            return "Android no deja instalar esta versión encima (¿firmada con otra clave?). Desinstala PilotoPC e instala la nueva.";
        }
        if (estado == PackageInstaller.STATUS_FAILURE_STORAGE) return "No hay espacio en el móvil para la versión nueva.";
        String m = i.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE);
        return "No se pudo instalar la versión nueva" + (m == null ? "." : " (" + m + ").");
    }

    /** Tras instalar (o al abrir), borrar lo descargado. */
    static void limpiar(Context c) {
        File dir = new File(c.getCacheDir(), "actualizacion");
        File[] l = dir.listFiles();
        if (l != null) for (File f : l) if (!f.delete()) Log.w(App.LOG, "No pude borrar " + f);
    }

    static boolean permisoInstalar(Context c) {
        return Build.VERSION.SDK_INT < 26 || c.getPackageManager().canRequestPackageInstalls();
    }
}
