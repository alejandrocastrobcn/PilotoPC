package arena;

/** Textos del campo de pruebas: inglés (estilo Hypixel) o español (estilo Universocraft). */
final class T {
    private T() {}

    static boolean es() { return Arena.ES; }

    static String t(String en, String es) { return es() ? es : en; }

    // --- lobby y menús
    static String menu() { return t("Game Menu", "Selector de juegos"); }
    static String brujula() { return t("§aGame Menu §7(Right Click)", "§aSelector de juegos §7(Clic derecho)"); }
    static String jugarOtra() { return t("§b§lPlay Again §7(Right Click)", "§b§lJugar de nuevo §7(Clic derecho)"); }
    static String volver() { return t("§c§lReturn to Lobby §7(Right Click)", "§c§lVolver al lobby §7(Clic derecho)"); }
    static String enviando(String srv) { return t("§aSending you to " + srv + "!", "§aEnviándote a " + srv + "..."); }
    static String seUne(String n, int a, int b) {
        return t("§7" + n + " §ehas joined (§b" + a + "§e/§b" + b + "§e)!", "§7" + n + " §ese ha unido (§b" + a + "§e/§b" + b + "§e)");
    }
    static String seVa(String n) { return t("§7" + n + " §ehas quit!", "§7" + n + " §eha salido"); }
    static String empiezaEn(int s) {
        return t("§eThe game starts in §c" + s + " §esecond" + (s == 1 ? "" : "s") + "!", "§e¡La partida empieza en §c" + s + " §esegundo" + (s == 1 ? "" : "s") + "!");
    }
    static String faltan() { return t("§cWe don't have enough players! Start cancelled.", "§c¡No hay suficientes jugadores! Inicio cancelado."); }
    static String modoDesconocido() { return t("§cUnknown game! Try /play bedwars_eight_one", "§c¡Juego desconocido! Prueba /play bedwars_eight_one"); }

    // --- Bedwars
    static String bwTitulo() { return t("§e§lBED WARS", "§e§lBEDWARS"); }
    static String bwInicio() {
        return t("§f§lBed Wars\n§e§lProtect your bed and destroy the enemy beds.\n§e§lUpgrade yourself and your team by collecting\n§e§lIron, Gold, Emerald and Diamond from generators\n§e§lto access powerful upgrades.",
                "§f§lBedWars\n§e§l¡Protege tu cama y destruye las camas enemigas!\n§e§lMejora tu equipo recogiendo hierro, oro,\n§e§lesmeraldas y diamantes de los generadores.");
    }
    static String camaRota(String eq, String quien) {
        return t("§f§lBED DESTRUCTION > " + eq + " Bed §7was destroyed by " + quien + "§7!", "§f§l¡CAMA DESTRUIDA! > §7La cama del equipo " + eq + " §7fue destruida por " + quien);
    }
    static String camaRotaTitulo() { return t("§c§lBED DESTROYED!", "§c§l¡CAMA DESTRUIDA!"); }
    static String camaRotaSub() { return t("§fYou will no longer respawn!", "§fYa no reaparecerás"); }
    static String tuCama() { return t("§cYou can't destroy your own bed!", "§c¡No puedes romper tu propia cama!"); }
    static String soloColocados() { return t("§cYou can only break blocks placed by a player!", "§c¡Solo puedes romper bloques colocados por jugadores!"); }
    static String aquiNo() { return t("§cYou can't place blocks here!", "§c¡No puedes colocar bloques aquí!"); }
    static String muerto() { return t("§c§lYOU DIED!", "§c§l¡HAS MUERTO!"); }
    static String reapareces(int s) { return t("§eYou will respawn in §c" + s + " §eseconds!", "§eReaparecerás en §c" + s + " §esegundos"); }
    static String reaparecido() { return t("§eYou have respawned!", "§eHas reaparecido"); }
    static String eliminadoEq(String eq) {
        return t("§f§lTEAM ELIMINATED > " + eq + " Team §chas been eliminated!", "§f§lEQUIPO ELIMINADO > §cEl equipo " + eq + " §cha sido eliminado");
    }
    static String asesinado(String v, String k) { return t(v + " §7was killed by " + k + "§7.", v + " §7fue asesinado por " + k + "§7."); }
    static String alVacioPor(String v, String k) { return t(v + " §7was knocked into the void by " + k + "§7.", v + " §7fue empujado al vacío por " + k + "§7."); }
    static String alVacio(String v) { return t(v + " §7fell into the void.", v + " §7se cayó al vacío."); }
    static String murio(String v) { return t(v + " §7died.", v + " §7murió."); }
    static String finalKill() { return t(" §b§lFINAL KILL!", " §b§l¡ASESINATO FINAL!"); }
    static String victoria() { return t("§6§lVICTORY!", "§6§l¡VICTORIA!"); }
    static String finPartida() { return t("§c§lGAME OVER!", "§c§l¡FIN DE LA PARTIDA!"); }
    static String empate() { return t("§e§lDRAW!", "§e§l¡EMPATE!"); }
    static String ganador(String eq) { return t("§eWinner §7- " + eq, "§eGanador §7- " + eq); }
    static String diamante(int tier, String tiempo) { return t("§fDiamond " + romano(tier) + " in §a" + tiempo, "§fDiamantes " + romano(tier) + " en §a" + tiempo); }
    static String genMejorado(boolean diam, int tier) {
        return diam ? t("§bDiamond Generators §ehave been upgraded to Tier §c" + romano(tier), "§eLos generadores de §bdiamantes §ehan subido a nivel §c" + romano(tier))
                : t("§2Emerald Generators §ehave been upgraded to Tier §c" + romano(tier), "§eLos generadores de §2esmeraldas §ehan subido a nivel §c" + romano(tier));
    }
    static String apareceEn(int s) { return t("§eSpawns in §c" + s + " §eseconds", "§eAparece en §c" + s + " §esegundos"); }
    static String kills() { return t("Kills", "Asesinatos"); }
    static String finales() { return t("Final Kills", "Finales"); }
    static String camas() { return t("Beds Broken", "Camas rotas"); }
    static String tu() { return t("YOU", "TÚ"); }

