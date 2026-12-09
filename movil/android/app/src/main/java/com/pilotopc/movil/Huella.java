package com.pilotopc.movil;

import android.annotation.SuppressLint;
import android.annotation.TargetApi;
import android.app.Activity;
import android.app.KeyguardManager;
import android.content.Context;
import android.content.Intent;
import android.hardware.biometrics.BiometricManager;
import android.hardware.biometrics.BiometricPrompt;
import android.os.Build;
import android.os.CancellationSignal;
import android.util.Log;

/**
 * La huella (o la cara, o el PIN/patrón del móvil) antes de dejar ver los PC.
 * <ul>
 *   <li>Android 11+: BiometricPrompt con huella o bloqueo de pantalla.</li>
 *   <li>Android 10: BiometricPrompt con «usar PIN» incluido.</li>
 *   <li>Android 9: BiometricPrompt; si no hay huella o se elige el PIN, la pantalla de bloqueo del sistema.</li>
 *   <li>Android 7–8: la pantalla de bloqueo del sistema (PIN, patrón o huella, según el móvil).</li>
 * </ul>
 */
final class Huella {
    interface Resultado {
        void ok();

        /** @param motivo null si la persona canceló */
        void no(String motivo);
    }

    static final int PEDIR_BLOQUEO = 7301;

    private final Activity a;
    private Resultado pendiente;
    private CancellationSignal cancelar;

    Huella(Activity a) {
        this.a = a;
    }

    /** El móvil tiene huella o algún bloqueo de pantalla: se puede pedir. */
    static boolean posible(Context c) {
        KeyguardManager km = (KeyguardManager) c.getSystemService(Context.KEYGUARD_SERVICE);
        return km != null && km.isDeviceSecure();
    }

    boolean pidiendo() {
        return pendiente != null;
    }

    /** Pide la huella. Si el móvil no tiene ningún bloqueo, vale sin preguntar (no hay nada que comprobar). */
    void pedir(String titulo, String subtitulo, Resultado r) {
        if (pendiente != null) return;                       // ya está en pantalla
        if (!posible(a)) {
            r.ok();
            return;
        }
        pendiente = r;
        if (Build.VERSION.SDK_INT >= 28) {
            biometria(titulo, subtitulo);
        } else {
            bloqueo(titulo, subtitulo);
        }
    }

    @TargetApi(28)
    @SuppressLint("UseRequiresApi")          // sin AndroidX: solo se llama con Android 9+
    @SuppressWarnings("deprecation")
    private void biometria(String titulo, String subtitulo) {
        BiometricPrompt.Builder b = new BiometricPrompt.Builder(a).setTitle(titulo);
        if (subtitulo != null) b.setSubtitle(subtitulo);
        if (Build.VERSION.SDK_INT >= 30) {
            b.setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_WEAK
                    | BiometricManager.Authenticators.DEVICE_CREDENTIAL);
        } else if (Build.VERSION.SDK_INT == 29) {
            b.setDeviceCredentialAllowed(true);
        } else {
            b.setNegativeButton("Usar el PIN", a.getMainExecutor(), (d, w) -> bloqueo(titulo, subtitulo));
        }
        if (Build.VERSION.SDK_INT >= 29) b.setConfirmationRequired(false);
        cancelar = new CancellationSignal();
        try {
            b.build().authenticate(cancelar, a.getMainExecutor(), new BiometricPrompt.AuthenticationCallback() {
                @Override
                public void onAuthenticationSucceeded(BiometricPrompt.AuthenticationResult result) {
                    terminar(true, null);
                }

                @Override
                public void onAuthenticationError(int codigo, CharSequence texto) {
                    if (Build.VERSION.SDK_INT == 28 && (codigo == BiometricPrompt.BIOMETRIC_ERROR_NO_BIOMETRICS
                            || codigo == BiometricPrompt.BIOMETRIC_ERROR_HW_NOT_PRESENT
                            || codigo == BiometricPrompt.BIOMETRIC_ERROR_HW_UNAVAILABLE)) {
                        bloqueo(titulo, subtitulo);                 // sin huella: el PIN del móvil
                        return;
                    }
                    if (Build.VERSION.SDK_INT == 28 && codigo == 13) {     // botón «Usar el PIN» (BIOMETRIC_ERROR_NEGATIVE_BUTTON, sin constante pública)
                        return;                                     // «Usar el PIN»: ya va a la pantalla de bloqueo
                    }
                    boolean cancelado = codigo == BiometricPrompt.BIOMETRIC_ERROR_USER_CANCELED
                            || codigo == BiometricPrompt.BIOMETRIC_ERROR_CANCELED;
                    terminar(false, cancelado ? null : String.valueOf(texto));
                }
            });
        } catch (RuntimeException e) {
            Log.w(App.LOG, "BiometricPrompt no va: pantalla de bloqueo", e);
            bloqueo(titulo, subtitulo);
        }
    }

    @SuppressWarnings("deprecation")
    private void bloqueo(String titulo, String subtitulo) {
        KeyguardManager km = (KeyguardManager) a.getSystemService(Context.KEYGUARD_SERVICE);
        Intent i = km == null ? null : km.createConfirmDeviceCredentialIntent(titulo, subtitulo);
        if (i == null) {                                      // sin bloqueo de pantalla
            terminar(true, null);
            return;
        }
        try {
            a.startActivityForResult(i, PEDIR_BLOQUEO);
        } catch (RuntimeException e) {
            terminar(false, "No puedo abrir la pantalla de bloqueo del móvil.");
        }
    }

    /** Desde onActivityResult de la actividad. */
    boolean resultado(int peticion, int codigo) {
        if (peticion != PEDIR_BLOQUEO) return false;
        terminar(codigo == Activity.RESULT_OK, null);
        return true;
    }

    /** La actividad se va: sin respuesta (se volverá a pedir al volver). */
    void cancelar() {
        if (cancelar != null) cancelar.cancel();
        cancelar = null;
    }

    private void terminar(boolean ok, String motivo) {
        Resultado r = pendiente;
        pendiente = null;
        cancelar = null;
        if (r == null) return;
        if (ok) r.ok();
        else r.no(motivo);
    }
}
