package com.pilotopc.movil.nucleo;

import java.io.ByteArrayOutputStream;

/** base64url sin relleno (y acepta el normal, con o sin «=»). Propio porque java.util.Base64 pide Android 8. */
public final class B64 {
    private static final char[] ABC = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_".toCharArray();
    private static final int[] VALOR = new int[128];

    static {
        java.util.Arrays.fill(VALOR, -1);
        for (int i = 0; i < ABC.length; i++) VALOR[ABC[i]] = i;
        VALOR['+'] = 62;
        VALOR['/'] = 63;
    }

    private B64() {
    }

    public static String codificar(byte[] b) {
        StringBuilder s = new StringBuilder((b.length * 4 + 2) / 3);
        int i = 0;
        for (; i + 2 < b.length; i += 3) {
            int n = (b[i] & 255) << 16 | (b[i + 1] & 255) << 8 | (b[i + 2] & 255);
            s.append(ABC[n >> 18]).append(ABC[n >> 12 & 63]).append(ABC[n >> 6 & 63]).append(ABC[n & 63]);
        }
        int resto = b.length - i;
        if (resto == 1) {
            int n = (b[i] & 255) << 16;
            s.append(ABC[n >> 18]).append(ABC[n >> 12 & 63]);
        } else if (resto == 2) {
            int n = (b[i] & 255) << 16 | (b[i + 1] & 255) << 8;
            s.append(ABC[n >> 18]).append(ABC[n >> 12 & 63]).append(ABC[n >> 6 & 63]);
        }
        return s.toString();
    }

    /** @throws IllegalArgumentException si no es base64. */
    public static byte[] descodificar(String t) {
        String s = t == null ? "" : t.trim();
        int fin = s.length();
        while (fin > 0 && s.charAt(fin - 1) == '=') fin--;
        if (fin % 4 == 1) throw new IllegalArgumentException("base64 roto");
        ByteArrayOutputStream out = new ByteArrayOutputStream(fin * 3 / 4);
        int acum = 0;
        int bits = 0;
        for (int i = 0; i < fin; i++) {
            char c = s.charAt(i);
            int v = c < 128 ? VALOR[c] : -1;
            if (v < 0) throw new IllegalArgumentException("base64 roto");
            acum = acum << 6 | v;
            bits += 6;
            if (bits >= 8) {
                bits -= 8;
                out.write(acum >> bits & 255);
            }
        }
        return out.toByteArray();
    }
}
