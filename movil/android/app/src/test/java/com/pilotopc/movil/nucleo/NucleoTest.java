package com.pilotopc.movil.nucleo;

import static org.junit.Assert.assertArrayEquals;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

import org.json.JSONObject;
import org.junit.Test;

import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.List;
import java.util.Random;

/** Cifrado de la cita (con mensajes hechos por piloto/cita.py), QR de vinculación y PC guardados. */
public class NucleoTest {

    // Hechos con piloto/cita.py (clave = bytes 0..31)
    static final String TEMA = "pilotopc_temaDePrueba123456";
    static final String CLAVE = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8";
    static final String ANUNCIO = "p2.nFzS2K7Z0le2Zpe2jRU3u3BgnIiTBhbGBvjHll7so23JKBWdoRVZAKaUtGcFCPDcDeHU3wvjB-a-gJKvJ6iMZcjK10VfEzQ70lCsqfLnrZz3XA7HsHqIylpbariIte9FMdLcHjS1hAvn7oZ5zJ02oMkiZkp3BdLw-3dFwVjj-syqalHo-U4SrOusy59kxHA";
    static final String AVISO = "p2.ZAO_YbnA0Fn3zL_s-GlvpASVh6wJZmfcWX0Z_NsD_Pq49OX4oYS9JG2XNlVQ8fKTlf8bXJw09rcSHYHVy-cgN2GjkZy1I38FGKsp1PzB77O5NJcFf9gYQdVp2mIuG2HqNcSG8yYqi3BJ1fo9__0keNO_Qyvn6MiRYLF-KUgUNjrtwT97OEbEVOeP_cRU83K_K2Firo-xu2pO-E26IVb2nQX5olhhKlS1";
    static final String QR = "pilotopc://vincular#eyJ2IjoyLCJwYyI6ImFiYzEyMyIsIm5vbWJyZSI6IlBDLWRlLUFsZXgiLCJsYW4iOlsiaHR0cDovLzE5Mi4xNjguMS4yMDo4NzY1LyIsImphdmFzY3JpcHQ6YWxlcnQoMSkiXSwiY29kaWdvIjoiS2Q4c0oyIiwidGlwbyI6Im1vdmlsIiwidHVuIjoiaHR0cHM6Ly91bm8tZG9zLnRyeWNsb3VkZmxhcmUuY29tIiwiY2l0YSI6eyJ0IjoicGlsb3RvcGNfdGVtYURlUHJ1ZWJhMTIzNDU2IiwiayI6IkFBRUNBd1FGQmdjSUNRb0xEQTBPRHhBUkVoTVVGUllYR0JrYUd4d2RIaDgiLCJzIjoiaHR0cHM6Ly9udGZ5LnNoIn19";

    @Test
    public void base64IgualQueElDePython() {
        byte[] k = B64.descodificar(CLAVE);
        assertEquals(32, k.length);
        for (int i = 0; i < 32; i++) assertEquals(i, k[i]);
        assertEquals(CLAVE, B64.codificar(k));
        Random r = new Random(7);
        for (int n = 0; n < 70; n++) {
            byte[] b = new byte[n];
            r.nextBytes(b);
            String t = B64.codificar(b);
            assertFalse(t.contains("=") || t.contains("+") || t.contains("/"));
            assertArrayEquals(b, B64.descodificar(t));
            assertArrayEquals("también con relleno", b, B64.descodificar(t + "===".substring(0, (4 - t.length() % 4) % 4)));
        }
        assertArrayEquals("acepta el base64 normal", new byte[]{(byte) 0xfb, (byte) 0xff}, B64.descodificar("+/8="));
        for (String malo : new String[]{"a", "ab$c", "ñ"}) {
            try {
                B64.descodificar(malo);
                fail(malo);
            } catch (IllegalArgumentException e) {
                // bien
            }
        }
    }

