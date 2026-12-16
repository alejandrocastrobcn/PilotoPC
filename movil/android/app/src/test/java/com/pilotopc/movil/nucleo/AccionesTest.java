package com.pilotopc.movil.nucleo;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.After;
import org.junit.Before;
import org.junit.Test;

import java.io.IOException;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;

/**
 * El puente «PilotoApp»: qué puede pedir cada página y qué se filtra antes de llegar al teléfono.
 * No necesita ningún PC.
 */
public class AccionesTest {

    /** Teléfono de mentira: apunta todo lo que le piden. */
    static final class Apuntador implements Acciones.Nativo {
        final List<String> hecho = new CopyOnWriteArrayList<>();

        public void escanear(String id) {
            hecho.add("escanear " + id);
        }

        public void desbloquear() {
            hecho.add("desbloquear");
        }

        public void actualizar() {
            hecho.add("actualizar");
        }

        public void pantallaCompleta(boolean si, boolean horizontal) {
            hecho.add("pantallaCompleta " + si + " " + horizontal);
        }

        public void mantenerEncendida(boolean si) {
            hecho.add("mantenerEncendida " + si);
        }

        public String leerPortapapeles() {
            return null;
        }

        public void copiar(String texto) {
            hecho.add("copiar " + texto);
        }

        public void descargar(String url, String nombre) {
            hecho.add("descargar " + url + " " + nombre);
        }

        public void escuchar(String id) {
            hecho.add("escuchar " + id);
        }

        public void pararEscucha() {
            hecho.add("pararEscucha");
        }

        public void hablar(String texto) {
            hecho.add("hablar " + texto.length());
        }

        public void callar() {
            hecho.add("callar");
        }

        public boolean huella() {
            return true;
        }

        public boolean huellaPosible() {
            return true;
        }

        public void ponerHuella(boolean si) {
            hecho.add("huella " + si);
        }

        public boolean avisos() {
            return false;
        }

        public boolean avisosPermitidos() {
            return false;
        }

        public void ponerAvisos(boolean si) {
            hecho.add("avisos " + si);
        }

        public String version() {
            return "2.0.0";
        }

        public int versionCode() {
            return 20000;
        }

        public String espejoEstado() {
            return "{\"fase\":\"\"}";
        }

        public void espejoEmpezar() {
            hecho.add("espejoEmpezar");
        }

        public void espejoParar() {
            hecho.add("espejoParar");
        }

        public void espejoAccesibilidad() {
            hecho.add("espejoAccesibilidad");
        }

        public void espejoInfoApp() {
            hecho.add("espejoInfoApp");
        }
    }

    private Pasarela pasarela;
    private Apuntador nativo;
    private Acciones a;

    @Before
    public void montar() throws IOException {
        pasarela = new Pasarela(0, "secreto-de-prueba-0123456789", null, null, null);
        nativo = new Apuntador();
        a = new Acciones(null, pasarela, nativo);
    }

    @After
    public void desmontar() {
        pasarela.close();
    }

    @Test
    public void elLanzadorSoloVinculaEligeYOlvida() {
        for (String ruta : new String[]{"/_app", "/_app/", "/_app/index.html", "/_app/assets/x.js"}) {
            assertTrue(ruta, Acciones.permitido("vincular", ruta));
            assertTrue(ruta, Acciones.permitido("olvidar", ruta));
            assertTrue(ruta, Acciones.permitido("conectar", ruta));
            assertTrue(ruta, Acciones.permitido("desbloquear", ruta));
            assertTrue(ruta, Acciones.permitido("encender", ruta));
            assertFalse(ruta, Acciones.permitido("config", ruta));
            assertFalse(ruta, Acciones.permitido("descargar", ruta));
            assertFalse(ruta, Acciones.permitido("leerPortapapeles", ruta));
            assertFalse(ruta, Acciones.permitido("hablar", ruta));
        }
    }

