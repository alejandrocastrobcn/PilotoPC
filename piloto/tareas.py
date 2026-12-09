"""Tareas guardadas (tareas.json): instrucciones que quieres repetir a menudo."""
from __future__ import annotations

import json

from .config import RAIZ

ARCHIVO = RAIZ / "tareas.json"

EJEMPLOS = [
    {
        "nombre": "Ejemplo · Buscar el tiempo",
        "modo": "navegador",
        "instruccion": "Entra en https://duckduckgo.com, busca «tiempo en Madrid» y anota la temperatura actual "
                       "y el pronóstico para mañana.",
        "repeticiones": 1, "intervalo": 0, "url_inicial": "",
    },
    {
        "nombre": "Ejemplo · Abrir Bloc de notas y escribir",
        "modo": "escritorio",
        "instruccion": "Abre el Bloc de notas (notepad) y escribe: «Hola, soy PilotoPC y esta es la repetición {n}».",
        "repeticiones": 1, "intervalo": 0, "url_inicial": "",
    },
    {
        "nombre": "Ejemplo · Minecraft: madera y mesa",
        "modo": "minecraft",
        "instruccion": "Consigue 6 troncos de madera, craftea tablones, una mesa de trabajo y 4 palos. "
                       "Después ven hasta mí y dame la mesa de trabajo.",
        "repeticiones": 1, "intervalo": 0, "url_inicial": "",
    },
    {
        "nombre": "Ejemplo · Recargar una web cada 5 minutos",
        "modo": "navegador",
        "instruccion": "Mira la página y anota el titular principal que aparece arriba del todo.",
        "repeticiones": 12, "intervalo": 300, "url_inicial": "https://news.ycombinator.com",
    },
]


def cargar() -> list[dict]:
    if not ARCHIVO.exists():
        guardar(EJEMPLOS)
        return [dict(t) for t in EJEMPLOS]
    try:
        datos = json.loads(ARCHIVO.read_text(encoding="utf-8-sig"))
        return [t for t in datos if isinstance(t, dict) and t.get("nombre")]
    except (OSError, json.JSONDecodeError):
        return []


def guardar(tareas: list[dict]) -> None:
    ARCHIVO.write_text(json.dumps(tareas, indent=2, ensure_ascii=False), encoding="utf-8")


def buscar(tareas: list[dict], nombre: str) -> dict | None:
    nombre = (nombre or "").strip().lower()
    for t in tareas:
        if t["nombre"].lower() == nombre:
            return t
    for t in tareas:
        if nombre and nombre in t["nombre"].lower():
            return t
    return None


def poner(tareas: list[dict], tarea: dict) -> list[dict]:
    resto = [t for t in tareas if t["nombre"].lower() != tarea["nombre"].lower()]
    return resto + [tarea]