    @Test
    public void descifraLoQuePublicaElPc() {
        byte[] k = B64.descodificar(CLAVE);
        JSONObject a = Cita.descifrar(k, TEMA, ANUNCIO);
        assertNotNull(a);
        assertEquals("abc123", a.optString("pc"));
        assertEquals("https://uno-dos.trycloudflare.com", Json.cadena(a, "url"));
        assertEquals(Arrays.asList("http://192.168.1.20:8765/"), Json.cadenas(a, "lan"));
        JSONObject av = Cita.descifrar(k, TEMA + "_av", AVISO);
        assertNotNull(av);
        assertEquals("Tarea hecha: ñandú ☀", av.optString("titulo"));
        assertEquals("Línea 1\nLínea 2", av.optString("texto"));
    }

    @Test
    public void noSeDejaEngañar() {
        byte[] k = B64.descodificar(CLAVE);
        assertNull("el tema es dato asociado: un anuncio no vale como aviso", Cita.descifrar(k, TEMA + "_av", ANUNCIO));
        byte[] otra = k.clone();
        otra[0] ^= 1;
        assertNull("otra clave", Cita.descifrar(otra, TEMA, ANUNCIO));
        char[] c = ANUNCIO.toCharArray();
        c[40] = c[40] == 'A' ? 'B' : 'A';
        assertNull("un carácter cambiado", Cita.descifrar(k, TEMA, new String(c)));
        assertNull(Cita.descifrar(k, TEMA, "p1." + ANUNCIO.substring(3)));
        assertNull(Cita.descifrar(k, TEMA, "p2."));
        assertNull(Cita.descifrar(k, TEMA, "p2.!!!"));
        assertNull(Cita.descifrar(k, TEMA, null));
        assertNull(Cita.descifrar(k, TEMA, "hola"));
    }

    @Test
    public void cifrarYDescifrar() throws Exception {
        byte[] k = B64.descodificar(CLAVE);
        JSONObject d = new JSONObject().put("pc", "x").put("texto", "¿Qué tal? 😀");
        String t1 = Cita.cifrar(k, TEMA, d);
        String t2 = Cita.cifrar(k, TEMA, d);
        assertTrue(t1.startsWith("p2."));
        assertFalse("nonce distinto cada vez", t1.equals(t2));
        assertEquals("¿Qué tal? 😀", Cita.descifrar(k, TEMA, t1).getString("texto"));
    }

    @Test
    public void citaDelQr() throws Exception {
        Cita c = Cita.de(new JSONObject().put("t", TEMA).put("k", CLAVE).put("s", "https://ntfy.sh/"));
        assertNotNull(c);
        assertEquals("https://ntfy.sh", c.servidor);
        assertEquals(TEMA + "_av", c.temaAvisos());
        assertEquals(TEMA, Cita.de(c.json()).tema);
        assertNotNull("ntfy de pruebas en este aparato", Cita.de(new JSONObject().put("t", TEMA).put("k", CLAVE).put("s", "http://127.0.0.1:18900")));
        assertNotNull("sin servidor: ntfy.sh", Cita.de(new JSONObject().put("t", TEMA).put("k", CLAVE)));
        assertNull("clave corta", Cita.de(new JSONObject().put("t", TEMA).put("k", "AAEC")));
        assertNull("tema raro", Cita.de(new JSONObject().put("t", "corto").put("k", CLAVE)));
        assertNull("tema con barra", Cita.de(new JSONObject().put("t", TEMA + "/../x").put("k", CLAVE)));
        assertNull("http a otro sitio no", Cita.de(new JSONObject().put("t", TEMA).put("k", CLAVE).put("s", "http://malo.com")));
        assertNull(Cita.de(null));
    }

    @Test
    public void mensajesDeNtfy() {
        List<Cita.Mensaje> l = Cita.mensajes("{\"id\":\"a\",\"time\":1,\"event\":\"open\"}\n"
                + "{\"id\":\"b\",\"time\":2,\"event\":\"message\",\"message\":\"p2.x\"}\n"
                + "basura\n\n{\"id\":\"c\",\"time\":3,\"event\":\"keepalive\"}\n"
                + "{\"id\":\"d\",\"time\":4,\"message\":\"sin evento\"}\n");
        assertEquals(2, l.size());
        assertEquals("b", l.get(0).id);
        assertEquals("p2.x", l.get(0).texto);
        assertEquals(4, l.get(1).time);
    }

