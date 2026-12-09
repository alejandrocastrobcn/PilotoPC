package com.pilotopc.movil.nucleo;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.Closeable;
import java.io.IOException;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.util.LinkedHashSet;
import java.util.Set;

/**
 * Escucha los avisos de un PC en ntfy (tema de la cita + "_av"), aunque la app esté cerrada: el servicio de
 * avisos de la app lo tiene encendido. Cada aviso llega cifrado; solo se entregan los que se descifran con la
 * clave de ese PC y son suyos. Si se corta (sin cobertura, ntfy caído…) vuelve a conectar solo y, gracias a
 * «since», no se pierde nada de lo que llegó mientras tanto (ntfy guarda los mensajes 12 h).
 */
public final class OyenteAvisos implements Closeable {

    public interface Receptor {
        /** Un aviso del PC: {"pc","id","ts","tipo","titulo","texto","nivel", "envio"?}. */
        void aviso(JSONObject aviso);

        /** Para guardar por dónde se va (y no repetir avisos al volver a arrancar). */
        void visto(String idNtfy);

        /** Conectado o no (para el diagnóstico). */
        void conectado(boolean si);
    }

    private final Cita cita;
    private final String pc;
    private final Receptor receptor;
    private volatile String desde;
    private volatile boolean cerrado;
    private volatile HttpURLConnection actual;
    private final Set<String> vistos = new LinkedHashSet<>();
    private Thread hilo;
    /** Las pruebas lo acortan. */
    public long esperaMax = 60000;
    public int msLeer = 100000;          // ntfy manda «keepalive» cada 45 s

    /**
     * @param desde id del último mensaje visto (de ntfy); null = solo lo que llegue a partir de ahora
     */
    public OyenteAvisos(Cita cita, String pc, String desde, Receptor receptor) {
        this.cita = cita;
        this.pc = pc;
        this.receptor = receptor;
        this.desde = desde;
    }

    public synchronized void empezar() {
        if (hilo != null) return;
        if (desde == null || desde.isEmpty()) desde = String.valueOf(System.currentTimeMillis() / 1000);
        hilo = new Thread(this::bucle, "avisos-" + pc);
        hilo.setDaemon(true);
        hilo.start();
    }

    private void bucle() {
        long espera = 2000;
        while (!cerrado) {
            boolean recibio = false;
            try {
                recibio = escuchar();
            } catch (IOException | RuntimeException e) {
                // se cortó: reintentar
            }
            receptor.conectado(false);
            if (cerrado) return;
            espera = recibio ? 2000 : Math.min(esperaMax, espera * 2);
            try {
                Thread.sleep(espera);
            } catch (InterruptedException e) {
                return;
            }
        }
    }

    /** Una conexión larga con ntfy. true si llegó a conectar (para no esperar mucho antes de reintentar). */
    private boolean escuchar() throws IOException {
        String tema = cita.temaAvisos();
        URL u = new URL(cita.servidor + "/" + tema + "/json?since=" + URLEncoder.encode(desde, "UTF-8"));
        HttpURLConnection c = (HttpURLConnection) u.openConnection();
        actual = c;
        try {
            c.setConnectTimeout(15000);
            c.setReadTimeout(msLeer);
            c.setUseCaches(false);
            c.setRequestProperty("Accept", "application/x-ndjson");
            if (c.getResponseCode() != 200) throw new IOException("ntfy " + c.getResponseCode());
            receptor.conectado(true);
            try (BufferedReader r = Cita.lector(c.getInputStream())) {
                String l;
                while (!cerrado && (l = r.readLine()) != null) {
                    Cita.Mensaje m = Cita.mensaje(l);
                    if (m == null) continue;
                    if (!m.id.isEmpty()) {
                        desde = m.id;
                        receptor.visto(m.id);
                    }
                    JSONObject a = cita.descifrar(tema, m.texto);
                    if (a == null || !pc.equals(Json.cadena(a, "pc"))) continue;
                    String id = Json.cadena(a, "id", m.id);
                    synchronized (vistos) {
                        if (!vistos.add(id)) continue;
                        if (vistos.size() > 200) vistos.remove(vistos.iterator().next());
                    }
                    try {
                        receptor.aviso(a);
                    } catch (RuntimeException e) {
                        // un fallo al enseñarlo no debe cortar la escucha
                    }
                }
            }
            return true;
        } finally {
            actual = null;
            c.disconnect();
        }
    }

    public String desde() {
        return desde;
    }

    @Override
    public void close() {
        cerrado = true;
        HttpURLConnection c = actual;
        if (c != null) c.disconnect();
        Thread h = hilo;
        if (h != null) h.interrupt();
    }
}
