"""Guardián de los textos de la interfaz (A0-03).

Comprueba que la consola no usa flechas en texto visible, no escribe "pesta "
sin letra, y no mete `style="` inline (la CSP lo prohíbe desde A1-09).

Desde la tarea A4-06 (tanda 5) el test pasa: se quitó el xfail.

R-02 (tanda 6) amplía el guardián: también falla si una palabra que lleva
tilde en español de España aparece sin ella en un texto visible.
"""
from __future__ import annotations

import re
from pathlib import Path

UI = Path(__file__).resolve().parent.parent / "agora_ui"
FLECHA = re.compile(r"->|=>")
LITERAL_CON_FLECHA = re.compile(r"""("[^"]*?->[^"]*?"|'[^']*?->[^']*?')""")

# Palabras de la interfaz que deben llevar tilde. La lista es la del plan
# (sección 3, regla 11) más las que aparecieron en la revisión de Claude.
SIN_TILDE = re.compile(
    r"\b(instruccion|decision|codigo|linea|lineas|todavia|tambien|configuracion|"
    r"investigacion|integracion|canonico|canonica|sesion|pagina|paginas|boton|"
    r"botones|aqui|valido|valida|caido|legitimo|accion|auditoria|ejecutara|"
    r"enviara|incluiria|ultimo|ultima|unico|unica|exito|numero|analisis)\b",
    re.I,
)

# Literales de JS: dobles, simples y de plantilla.
LITERALES = re.compile(r"""("[^"\n]*"|'[^'\n]*'|`[^`]*`)""")
INTERPOLACION = re.compile(r"\$\{[^{}]*\}")
ETIQUETA = re.compile(r"<[^>]*>")
# Un literal con identificador (selector, nombre de clase, url) no es texto visible.
ES_IDENTIFICADOR = re.compile(r"[#./-]|\\n")


def _texto_visible_html(html: str) -> str:
    return re.sub(r"<script[\s\S]*?</script>", "", html)


def _limpiar(texto: str) -> str:
    return ETIQUETA.sub(" ", INTERPOLACION.sub(" ", texto))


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

    # R-02: tildes en el HTML visible (texto entre etiquetas y atributos de ayuda).
    trozos = re.findall(r"(?:title|placeholder|aria-label)=\"([^\"]*)\"", html)
    trozos += re.findall(r">([^<>]{2,})<", _texto_visible_html(html))
    for trozo in trozos:
        for m in SIN_TILDE.finditer(trozo):
            problemas.append(f'index.html: {m.group(0)!r} sin tilde en {trozo[:60]!r}')

    for js in sorted(UI.rglob("*.js")):
        texto = js.read_text(encoding="utf-8")
        for m in LITERALES.finditer(texto):
            literal = m.group(0)
            if ES_IDENTIFICADOR.search(literal):
                continue
            limpio = _limpiar(literal)
            for w in SIN_TILDE.finditer(limpio):
                problemas.append(f"{js.name}: {w!r} sin tilde en {literal[:60]!r}")
        if 'style="' in texto:
            problemas.append(f'{js.name}: style=" en plantilla')
    return problemas


def test_textos_de_la_ui_sin_flechas_ni_inline():
    assert not _problemas(), "\n".join(_problemas())
