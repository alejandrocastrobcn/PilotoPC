package com.pilotopc.movil;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;
import static org.junit.Assume.assumeTrue;
import static org.robolectric.Shadows.shadowOf;

import android.app.Application;
import android.content.Intent;
import android.content.pm.PackageInstaller;
import android.speech.SpeechRecognizer;

import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.concurrent.atomic.AtomicReference;

/** Piezas sueltas: el actualizador, los mensajes de la voz, la huella sin bloqueo de pantalla. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 35)
public class PiezasTest {

    @Test
    public void loQueDiceElInstalador() {
        Application app = RuntimeEnvironment.getApplication();
        Intent ok = new Intent().putExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_SUCCESS);
        assertNull(Actualizador.resultado(app, ok));
        Intent cancelado = new Intent().putExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE_ABORTED);
        assertNull("«Cancelar» no es un error", Actualizador.resultado(app, cancelado));
        Intent otraFirma = new Intent().putExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE_CONFLICT);
        assertTrue(Actualizador.resultado(app, otraFirma).contains("Desinstala"));
        Intent sinSitio = new Intent().putExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE_STORAGE);
        assertTrue(Actualizador.resultado(app, sinSitio).contains("espacio"));

        Intent confirmar = new Intent("android.content.pm.action.CONFIRM_INSTALL");
        Intent pide = new Intent().putExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_PENDING_USER_ACTION)
                .putExtra(Intent.EXTRA_INTENT, confirmar);
        assertNull(Actualizador.resultado(app, pide));
        Intent abierto = shadowOf(app).getNextStartedActivity();
        assertNotNull("abre el «¿Actualizar?» del sistema", abierto);
        assertEquals("android.content.pm.action.CONFIRM_INSTALL", abierto.getAction());
        assertTrue((abierto.getFlags() & Intent.FLAG_ACTIVITY_NEW_TASK) != 0);
    }

    @Test
    public void noInstalaLoQueNoEsUnaApk() throws Exception {
        Application app = RuntimeEnvironment.getApplication();
        File falso = new File(app.getCacheDir(), "falso.apk");
        Files.write(falso.toPath(), "esto no es una app".getBytes(StandardCharsets.UTF_8));
        assertEquals("Lo que trae el PC no es una app de Android.", Actualizador.comprobar(app, falso));
    }

    /** Con el PilotoPC de prueba: trae su /app.apk por la red de verdad. */
    @Test
    public void traeLaApkDelPc() throws Exception {
        String ruta = System.getenv("PILOTOPC_V2");
        assumeTrue("Sin PilotoPC de prueba (PILOTOPC_V2)", ruta != null && !ruta.isEmpty() && new File(ruta).isFile());
        JSONObject cfg = new JSONObject(new String(Files.readAllBytes(new File(ruta).toPath()), StandardCharsets.UTF_8));
        Application app = RuntimeEnvironment.getApplication();
        AtomicReference<String> error = new AtomicReference<>("sin respuesta");
        Actualizador.actualizar(app, "http://127.0.0.1:" + cfg.getInt("puerto"), "", error::set);
        File apk = new File(new File(app.getCacheDir(), "actualizacion"), "PilotoPC.apk");
        assertTrue("descargada", apk.isFile() && apk.length() > 10000);
        // El PC de prueba lleva una APK que no es más nueva que esta: no se instala
        assertNotNull(error.get());
        System.out.println("   · Actualizar: " + error.get());
        Actualizador.limpiar(app);
        assertTrue(!apk.exists());
    }

    @Test
    public void mensajesDeLaVozParaLaPersona() {
        assertEquals("No te he oído. Vuelve a probar.", Voz.mensaje(SpeechRecognizer.ERROR_NO_MATCH));
        assertTrue(Voz.mensaje(SpeechRecognizer.ERROR_NETWORK).contains("internet"));
        assertTrue(Voz.mensaje(SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS).contains("micrófono"));
        assertTrue(Voz.mensaje(999).contains("999"));
    }

    @Test
    public void sinBloqueoDePantallaLaHuellaNoPideNada() {
        Application app = RuntimeEnvironment.getApplication();
        assertTrue("Robolectric: móvil sin bloqueo", !Huella.posible(app));
        android.app.Activity a = org.robolectric.Robolectric.buildActivity(android.app.Activity.class).setup().get();
        AtomicReference<String> r = new AtomicReference<>();
        new Huella(a).pedir("t", null, new Huella.Resultado() {
            @Override
            public void ok() {
                r.set("ok");
            }

            @Override
            public void no(String motivo) {
                r.set("no");
            }
        });
        assertEquals("ok", r.get());
    }
}