    @Test
    public void laInterfazDelPcNoPuedeTocarLosPcGuardados() {
        for (String ruta : new String[]{"/", "/index.html", "/_appx/", "/app", "/assets/_app/x"}) {
            assertFalse(ruta, Acciones.permitido("vincular", ruta));
            assertFalse(ruta, Acciones.permitido("olvidar", ruta));
            assertFalse(ruta, Acciones.permitido("conectar", ruta));
            assertFalse(ruta, Acciones.permitido("anadir", ruta));
            assertFalse(ruta, Acciones.permitido("estado", ruta));
            assertFalse(ruta, Acciones.permitido("desbloquear", ruta));
            assertFalse(ruta, Acciones.permitido("encender", ruta));   // la página del PC no manda paquetes a la red
            assertTrue(ruta, Acciones.permitido("config", ruta));
            assertTrue(ruta, Acciones.permitido("olvidarEste", ruta));
            assertTrue(ruta, Acciones.permitido("cambiarPc", ruta));
            assertTrue(ruta, Acciones.permitido("descargar", ruta));
            // compartir la pantalla con el PC: la interfaz del PC lo pide, Android pregunta siempre
            assertTrue(ruta, Acciones.permitido("espejoEstado", ruta));
            assertTrue(ruta, Acciones.permitido("espejoEmpezar", ruta));
            assertTrue(ruta, Acciones.permitido("espejoParar", ruta));
            assertTrue(ruta, Acciones.permitido("espejoAccesibilidad", ruta));
            assertTrue(ruta, Acciones.permitido("espejoInfoApp", ruta));
        }
    }

    @Test
    public void elLanzadorNoCompartePantalla() {
        for (String ruta : new String[]{"/_app", "/_app/", "/_app/index.html"}) {
            assertFalse(ruta, Acciones.permitido("espejoEmpezar", ruta));
            assertFalse(ruta, Acciones.permitido("espejoEstado", ruta));
        }
    }

    @Test
    public void espejoLlegaAlTelefono() {
        assertEquals("{\"fase\":\"\"}", a.espejoEstado());
        a.espejoEmpezar();
        a.espejoAccesibilidad();
        a.espejoInfoApp();
        a.espejoParar();
        assertEquals("[espejoEmpezar, espejoAccesibilidad, espejoInfoApp, espejoParar]", nativo.hecho.toString());
    }

    @Test
    public void sinPaginaConocidaNadaVale() {
        assertFalse(Acciones.permitido("version", null));
        assertFalse(Acciones.permitido("config", null));
        assertFalse(Acciones.permitido("loQueSea", "/"));
        assertFalse(Acciones.permitido("loQueSea", "/_app/"));
        assertFalse(Acciones.permitido("getClass", "/"));
        assertFalse(Acciones.permitido("wait", "/_app/"));
    }

    @Test
    public void descargarSoloEnlacesDelPcAtravesDeLaPasarela() {
        String b = pasarela.base();
        a.descargar(b + "/api/archivos/d/abc", "foto.jpg");
        assertTrue("sin PC no se descarga nada", nativo.hecho.isEmpty());

        pasarela.destino(Pasarela.Destino.de("https://ejemplo.trycloudflare.com"));
        a.descargar("https://otro.sitio/virus.apk", "virus.apk");
        a.descargar("http://127.0.0.1:1/api/x", "x");
        a.descargar(b + "evil.com/x", "x");
        a.descargar(null, "x");
        assertTrue(nativo.hecho.toString(), nativo.hecho.isEmpty());

        a.descargar(b + "/api/archivos/d/abc?t=1", "../../mis:fotos/\u0007a*b?.jpg");
        assertEquals(1, nativo.hecho.size());
        assertEquals("descargar https://ejemplo.trycloudflare.com/api/archivos/d/abc?t=1 .._.._mis_fotos__a_b_.jpg",
                nativo.hecho.get(0));

        a.descargar(b + "/api/archivos/d/def", "   ");
        assertEquals("descargar https://ejemplo.trycloudflare.com/api/archivos/d/def archivo", nativo.hecho.get(1));
    }

    @Test
    public void idsDeEscanearYEscucharLimpios() {
        a.escanear("q_1-A");
        a.escanear("a'); alert(1); ('");
        a.escanear("");
        a.escanear(null);
        a.escuchar("v9");
        a.escuchar("x".repeat(41));
        assertEquals("[escanear q_1-A, escuchar v9]", nativo.hecho.toString());
    }

    @Test
    public void hablarRecortaTextosEnormes() {
        a.hablar("hola");
        a.hablar("x".repeat(10000));
        a.hablar(null);
        assertEquals("[hablar 4, hablar 4000]", nativo.hecho.toString());
    }

    @Test
    public void soloDosAjustesSeCambian() {
        a.cambiarAjusteApp("huella", false);
        a.cambiarAjusteApp("avisos", true);
        a.cambiarAjusteApp("otro", true);
        a.cambiarAjusteApp(null, true);
        assertEquals("[huella false, avisos true]", nativo.hecho.toString());
    }

    @Test
    public void portapapelesVacioNoEsNull() {
        assertEquals("", a.leerPortapapeles());
    }
}
