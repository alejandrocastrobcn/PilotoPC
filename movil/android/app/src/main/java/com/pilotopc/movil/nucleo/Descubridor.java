package com.pilotopc.movil.nucleo;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.HttpURLConnection;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.net.Proxy;
import java.net.SocketTimeoutException;
import java.net.URI;
import java.net.URISyntaxException;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Busca PilotoPC en la red local. Java puro (sin Android) para poder probarlo en un PC.
 *
 * 1) Difusión UDP "PILOTOPC?" al puerto 8766: el PC contesta con su nombre y puerto.
 * 2) Si nadie contesta (routers que bloquean difusiones), prueba las 254 direcciones de la subred.
 */
public final class Descubridor {
    public static final int PUERTO_UDP = 8766;
    public static final int PUERTO_WEB = 8765;

    private Descubridor() {
    }

    /** Un PC con PilotoPC encontrado. */
    public static final class Pc {
        public final String host;
        public final int puerto;
        public final String nombre;
        public final String version;
        public final int apkVersion;       // versionCode de la app Android que ofrece ese PC (0 = ninguna)
        public final String apkNombre;
        /** Identificador del PC (PilotoPC 2.0; "" en los antiguos). */
        public final String id;

        Pc(String host, int puerto, String nombre, String version, int apkVersion, String apkNombre) {
            this(host, puerto, nombre, version, apkVersion, apkNombre, "");
        }

        Pc(String host, int puerto, String nombre, String version, int apkVersion, String apkNombre, String id) {
            this.id = id == null ? "" : id;
            this.host = host;
            this.puerto = puerto;
            this.nombre = nombre == null || nombre.isEmpty() ? host : nombre;
            this.version = version == null ? "?" : version;
            this.apkVersion = apkVersion;
            this.apkNombre = apkNombre == null ? "" : apkNombre;
        }

        public String url() {
            return base() + "/";
        }

        /** «http://host:puerto» (sin barra final). */
        public String base() {
            String h = host.contains(":") && !host.startsWith("[") ? "[" + host + "]" : host;
            return "http://" + h + ":" + puerto;
        }

        public String clave() {
            return host + ":" + puerto;
        }

        @Override
        public String toString() {
            return nombre + " (" + host + ":" + puerto + ", v" + version + ")";
        }
    }

    // ------------------------------------------------------------ preguntar a una dirección ----

    /** ¿Hay un PilotoPC en host:puerto? Devuelve sus datos o null. */
    public static Pc hola(String host, int puerto, int msTimeout) {
        String json = get(host, puerto, "/api/hola", msTimeout);
        if (json != null) {
            Pc pc = desdeJson(json, host);
            if (pc != null) {
                return pc;
            }
        }
        // PilotoPC anterior a la 1.3 (sin /api/hola): reconocerlo por su manifiesto
        String manifiesto = json == null ? get(host, puerto, "/manifest.webmanifest", msTimeout) : null;
        if (manifiesto != null && manifiesto.contains("PilotoPC")) {
            return new Pc(host, puerto, host, "?", 0, "");
        }
        return null;
    }

    private static String get(String host, int puerto, String ruta, int msTimeout) {
        HttpURLConnection c = null;
        try {
            URL u = new URI("http", null, host, puerto, ruta, null, null).toURL();
            c = (HttpURLConnection) u.openConnection(Proxy.NO_PROXY);
            c.setConnectTimeout(msTimeout);
            c.setReadTimeout(msTimeout + 1500);
            c.setUseCaches(false);
            c.setInstanceFollowRedirects(false);
            if (c.getResponseCode() != 200) {
                return null;
            }
            return leer(c.getInputStream(), 64 * 1024);
        } catch (IOException | URISyntaxException | RuntimeException e) {
            return null;
        } finally {
            if (c != null) {
                c.disconnect();
            }
        }
    }