    // --- tienda
    static String tiendaHolo() { return t("§bITEM SHOP", "§a§lTIENDA"); }
    static String mejorasHolo() { return t("§bTEAM UPGRADES", "§b§lMEJORAS"); }
    static String clicDerecho() { return t("§e§lRIGHT CLICK", "§e§lCLIC DERECHO"); }
    static String compraRapida() { return t("Quick Buy", "Compra rápida"); }
    static String mejorasTitulo() { return t("Upgrades & Traps", "Mejoras y trampas"); }
    static String coste(int n, String moneda) { return t("§7Cost: " + colorMoneda(moneda) + n + " " + nombreMoneda(moneda, n), "§7Coste: " + colorMoneda(moneda) + n + " " + nombreMoneda(moneda, n)); }
    static String clicComprar() { return t("§eClick to purchase!", "§e¡Clic para comprar!"); }
    static String comprado(String que) { return t("§aYou purchased §6" + que, "§aHas comprado §6" + que); }
    static String yaTienes() { return t("§cYou already have this item!", "§c¡Ya tienes este objeto!"); }
    static String noTienes(String moneda, int falta) {
        return t("§cYou don't have enough " + nombreMoneda(moneda, 2) + "! Need " + falta + " more!", "§c¡No tienes suficiente " + nombreMoneda(moneda, 1) + "! Te faltan " + falta);
    }
    static String mejoraComprada(String quien, String que) { return t("§a" + quien + " purchased §6" + que, "§a" + quien + " ha comprado §6" + que); }

    static String nombreMoneda(String m, int n) {
        switch (m) {
            case "iron": return t("Iron", "Hierro");
            case "gold": return t("Gold", "Oro");
            case "diamond": return t(n == 1 ? "Diamond" : "Diamonds", n == 1 ? "Diamante" : "Diamantes");
            default: return t(n == 1 ? "Emerald" : "Emeralds", n == 1 ? "Esmeralda" : "Esmeraldas");
        }
    }

    static String colorMoneda(String m) {
        switch (m) {
            case "iron": return "§f";
            case "gold": return "§6";
            case "diamond": return "§b";
            default: return "§2";
        }
    }

    // --- Skywars
    static String swTitulo() { return t("§e§lSKYWARS", "§e§lSKYWARS"); }
    static String jaulasEn(int s) { return t("§eCages open in: §c" + s + "s", "§eLas jaulas se abren en: §c" + s + "s"); }
    static String swInicio() {
        return t("§f§lSkyWars\n§e§lGather resources and equipment on your\n§e§lisland in order to eliminate every other player.\n§e§lGo to the center island for special chests\n§e§lwith special items!",
                "§f§lSkyWars\n§e§l¡Consigue recursos y equipo en tu isla\n§e§ly elimina al resto de jugadores!\n§e§lEn la isla del centro hay cofres especiales.");
    }
    static String rellenado() { return t("§eAll chests have been refilled!", "§e¡Los cofres se han rellenado!"); }
    static String siguiente() { return t("§fNext Event:", "§fPróximo evento:"); }
    static String relleno(String t) { return t("§aRefill " + t, "§aRelleno " + t); }
    static String quedan(int n) { return t("§fPlayers left: §a" + n, "§fJugadores restantes: §a" + n); }
    static String mapa() { return t("§fMap: §aPrueba", "§fMapa: §aPrueba"); }
    static String modo(boolean insane) { return t("§fMode: §a" + (insane ? "Insane" : "Normal"), "§fModo: §a" + (insane ? "Insano" : "Normal")); }
    static String eliminado() { return t("§c§lYOU DIED! §7You are now a spectator!", "§c§l¡HAS MUERTO! §7Ahora eres espectador"); }

    // --- party y registro
    static String invitado(String lider) {
        return t("§9-----------------------------------------------------\n§b" + lider + " §ehas invited you to join their party!\n§eYou have §c60 §eseconds to accept. §6Click here to join!\n§9-----------------------------------------------------",
                "§9-----------------------------------------------------\n§b" + lider + " §ete ha invitado a su party. Usa §b/party accept " + lider + "\n§9-----------------------------------------------------");
    }
    static String unidoParty(String lider) { return t("§eYou joined §b" + lider + "'s §eparty!", "§eTe has unido a la party de §b" + lider); }
    static String registrate() { return t("§cPlease register with /register <password> <password>", "§cRegístrate con: /register <contraseña> <contraseña>"); }
    static String inicia() { return t("§cPlease log in with /login <password>", "§cInicia sesión con: /login <contraseña>"); }
    static String registrado() { return t("§aSuccessfully registered!", "§a¡Te has registrado correctamente!"); }
    static String logueado() { return t("§aSuccessfully logged in!", "§a¡Has iniciado sesión!"); }
    static String claveMal() { return t("§cWrong password!", "§c¡Contraseña incorrecta!"); }

    static String romano(int n) {
        String[] r = {"0", "I", "II", "III", "IV", "V"};
        return n >= 0 && n < r.length ? r[n] : String.valueOf(n);
    }
}
