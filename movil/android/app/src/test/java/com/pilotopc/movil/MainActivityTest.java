package com.pilotopc.movil;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;
import static org.junit.Assume.assumeTrue;
import static org.robolectric.Shadows.shadowOf;

import android.app.AlertDialog;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Looper;
import android.view.View;
import android.webkit.WebView;
import android.widget.TextView;

import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowDialog;

import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.function.BooleanSupplier;

/**
 * Arranca la Activity de verdad (en la JVM, con Robolectric) contra un PilotoPC real que escucha en 127.0.0.1:8765
 * y anuncia la app versionCode 99. Lo lanza movil/probar.sh.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 35)
public class MainActivityTest {

    private SharedPreferences prefs;

    @Before
    public void preparar() {
        assumeTrue("Sin PilotoPC de prueba (PILOTOPC_PRUEBA)", !String.valueOf(System.getenv("PILOTOPC_PRUEBA")).isEmpty()
                && !"null".equals(System.getenv("PILOTOPC_PRUEBA")));
        prefs = RuntimeEnvironment.getApplication().getSharedPreferences("pilotopc", Context.MODE_PRIVATE);
        prefs.edit().clear().commit();
    }

    @Test
    public void conPcGuardadoAbreSuPanelYAvisaDeLaVersionNueva() throws Exception {
        prefs.edit().putString("host", "127.0.0.1").putInt("puerto", 8765).putString("nombre", "PC-PRUEBA").commit();
        MainActivity a = Robolectric.buildActivity(MainActivity.class).setup().get();
        WebView web = (WebView) campo(a, "web");
        esperar(() -> shadowOf(web).getLastLoadedUrl() != null);
        assertEquals("http://127.0.0.1:8765/", shadowOf(web).getLastLoadedUrl());
        assertEquals(View.VISIBLE, web.getVisibility());
        assertTrue(web.getSettings().getUserAgentString().contains("PilotoPCApp/1.0.0"));
        AlertDialog d = (AlertDialog) ShadowDialog.getLatestDialog();
        assertNotNull("debería avisar de la app 99 que ofrece el PC", d);
        String msg = ((TextView) d.findViewById(android.R.id.message)).getText().toString();
        assertTrue(msg, msg.contains("9.9.9"));
        System.out.println("Aviso: " + msg.replace('\n', ' '));
    }

    @Test
    public void sinPcGuardadoLoBuscaEnLaWifiYLoRecuerda() throws Exception {
        MainActivity a = Robolectric.buildActivity(MainActivity.class).setup().get();
        TextView estado = (TextView) campo(a, "estado");
        assertTrue(estado.getText().toString().startsWith("Buscando tu PC"));
        WebView web = (WebView) campo(a, "web");
        esperar(() -> shadowOf(web).getLastLoadedUrl() != null);
        String url = shadowOf(web).getLastLoadedUrl();
        System.out.println("Encontrado por difusión: " + url + " (" + prefs.getString("nombre", "?") + ")");
        assertTrue(url, url.matches("http://[0-9.]+:8765/"));
        assertNotNull(prefs.getString("host", null));
    }

    @Test
    public void siElPcCambiaDeIpLoEncuentraPorSuNombre() throws Exception {
        String nombre = java.net.InetAddress.getLocalHost().getHostName();
        prefs.edit().putString("host", "127.0.0.9").putInt("puerto", 18799).putString("nombre", nombre).commit();
        MainActivity a = Robolectric.buildActivity(MainActivity.class).setup().get();
        WebView web = (WebView) campo(a, "web");
        esperar(() -> shadowOf(web).getLastLoadedUrl() != null);
        assertTrue(shadowOf(web).getLastLoadedUrl().endsWith(":8765/"));
        assertTrue(!"127.0.0.9".equals(prefs.getString("host", null)));
    }

    @Test
    public void elEnlaceDelQrEntraConElPin() throws Exception {
        Intent i = new Intent(Intent.ACTION_VIEW, Uri.parse("http://127.0.0.1:8765/?pin=123456"));
        ActivityController<MainActivity> c = Robolectric.buildActivity(MainActivity.class, i).setup();
        WebView web = (WebView) campo(c.get(), "web");
        esperar(() -> shadowOf(web).getLastLoadedUrl() != null);
        assertEquals("http://127.0.0.1:8765/?pin=123456", shadowOf(web).getLastLoadedUrl());
    }

    @Test
    public void direccionManualIncorrectaNoRompeYCorrectaConecta() throws Exception {
        MainActivity a = Robolectric.buildActivity(MainActivity.class).setup().get();
        TextView dir = (TextView) campo(a, "direccion");
        dir.setText("esto no es una dirección");
        llamar(a, "conectarManual");
        dir.setText("127.0.0.1:18799");
        llamar(a, "conectarManual");
        TextView estado = (TextView) campo(a, "estado");
        esperar(() -> estado.getText().toString().startsWith("No hay respuesta"));
        dir.setText("127.0.0.1");
        llamar(a, "conectarManual");
        WebView web = (WebView) campo(a, "web");
        esperar(() -> "http://127.0.0.1:8765/".equals(shadowOf(web).getLastLoadedUrl()));
    }

    @Test
    public void cambiarDePcDesdeElPanelOlvidaElPcYBuscaOtraVez() throws Exception {
        prefs.edit().putString("host", "127.0.0.1").putInt("puerto", 8765).putString("nombre", "PC-PRUEBA").commit();
        MainActivity a = Robolectric.buildActivity(MainActivity.class).setup().get();
        WebView web = (WebView) campo(a, "web");
        esperar(() -> shadowOf(web).getLastLoadedUrl() != null);
        Object puente = shadowOf(web).getJavascriptInterface("PilotoApp");
        assertNotNull(puente);
        Method m = puente.getClass().getMethod("cambiarPC");
        m.invoke(puente);
        shadowOf(Looper.getMainLooper()).idle();
        assertNull(prefs.getString("host", null));
        View busqueda = (View) campo(a, "vistaBusqueda");
        assertEquals(View.VISIBLE, busqueda.getVisibility());
    }

    // ------------------------------------------------------------------------------------------
    private static Object campo(Object o, String nombre) throws Exception {
        Field f = o.getClass().getDeclaredField(nombre);
        f.setAccessible(true);
        return f.get(o);
    }

    private static void llamar(Object o, String metodo) throws Exception {
        Method m = o.getClass().getDeclaredMethod(metodo);
        m.setAccessible(true);
        m.invoke(o);
        shadowOf(Looper.getMainLooper()).idle();
    }

    private static void esperar(BooleanSupplier condicion) throws InterruptedException {
        long fin = System.currentTimeMillis() + 15000;
        while (System.currentTimeMillis() < fin) {
            shadowOf(Looper.getMainLooper()).idle();
            if (condicion.getAsBoolean()) {
                return;
            }
            Thread.sleep(100);
        }
        throw new AssertionError("No pasó a tiempo");
    }
}
