package com.pilotopc.movil;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.widget.Toast;

import com.pilotopc.movil.nucleo.PcGuardado;

import java.util.ArrayList;
import java.util.List;

/**
 * «Compartir › Enviar a mi PC» desde cualquier app. Si hay varios PC, pregunta a cuál; el envío lo hace
 * SubidaServicio (sigue aunque se cierre esto).
 */
public class CompartirActivity extends Activity {

    @Override
    protected void onCreate(Bundle guardado) {
        super.onCreate(guardado);
        Intent i = getIntent();
        String texto = null;
        ArrayList<Uri> uris = new ArrayList<>();
        if (Intent.ACTION_SEND.equals(i.getAction())) {
            Uri u = stream(i);
            if (u != null) {
                if (valido(u)) uris.add(u);
            } else {
                texto = texto(i);
            }
        } else if (Intent.ACTION_SEND_MULTIPLE.equals(i.getAction())) {
            ArrayList<Uri> l = streams(i);
            if (l != null) for (Uri u : l) if (valido(u)) uris.add(u);
        }
        if (texto == null && uris.isEmpty()) {
            Toast.makeText(this, "No hay nada que enviar.", Toast.LENGTH_SHORT).show();
            finish();
            return;
        }
        List<PcGuardado> pcs = PcGuardado.lista(Almacen.leer(this));
        if (pcs.isEmpty()) {
            Toast.makeText(this, "Primero vincula tu PC en PilotoPC.", Toast.LENGTH_LONG).show();
            startActivity(new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            finish();
            return;
        }
        pcs.sort((a, b) -> Long.compare(b.ultimoUso, a.ultimoUso));
        String t = texto;
        if (pcs.size() == 1) {
            enviar(pcs.get(0), t, uris);
            return;
        }
        CharSequence[] nombres = SubidaServicio.nombres(pcs).toArray(new CharSequence[0]);
        new AlertDialog.Builder(this, R.style.Tema_Dialogo)
                .setTitle(uris.isEmpty() ? "¿A qué PC mando el texto?" : "¿A qué PC lo envío?")
                .setItems(nombres, (d, n) -> enviar(pcs.get(n), t, uris))
                .setOnCancelListener(d -> finish())
                .show();
    }

    private void enviar(PcGuardado p, String texto, ArrayList<Uri> uris) {
        try {
            SubidaServicio.enviar(this, p.pc, texto, uris);
            Toast.makeText(this, (uris.size() > 1 ? "Enviando " + uris.size() + " archivos" : "Enviando") + " a «" + p.nombre + "»…",
                    Toast.LENGTH_SHORT).show();
        } catch (RuntimeException e) {
            Toast.makeText(this, "No se pudo empezar el envío: " + e.getMessage(), Toast.LENGTH_LONG).show();
        }
        finish();
    }

    /** Solo contenido que otra app comparte (content://). Nunca file://: podría apuntar a archivos de esta app. */
    static boolean valido(Uri u) {
        return u != null && "content".equals(u.getScheme()) && u.getAuthority() != null
                && !u.getAuthority().startsWith("com.pilotopc.movil");
    }

    private static String texto(Intent i) {
        CharSequence t = i.getCharSequenceExtra(Intent.EXTRA_TEXT);
        if (t == null || t.toString().trim().isEmpty()) return null;
        return t.toString();
    }

    @SuppressWarnings("deprecation")
    private static Uri stream(Intent i) {
        Object o = i.getParcelableExtra(Intent.EXTRA_STREAM);
        return o instanceof Uri ? (Uri) o : null;
    }

    @SuppressWarnings("deprecation")
    private static ArrayList<Uri> streams(Intent i) {
        try {
            return i.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
        } catch (RuntimeException e) {
            return null;
        }
    }
}
