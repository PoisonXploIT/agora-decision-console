"""Guardian de los textos de la interfaz (A0-03).

Comprueba que la consola no usa flechas en texto visible, no escribe "pesta "
sin letra, y no mete `style="` inline (la CSP lo prohibe desde A1-09).

Está marcado xfail hasta la tarea A4-06, que arregla los textos: hoy debe fallar
para dejar constancia de lo que hay que corregir.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

UI = Path(__file__).resolve().parent.parent / "agora_ui"
FLECHA = re.compile(r"->|=>")
LITERAL_CON_FLECHA = re.compile(r"""("[^"]*?->[^"]*?"|'[^']*?->[^']*?')""")


def _texto_visible_html(html: str) -> str:
    return re.sub(r"<script[\s\S]*?</script>", "", html)


def _problemas() -> list[str]:
    problemas: list[str] = []
    html = (UI / "index.html").read_text(encoding="utf-8")
    visible = _texto_visible_html(html)
    for m in FLECHA.finditer(visible):
        problemas.append(f"index.html: flecha {m.group(0)!r} en texto visible")
    if "pesta " in visible:
        problemas.append('index.html: "pesta " sin letra')
    if 'style="' in html:
        problemas.append('index.html: style=" inline')
    for js in sorted(UI.rglob("*.js")):
        texto = js.read_text(encoding="utf-8")
        for m in LITERAL_CON_FLECHA.finditer(texto):
            problemas.append(f"{js.name}: flecha en literal {m.group(0)[:40]!r}")
        if 'style="' in texto:
            problemas.append(f'{js.name}: style=" en plantilla')
    return problemas


@pytest.mark.xfail(strict=False, reason="se arregla en fase 4")
def test_textos_de_la_ui_sin_flechas_ni_inline():
    assert not _problemas(), "\n".join(_problemas())
