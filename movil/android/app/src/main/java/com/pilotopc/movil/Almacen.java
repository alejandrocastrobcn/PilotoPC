package com.pilotopc.movil;

import android.annotation.SuppressLint;
import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import android.util.Log;

import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.Key;
import java.security.KeyStore;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/**
 * Lo que la app guarda.
 * <ul>
 *   <li>Los PC vinculados (con su llave): cifrados con AES-GCM y una clave del Android Keystore, que nunca sale
 *   del chip de seguridad del móvil. Sin copias de seguridad (ver xml/sin_copias).</li>
 *   <li>Los ajustes de la app (huella, avisos…): sin cifrar, no son secretos.</li>
 * </ul>
 */
final class Almacen {
    private static final String ARCHIVO = "pilotopc2";
    private static final String PCS = "pcs";
    private static final String ALIAS = "pilotopc_pcs";
    private static final String AJUSTES = "ajustes";

    /** De dónde sale la clave (las pruebas ponen una en memoria: Robolectric no tiene Keystore). */
    interface Llavero {
        SecretKey clave() throws GeneralSecurityException, java.io.IOException;
    }

    static Llavero llavero = Almacen::claveDelKeystore;

    private Almacen() {
    }

    // ------------------------------------------------------------------ PC vinculados ----
    /** El JSON de los PC (PcGuardado.json) o null si no hay o no se puede descifrar. */
    static synchronized String leer(Context c) {
        String guardado = prefs(c).getString(PCS, null);
        if (guardado == null) return null;
        try {
            return descifrar(guardado);
        } catch (GeneralSecurityException | java.io.IOException | IllegalArgumentException e) {
            // La clave ya no existe (móvil restaurado, bloqueo de pantalla quitado en algunos modelos…)
            Log.w(App.LOG, "No puedo leer los PC guardados: habrá que volver a vincular", e);
            return null;
        }
    }

    @SuppressLint("ApplySharedPref")          // la llave tiene que estar en disco antes de seguir
    static synchronized void guardar(Context c, String json) {
        SharedPreferences.Editor e = prefs(c).edit();
        if (json == null) {
            e.remove(PCS);
        } else {
            try {
                e.putString(PCS, cifrar(json));
            } catch (GeneralSecurityException | java.io.IOException e2) {
                throw new IllegalStateException("No puedo cifrar los PC", e2);
            }
        }
        e.commit();
    }

    static String cifrar(String texto) throws GeneralSecurityException, java.io.IOException {
        Cipher ci = Cipher.getInstance("AES/GCM/NoPadding");
        ci.init(Cipher.ENCRYPT_MODE, llavero.clave());
        byte[] datos = ci.doFinal(texto.getBytes(StandardCharsets.UTF_8));
        return "1:" + Base64.encodeToString(ci.getIV(), Base64.NO_WRAP) + ":" + Base64.encodeToString(datos, Base64.NO_WRAP);
    }

    static String descifrar(String guardado) throws GeneralSecurityException, java.io.IOException {
        String[] p = guardado.split(":");
        if (p.length != 3 || !p[0].equals("1")) throw new IllegalArgumentException("formato desconocido");
        Cipher ci = Cipher.getInstance("AES/GCM/NoPadding");
        ci.init(Cipher.DECRYPT_MODE, llavero.clave(), new GCMParameterSpec(128, Base64.decode(p[1], Base64.NO_WRAP)));
        return new String(ci.doFinal(Base64.decode(p[2], Base64.NO_WRAP)), StandardCharsets.UTF_8);
    }

    private static SecretKey claveDelKeystore() throws GeneralSecurityException, java.io.IOException {
        KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
        ks.load(null);
        Key k = ks.getKey(ALIAS, null);
        if (k instanceof SecretKey) return (SecretKey) k;
        KeyGenerator g = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
        g.init(new KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build());
        return g.generateKey();
    }

    // ---------------------------------------------------------------------- ajustes ----
    static SharedPreferences ajustes(Context c) {
        return c.getSharedPreferences(AJUSTES, Context.MODE_PRIVATE);
    }

    /** «Pedir la huella al abrir» (de serie, sí). */
    static boolean huella(Context c) {
        return ajustes(c).getBoolean("huella", true);
    }

    static void huella(Context c, boolean si) {
        ajustes(c).edit().putBoolean("huella", si).apply();
    }

    /** «Avisos del PC en el móvil» (de serie, sí). */
    static boolean avisos(Context c) {
        return ajustes(c).getBoolean("avisos", true);
    }

    static void avisos(Context c, boolean si) {
        ajustes(c).edit().putBoolean("avisos", si).apply();
    }

    /** Por dónde iban los avisos de cada PC en ntfy (para no repetir ni perder ninguno). */
    static String desde(Context c, String pc) {
        return ajustes(c).getString("desde_" + pc, null);
    }

    static void desde(Context c, String pc, String idNtfy) {
        ajustes(c).edit().putString("desde_" + pc, idNtfy).apply();
    }

    /** ¿Ya se pidió una vez el permiso de notificaciones? (no insistir) */
    static boolean permisoAvisosPedido(Context c) {
        return ajustes(c).getBoolean("avisos_pedido", false);
    }

    static void permisoAvisosPedido(Context c, boolean si) {
        ajustes(c).edit().putBoolean("avisos_pedido", si).apply();
    }

    private static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences(ARCHIVO, Context.MODE_PRIVATE);
    }

    /** La 1.x guardaba la IP y el PIN del PC: con la 2.0 se vincula con el QR, así que eso sobra. */
    static void limpiarVersion1(Context c) {
        SharedPreferences viejo = c.getSharedPreferences("pilotopc", Context.MODE_PRIVATE);
        if (!viejo.getAll().isEmpty()) viejo.edit().clear().apply();
    }
}
