package com.pilotopc.movil;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Al encender el móvil o al actualizar la app: volver a escuchar los avisos de los PC (si están activados). */
public class Arranque extends BroadcastReceiver {
    @Override
    public void onReceive(Context c, Intent i) {
        String a = i.getAction();
        if (Intent.ACTION_BOOT_COMPLETED.equals(a) || Intent.ACTION_MY_PACKAGE_REPLACED.equals(a)) {
            if (Intent.ACTION_MY_PACKAGE_REPLACED.equals(a)) Actualizador.limpiar(c);
            AvisosServicio.actualizar(c);
        }
    }
}