    @Test
    public void qrDeVinculacion() throws Exception {
        Vinculo v = Vinculo.leer(QR);
        assertEquals("abc123", v.pc);
        assertEquals("PC-de-Alex", v.nombre);
        assertEquals("Kd8sJ2", v.codigo);
        assertEquals("solo direcciones http de verdad", Arrays.asList("http://192.168.1.20:8765"), v.lan);
        assertEquals("https://uno-dos.trycloudflare.com", v.tun);
        assertNotNull(v.cita);
        assertEquals(TEMA, v.cita.tema);
        assertTrue(Vinculo.pareceVinculo("  " + QR));
    }

    @Test
    public void qrQueNoValen() throws Exception {
        String[][] casos = {
                {"https://google.com", "no es de PilotoPC"},
                {"pilotopc://lanzador#abc", "otro ordenador"},
                {"pilotopc://vincular#%%%", "No pude leer"},
                {"pilotopc://vincular#" + B64.codificar("{\"v\":1,\"pc\":\"a\",\"codigo\":\"b\"}".getBytes(StandardCharsets.UTF_8)), "antiguo"},
                {"pilotopc://vincular#" + B64.codificar("{\"v\":2,\"pc\":\"a\"}".getBytes(StandardCharsets.UTF_8)), "falta"},
                {"pilotopc://vincular#" + B64.codificar("{\"v\":2,\"pc\":\"a\",\"codigo\":\"b\",\"tipo\":\"navegador\"}".getBytes(StandardCharsets.UTF_8)), "navegador"},
                {null, "no es de PilotoPC"},
        };
        for (String[] c : casos) {
            try {
                Vinculo.leer(c[0]);
                fail(c[0]);
            } catch (Vinculo.NoVale e) {
                assertTrue(e.getMessage(), e.getMessage().contains(c[1]));
            }
        }
        Vinculo sinTunel = Vinculo.leer("pilotopc://vincular#" + B64.codificar(
                "{\"v\":2,\"pc\":\"a\",\"codigo\":\"b\",\"tun\":\"http://inseguro.com\",\"lan\":[]}".getBytes(StandardCharsets.UTF_8)));
        assertNull("el túnel solo por https", sinTunel.tun);
        assertNull(sinTunel.cita);
    }

    @Test
    public void pcGuardados() throws Exception {
        Vinculo v = Vinculo.leer(QR);
        PcGuardado p = new PcGuardado(v.pc, "PC-de-Alex", "llave", "d1", v.cita, v.lan, v.tun);
        p.ultimaRuta = "http://192.168.1.20:8765";
        p.ultimoUso = 123;
        String json = PcGuardado.json(Arrays.asList(p));
        List<PcGuardado> l = PcGuardado.lista(json);
        assertEquals(1, l.size());
        PcGuardado q = l.get(0);
        assertEquals("llave", q.token);
        assertEquals(p.ultimaRuta, q.ultimaRuta);
        assertEquals(v.lan, q.lan);
        assertArrayEquals(v.cita.clave, q.cita.clave);
        assertEquals(123, q.ultimoUso);
        assertFalse("lo que ve el lanzador no lleva la llave", q.publico().toString().contains("llave"));
        assertTrue(PcGuardado.lista("{roto").isEmpty());
        assertTrue(PcGuardado.lista(null).isEmpty());
        assertTrue("sin llave no vale", PcGuardado.lista("{\"pcs\":[{\"pc\":\"a\"}]}").isEmpty());
    }

    @Test
    public void quePasaPorElProxyDelSistema() {
        for (String h : new String[]{"192.168.1.20", "10.0.0.5", "172.20.1.1", "127.0.0.1", "localhost", "pc.local", "[fe80::1]", "100.100.1.1"}) {
            assertTrue(h, Http.directo(h));
        }
        for (String h : new String[]{"ntfy.sh", "uno.trycloudflare.com", "8.8.8.8", "172.32.0.1", "192.169.0.1"}) {
            assertFalse(h, Http.directo(h));
        }
    }
}
