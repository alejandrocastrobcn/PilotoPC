package com.pilotopc.movil;

import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.util.Log;

import java.util.ArrayList;
import java.util.Locale;

/**
 * Dictar (reconocedor de voz del sistema) y leer en voz alta (TTS) para la interfaz del PC.
 * Todo desde el hilo principal. Lo que se oye va a la página con {@code __pilotoVoz(id, tipo, texto)}:
 * «parcial»*, «final», «fin» — o «error» con el motivo para la persona.
 */
final class Voz {
    interface Salida {
        void voz(String id, String tipo, String texto);
    }

    private final Context ctx;
    private final Salida salida;
    private SpeechRecognizer rec;
    private String id;
    private boolean finalEnviado;
    private TextToSpeech tts;
    private boolean ttsListo;
    private String porDecir;

    Voz(Context ctx, Salida salida) {
        this.ctx = ctx;
        this.salida = salida;
    }

    static Locale idioma() {
        Locale l = Locale.getDefault();
        return "es".equals(l.getLanguage()) ? l : Locale.forLanguageTag("es-ES");
    }

    boolean disponible() {
        return SpeechRecognizer.isRecognitionAvailable(ctx);
    }

    // ------------------------------------------------------------------------ dictar ----
    void escuchar(String nuevoId) {
        if (id != null) terminar("fin", "");                   // un dictado a la vez
        id = nuevoId;
        finalEnviado = false;
        if (!disponible()) {
            terminar("error", "Este móvil no tiene reconocimiento de voz. Instala «Google» o usa el micrófono del teclado.");
            return;
        }
        if (rec == null) {
            rec = SpeechRecognizer.createSpeechRecognizer(ctx);
            rec.setRecognitionListener(new Oyente());
        }
        Intent i = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE, idioma().toLanguageTag())
                .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
                .putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
                .putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, ctx.getPackageName());
        try {
            rec.startListening(i);
        } catch (RuntimeException e) {
            Log.w(App.LOG, "Dictado", e);
            terminar("error", "No se pudo usar el micrófono.");
        }
    }

    /** «Parar» en la interfaz: lo oído hasta ahora sale como final. */
    void parar() {
        if (rec != null && id != null) {
            try {
                rec.stopListening();
            } catch (RuntimeException e) {
                terminar("fin", "");
            }
        }
    }

    /** Sin permiso de micrófono (lo decide la actividad). */
    void sinPermiso(String nuevoId) {
        id = nuevoId;
        terminar("error", "Permite el micrófono a PilotoPC para dictar (Ajustes del móvil › Apps › PilotoPC › Permisos).");
    }

    private void terminar(String tipo, String texto) {
        String i = id;
        id = null;
        if (i != null) salida.voz(i, tipo, texto);
    }

    private final class Oyente implements RecognitionListener {
        @Override
        public void onReadyForSpeech(Bundle params) {
        }

        @Override
        public void onBeginningOfSpeech() {
        }

        @Override
        public void onRmsChanged(float rmsdB) {
        }

        @Override
        public void onBufferReceived(byte[] buffer) {
        }

        @Override
        public void onEndOfSpeech() {
        }

        @Override
        public void onError(int error) {
            if (id == null) return;
            if (finalEnviado || error == SpeechRecognizer.ERROR_CLIENT) {
                terminar("fin", "");
                return;
            }
            terminar("error", mensaje(error));
        }

        @Override
        public void onResults(Bundle results) {
            if (id == null) return;
            String t = primero(results);
            salida.voz(id, "final", t);
            finalEnviado = true;
            terminar("fin", "");
        }

        @Override
        public void onPartialResults(Bundle partialResults) {
            if (id == null) return;
            String t = primero(partialResults);
            if (!t.isEmpty()) salida.voz(id, "parcial", t);
        }

        @Override
        public void onEvent(int eventType, Bundle params) {
        }
    }

    private static String primero(Bundle b) {
        ArrayList<String> l = b == null ? null : b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
        return l == null || l.isEmpty() || l.get(0) == null ? "" : l.get(0);
    }

    static String mensaje(int error) {
        switch (error) {
            case SpeechRecognizer.ERROR_NO_MATCH:
            case SpeechRecognizer.ERROR_SPEECH_TIMEOUT:
                return "No te he oído. Vuelve a probar.";
            case SpeechRecognizer.ERROR_NETWORK:
            case SpeechRecognizer.ERROR_NETWORK_TIMEOUT:
            case SpeechRecognizer.ERROR_SERVER:
                return "El dictado necesita internet (o descarga el español sin conexión en los ajustes de voz del móvil).";
            case SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS:
                return "Permite el micrófono a PilotoPC para dictar.";
            case SpeechRecognizer.ERROR_RECOGNIZER_BUSY:
                return "El micrófono está ocupado. Vuelve a probar en un momento.";
            case SpeechRecognizer.ERROR_AUDIO:
                return "No encuentro el micrófono.";
            case 12:   // ERROR_LANGUAGE_NOT_SUPPORTED (Android 12)
            case 13:   // ERROR_LANGUAGE_UNAVAILABLE
                return "Este móvil no sabe dictar en español todavía (búscalo en los ajustes de voz).";
            default:
                return "El dictado falló (" + error + "). Vuelve a probar.";
        }
    }

    // ------------------------------------------------------------------ leer en voz alta ----
    void hablar(String texto) {
        if (texto == null || texto.trim().isEmpty()) return;
        if (tts == null) {
            porDecir = texto;
            tts = new TextToSpeech(ctx, estado -> {
                ttsListo = estado == TextToSpeech.SUCCESS;
                if (!ttsListo) {
                    Log.w(App.LOG, "Sin lector en voz alta");
                    return;
                }
                int r = tts.setLanguage(idioma());
                if (r == TextToSpeech.LANG_MISSING_DATA || r == TextToSpeech.LANG_NOT_SUPPORTED) tts.setLanguage(Locale.getDefault());
                String p = porDecir;
                porDecir = null;
                if (p != null) decir(p);
            });
            return;
        }
        if (!ttsListo) {
            porDecir = texto;
            return;
        }
        decir(texto);
    }

    private void decir(String texto) {
        tts.speak(texto, TextToSpeech.QUEUE_FLUSH, null, "pilotopc");
    }

    void callar() {
        porDecir = null;
        if (tts != null && ttsListo) tts.stop();
    }

    void cerrar() {
        if (id != null) terminar("fin", "");
        if (rec != null) {
            rec.destroy();
            rec = null;
        }
        if (tts != null) {
            tts.shutdown();
            tts = null;
            ttsListo = false;
        }
    }
}
