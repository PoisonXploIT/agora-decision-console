#!/usr/bin/env python3
"""mover_funciones.py - corta funciones de nivel superior de un JS y las mueve a otro fichero.

Herramienta determinista de la fase 2: el LLM no reescribe codigo, solo la ejecuta.

Uso:
    python tools/mover_funciones.py --origen agora_ui/app.js --destino agora_ui/js/util.js \
        --funciones esc,chip,confirmAction
    ... --simular   (imprime que moveria, no escribe nada)

Reglas:
- Una funcion de nivel superior empieza en la columna 0 con `function nombre(` o
  `async function nombre(`.
- El corte termina donde empieza la siguiente declaracion de nivel superior
  (funcion, `const`, `let`, `var` o un comentario de seccion `// ---`).
- Falla sin escribir nada si un nombre no aparece o aparece mas de una vez.
- Al acabar pasa `node --check` por los dos ficheros.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

DECL = re.compile(r"^(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(", re.M)
NEXT = re.compile(
    r"^(?:async\s+)?function\s+[A-Za-z_$][\w$]*\s*\(|"
    r"^(?:const|let|var)\s+[A-Za-z_$][\w$]*|"
    r"^//\s*---",
    re.M,
)


def _declaraciones(texto: str) -> dict[str, list[int]]:
    pos: dict[str, list[int]] = {}
    for m in DECL.finditer(texto):
        pos.setdefault(m.group(1), []).append(m.start())
    return pos


def _cortar(texto: str, inicio: int) -> tuple[int, int]:
    """Posiciones [inicio, fin) de la funcion que empieza en `inicio`."""
    fin = len(texto)
    for m in NEXT.finditer(texto, inicio + 1):
        fin = m.start()
        break
    return inicio, fin


def _extraer(origen: str, nombres: list[str]) -> tuple[str, list[str]]:
    decls = _declaraciones(origen)
    bloques: list[tuple[int, int, str]] = []
    for nombre in nombres:
        sitios = decls.get(nombre, [])
        if len(sitios) != 1:
            raise ValueError(
                f"{nombre!r}: encontrado {len(sitios)} veces (debe aparecer exactamente 1)"
            )
        inicio, fin = _cortar(origen, sitios[0])
        bloques.append((inicio, fin, nombre))
    nuevo = origen
    for inicio, fin, _ in sorted(bloques, key=lambda b: b[0], reverse=True):
        nuevo = nuevo[:inicio] + nuevo[fin:]
    trozos = []
    for inicio, fin, nombre in bloques:
        trozo = origen[inicio:fin].rstrip()
        trozos.append(trozo + "\n")
    return nuevo, trozos


def mover(origen: Path, destino: Path, nombres: list[str]) -> int:
    texto = origen.read_text(encoding="utf-8")
    try:
        nuevo, trozos = _extraer(texto, nombres)
    except ValueError as e:
        print(f"FALLO: {e}", file=sys.stderr)
        return 1
    dest_text = destino.read_text(encoding="utf-8") if destino.exists() else ""
    destino.write_text((dest_text.rstrip() + "\n\n" if dest_text.strip() else "") + "\n".join(trozos),
                       encoding="utf-8")
    origen.write_text(nuevo, encoding="utf-8")
    for f in (origen, destino):
        r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
        if r.returncode != 0:
            print(f"FALLO node --check {f}: {r.stderr.strip()}", file=sys.stderr)
            return 1
    return 0


def simular(origen: Path, nombres: list[str]) -> int:
    texto = origen.read_text(encoding="utf-8")
    try:
        _, trozos = _extraer(texto, nombres)
    except ValueError as e:
        print(f"FALLO: {e}", file=sys.stderr)
        return 1
    for nombre, trozo in zip(nombres, trozos):
        lineas = trozo.count("\n")
        print(f"moveria {nombre} ({lineas} lineas)")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="mover_funciones", description=__doc__)
    p.add_argument("--origen", required=True)
    p.add_argument("--destino", required=True)
    p.add_argument("--funciones", required=True, help="nombres separados por comas")
    p.add_argument("--simular", action="store_true", help="no escribe, solo informa")
    args = p.parse_args(argv)
    nombres = [n.strip() for n in args.funciones.split(",") if n.strip()]
    if args.simular:
        return simular(Path(args.origen), nombres)
    return mover(Path(args.origen), Path(args.destino), nombres)


if __name__ == "__main__":
    raise SystemExit(main())
