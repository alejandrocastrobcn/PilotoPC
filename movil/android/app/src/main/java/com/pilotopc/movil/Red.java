package com.pilotopc.movil;

import android.content.Context;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;

/** ¿Hay WiFi? y avisar (una vez, tras calmarse) cuando la red cambia: WiFi ↔ datos, otra WiFi… */
final class Red {
    private final ConnectivityManager cm;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final Runnable aviso;
    private ConnectivityManager.NetworkCallback cb;
    private Network ultima;

    Red(Context c, Runnable alCambiar) {
        cm = (ConnectivityManager) c.getSystemService(Context.CONNECTIVITY_SERVICE);
        aviso = alCambiar;
    }

    /** WiFi (o cable): se puede buscar el PC en la red de casa. */
    @SuppressWarnings("deprecation")
    static boolean hayWifi(Context c) {
        ConnectivityManager cm = (ConnectivityManager) c.getSystemService(Context.CONNECTIVITY_SERVICE);
        if (cm == null) return true;
        try {
            for (Network n : cm.getAllNetworks()) {
                NetworkCapabilities nc = cm.getNetworkCapabilities(n);
                if (nc != null && (nc.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)
                        || nc.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET))) return true;
            }
        } catch (RuntimeException e) {
            Log.w(App.LOG, "Red", e);
            return true;
        }
        return false;
    }

    /** La red WiFi (o cable) del móvil, para mandar por ella aunque no tenga Internet; null si no hay. */
    @SuppressWarnings("deprecation")
    static Network wifi(Context c) {
        ConnectivityManager cm = (ConnectivityManager) c.getSystemService(Context.CONNECTIVITY_SERVICE);
        if (cm == null) return null;
        try {
            for (Network n : cm.getAllNetworks()) {
                NetworkCapabilities nc = cm.getNetworkCapabilities(n);
                if (nc != null && (nc.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)
                        || nc.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET))) return n;
            }
        } catch (RuntimeException e) {
            Log.w(App.LOG, "Red", e);
        }
        return null;
    }

    void empezar() {
        if (cm == null || cb != null) return;
        cb = new ConnectivityManager.NetworkCallback() {
            @Override
            public void onAvailable(Network n) {
                cambio(n);
            }

            @Override
            public void onLost(Network n) {
                cambio(null);
            }
        };
        try {
            cm.registerDefaultNetworkCallback(cb);
        } catch (RuntimeException e) {
            Log.w(App.LOG, "Sin aviso de cambios de red", e);
            cb = null;
        }
    }

    private void cambio(Network n) {
        ui.post(() -> {
            if (n != null && n.equals(ultima)) return;
            boolean primera = ultima == null && n != null && cb != null && !llego;
            ultima = n;
            llego = true;
            if (primera) return;                          // al registrarse avisa de la red actual: no es un cambio
            ui.removeCallbacks(aviso);
            ui.postDelayed(aviso, 1500);
        });
    }

    private boolean llego;

    void parar() {
        ui.removeCallbacks(aviso);
        if (cm != null && cb != null) {
            try {
                cm.unregisterNetworkCallback(cb);
            } catch (RuntimeException e) {
                Log.w(App.LOG, "Red", e);
            }
        }
        cb = null;
        ultima = null;
        llego = false;
    }
}