    private static String leer(InputStream in, int maximo) throws IOException {
        try (InputStream entrada = in) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[4096];
            int n;
            while ((n = entrada.read(buf)) > 0 && out.size() < maximo) {
                out.write(buf, 0, n);
            }
            return out.toString(StandardCharsets.UTF_8.name());
        }
    }

    // ------------------------------------------------------------------------ búsqueda ----

    /**
     * Busca PilotoPC en la WiFi. Tarda como mucho unos segundos.
     *
     * @param puertoExtra otro puerto a probar en el barrido además de 8765 (el que se usó la última vez)
     */
    public static List<Pc> buscar(int puertoExtra) {
        Map<String, Pc> encontrados = Collections.synchronizedMap(new LinkedHashMap<>());
        porDifusion(encontrados, 1600);
        if (encontrados.isEmpty()) {
            porBarrido(encontrados, puertoExtra, 6000);
        }
        synchronized (encontrados) {
            return new ArrayList<>(encontrados.values());
        }
    }

    public static void porDifusion(Map<String, Pc> encontrados, int msTotal) {
        byte[] mensaje = "PILOTOPC?".getBytes(StandardCharsets.UTF_8);
        try (DatagramSocket s = new DatagramSocket()) {
            s.setBroadcast(true);
            s.setSoTimeout(200);
            List<InetAddress> destinos = new ArrayList<>(direccionesDifusion());
            destinos.add(InetAddress.getByName("255.255.255.255"));
            long fin = System.currentTimeMillis() + msTotal;
            long proximoEnvio = 0;
            int envios = 0;
            byte[] buf = new byte[2048];
            while (System.currentTimeMillis() < fin) {
                if (envios < 3 && System.currentTimeMillis() >= proximoEnvio) {
                    for (InetAddress d : destinos) {
                        try {
                            s.send(new DatagramPacket(mensaje, mensaje.length, d, PUERTO_UDP));
                        } catch (IOException ignorado) {
                            // una interfaz sin difusión: probar las demás
                        }
                    }
                    envios++;
                    proximoEnvio = System.currentTimeMillis() + 500;
                }
                try {
                    DatagramPacket p = new DatagramPacket(buf, buf.length);
                    s.receive(p);
                    String json = new String(p.getData(), 0, p.getLength(), StandardCharsets.UTF_8);
                    Pc pc = desdeJson(json, p.getAddress().getHostAddress());
                    if (pc != null) {
                        encontrados.put(pc.clave(), pc);
                    }
                } catch (SocketTimeoutException esperar) {
                    // seguir escuchando hasta el final
                }
            }
        } catch (IOException ignorado) {
            // sin red: el barrido tampoco encontrará nada, pero no es un error
        }
    }

    static void porBarrido(Map<String, Pc> encontrados, int puertoExtra, int msTotal) {
        porBarrido(encontrados, puertoExtra, msTotal, redesLocales());
    }

    static void porBarrido(Map<String, Pc> encontrados, int puertoExtra, int msTotal, List<byte[]> redes) {
        Set<Integer> puertos = new LinkedHashSet<>();
        puertos.add(PUERTO_WEB);
        if (puertoExtra > 0) {
            puertos.add(puertoExtra);
        }
        List<String> objetivos = new ArrayList<>();
        for (byte[] red : redes) {
            for (int i = 1; i < 255; i++) {
                objetivos.add((red[0] & 255) + "." + (red[1] & 255) + "." + (red[2] & 255) + "." + i);
            }
        }
        if (objetivos.isEmpty()) {
            return;
        }
        ExecutorService hilos = Executors.newFixedThreadPool(48);
        for (String ip : objetivos) {
            for (int puerto : puertos) {
                hilos.execute(() -> {
                    Pc pc = hola(ip, puerto, 450);
                    if (pc != null) {
                        encontrados.put(pc.clave(), pc);
                    }
                });
            }
        }
        hilos.shutdown();
        try {
            hilos.awaitTermination(msTotal, TimeUnit.MILLISECONDS);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
        hilos.shutdownNow();
    }

    /** Direcciones de difusión de cada red (p. ej. 192.168.1.255). */
    static List<InetAddress> direccionesDifusion() {
        List<InetAddress> res = new ArrayList<>();
        for (InterfaceAddress a : direccionesIpv4()) {
            if (a.getBroadcast() != null) {
                res.add(a.getBroadcast());
            }
        }
        return res;
    }

    /** Los tres primeros bytes de cada red local /24 (de las WiFi/Ethernet privadas, no de VPN ni datos móviles). */
    static List<byte[]> redesLocales() {
        List<byte[]> res = new ArrayList<>();
        Set<String> vistas = new LinkedHashSet<>();
        for (InterfaceAddress a : direccionesIpv4()) {
            InetAddress ip = a.getAddress();
            if (!ip.isSiteLocalAddress() || a.getNetworkPrefixLength() > 30) {
                continue;
            }
            byte[] b = ip.getAddress();
            if (vistas.add((b[0] & 255) + "." + (b[1] & 255) + "." + (b[2] & 255))) {
                res.add(b);
            }
        }
        return res;
    }

    private static List<InterfaceAddress> direccionesIpv4() {
        List<InterfaceAddress> res = new ArrayList<>();
        try {
            for (NetworkInterface ni : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!ni.isUp() || ni.isLoopback()) {
                    continue;
                }
                for (InterfaceAddress a : ni.getInterfaceAddresses()) {
                    if (a.getAddress() instanceof Inet4Address) {
                        res.add(a);
                    }
                }
            }
        } catch (IOException | RuntimeException ignorado) {
            // sin interfaces de red
        }
        return res;
    }

    // ----------------------------------------------------------------------- utilidades ----

    /** Convierte lo que escribe el usuario ("192.168.1.50", "pc:8765", "http://pc:8765/?pin=1") en host y puerto. */
    public static String[] separarDireccion(String texto) {
        String t = texto == null ? "" : texto.trim();
        t = t.replaceFirst("(?i)^https?://", "");
        int barra = t.indexOf('/');
        if (barra >= 0) {
            t = t.substring(0, barra);
        }
        int q = t.indexOf('?');
        if (q >= 0) {
            t = t.substring(0, q);
        }
        if (t.isEmpty()) {
            return null;
        }
        String host = t;
        int puerto = PUERTO_WEB;
        int dosPuntos = t.lastIndexOf(':');
        if (dosPuntos > 0 && t.indexOf(':') == dosPuntos) {
            host = t.substring(0, dosPuntos);
            try {
                puerto = Integer.parseInt(t.substring(dosPuntos + 1));
            } catch (NumberFormatException e) {
                return null;
            }
            if (puerto <= 0 || puerto > 65535) {
                return null;
            }
        }
        if (!host.matches("[A-Za-z0-9._\\-\\[\\]:]+")) {
            return null;
        }
        return new String[]{host, String.valueOf(puerto)};
    }

    static Pc desdeJson(String json, String host) {
        if (json == null || !"PilotoPC".equals(texto(json, "app"))) {
            return null;
        }
        int puerto = numero(json, "puerto", PUERTO_WEB);
        return new Pc(host, puerto, texto(json, "nombre"), texto(json, "version"),
                numero(json, "versionCode", 0), texto(json, "versionName"), texto(json, "pc"));
    }

    private static String texto(String json, String clave) {
        Matcher m = Pattern.compile("\"" + clave + "\"\\s*:\\s*\"((?:\\\\.|[^\"\\\\])*)\"").matcher(json);
        if (!m.find()) {
            return null;
        }
        String s = m.group(1);
        StringBuilder out = new StringBuilder();
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '\\' && i + 1 < s.length()) {
                char n = s.charAt(++i);
                if (n == 'u' && i + 4 < s.length()) {
                    try {
                        out.append((char) Integer.parseInt(s.substring(i + 1, i + 5), 16));
                        i += 4;
                        continue;
                    } catch (NumberFormatException ignorado) {
                        out.append('u');
                        continue;
                    }
                }
                out.append(n == 'n' ? '\n' : n == 't' ? '\t' : n);
            } else {
                out.append(c);
            }
        }
        return out.toString();
    }

    private static int numero(String json, String clave, int defecto) {
        Matcher m = Pattern.compile("\"" + clave + "\"\\s*:\\s*(\\d+)").matcher(json);
        return m.find() ? Integer.parseInt(m.group(1)) : defecto;
    }
}
