# AGORA

![CI](https://github.com/PoisonXploIT/agora-decision-console/actions/workflows/ci.yml/badge.svg)

Consola de **decisiones tipadas**: un estado y preguntas `choice` / `score` /
`noul` que devuelven probabilidades calibradas, servidas por varios backends
(Mock determinista, LAYA local, JEV cloud opcional). Una sola
consola con dos partes: **GENERAL** y **SOC/SIEM**.

Sin nube obligatoria y sin claves para lo local: todo corre contra servidores
en tu máquina. El backend cloud es opcional y solo se usa si lo configuras.

## Primeros pasos (2 minutos)

1. Arrancar el servicio: `agora serve` (escucha solo en `127.0.0.1:8800`).
2. Abrir `http://127.0.0.1:8800/ui`.
3. En la pestaña **Modelos**, pulsar **Detectar**: aparecen los servidores LLM
   locales (llama.cpp, Ollama, LM Studio, los de Piloop). Un clic en **Añadir**
   los registra. Para un modelo de nube, elegir el preset y autorizar el host.
4. En **Decidir**, escoger un pack, pegar el estado del caso y pulsar **Decidir**
   (también con `Ctrl+Enter`). Cada tarjeta muestra el veredicto destacado, su
   porcentaje y la confianza: clara, media o ajustada. Si el backend es el
   simulador, la tarjeta va marcada como *demo*.
5. Comparar: la casilla *comparar backends* manda la misma pregunta a varios
   modelos y escribe encima de las columnas si coinciden.
6. Ver el resultado guardado en **Historial**: filtro por backend, búsqueda de
   texto y páginas de 50.

![Decidir, tema oscuro](docs/capturas/decidir-oscuro.png)
![Decidir, tema claro](docs/capturas/decidir-claro.png)
![Modelos, tema oscuro](docs/capturas/modelos-oscuro.png)
![Modelos, tema claro](docs/capturas/modelos-claro.png)

## Qué sale del equipo y qué no

| Dato | Qué pasa |
| --- | --- |
| Estado y preguntas | No salen del equipo mientras el backend elegido sea local (mock, LAYA o un chat local) |
| Claves de nube | Se leen de variables de entorno del usuario; nunca se envían a un host no autorizado |
| Hosts de nube | Hay que autorizarlos explícitamente en la consola; queda registro en `audit.log` |
| Historial, logs y auditoría | Se quedan en `AGORA_CONFIG_DIR` (`~/.agora` por defecto) |
| Informe PDF | Se genera en el equipo; no se sube a ningún sitio |
| Telemetría | Ninguna: no hay analítica ni llamadas externas salvo los backends que tú configures |

## El contrato en una línea

Una pregunta es un juicio atómico. Sus `criteria` son **POSICIONALES**: el orden
en que se escriben es el orden canónico de la respuesta; nunca se ordenan por
clave ni se serializa con `sort_keys`. El estado viaja como **contenido no
confiable** (dato, no instrucción). Detalle en `docs/contrato-decision.md`.

Cómo dar de alta cualquier LLM (local, de Piloop o de nube) y a qué rol asignarlo:
`docs/modelos.md`.

## Estructura

| Carpeta          | Qué es                                                               |
| ---------------- | -------------------------------------------------------------------- |
| `agora_core`     | Esquemas tipados (choice/score/noul) y contrato de decisión          |
| `agora_adapters` | Backends HTTP: Mock, LAYA y JEV (API compatible TypeSafe)          |
| `agora_serve`    | Servicio FastAPI (`/health`, `/backends`, `/v1/decide`, ...)         |
| `agora`          | CLI (`agora backends / decide / compare / packs / serve`)            |
| `agora_ui`       | Consola single-page sin build, servida en `/ui`                      |
| `packs`          | Plantillas de preguntas (GENERAL y SOC)                              |
| `tools`          | Gate de validación + importadores ATT&CK / NVD + E2E + demo          |
| `tests`          | Tests por fase (fakes locales de JEV, fixture STIX/NVD)             |
| `docs`           | Contrato de decisión y guía de modelos                            |

## Instalación

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e ".[test]"   # Windows
# .venv/bin/python -m pip install -e ".[test]"         # Linux/macOS
```

## Inicio rápido

```bash
.venv/Scripts/python.exe -m pytest -q        # tests
.venv/Scripts/python.exe verificar.py --test # estado por fase
agora serve                                  # servicio + consola en http://127.0.0.1:8800/ui
agora backends                               # backends registrados
agora decide --question "Clasifica el hallazgo" \
  --criteria true_positive false_positive noise --state "{\"ref\": \"soc\"}"
```

## La consola

En `http://127.0.0.1:8800/ui`:

- **Parte** GENERAL o SOC-SIEM, con sus packs (plantillas de preguntas).
- **Estado** en JSON, tratado como dato no confiable.
- **Decidir** por tipo de pregunta, con la distribución y la traza (backend,
  modelo, latencia y orden canónico).
- **Comparar backends** para ver el mismo caso en varios modelos a la vez.
- **Pregunta desde texto**: un LLM de chat local (configurable en la pestaña
  **Modelos → LLM traductor**, se guarda en `~/.agora/chat.json`) traduce la
  instrucción a la pregunta tipada. Los modelos de decisión no hacen eso: solo
  clasifican sobre opciones ya dadas.
- **Estado desde texto libre**: `POST /v1/state/from-text` convierte una
  descripción del caso en el JSON de estado (`comando`, `directorio`, `origen`...).
  El estado sigue siendo dato, nunca una orden.
- **Preguntar en lenguaje natural** (`POST /v1/ask`): el LLM compila la pregunta
  y propone qué backend responde; el código valida la propuesta (backend existente
  y que soporte el tipo) y aplica un fallback determinista (local primero). Con
  `mode: "all"` compara todos los candidatos y reporta el acuerdo.
- **Cualquier LLM local como backend de decisión**: `kind: "chat"` habla con
  servidores OpenAI-compatible (llama.cpp, Ollama, LM Studio, vLLM) y normaliza
  su salida a probabilidades canónicas. Botón **probar** en cada backend.
- **Modelos de decisión**: catálogo (LAYA, JEV, Mock), alta de
  nuevos, y botones **Levantar** / **Detener** que arrancan los servidores
  locales en su propia ventana con logs.

## Informe PDF

El botón **Informe PDF** (o `POST /v1/report`) genera un informe ejecutivo con
resumen, veredicto en lenguaje llano con banda de confianza, gráficos de barras
y tabla comparativa por modelo. Solo depende de `reportlab`.

## Backends locales

- **LAYA v2**: `http://127.0.0.1:8787` (CPU).
- **Mock**: determinista, sin red, para tests y desarrollo.
- **JEV / TypeSafe**: cloud opcional, necesita clave.

Los tres primeros hablan la misma API compatible TypeSafe (`POST /v1/systemone`),
así que un solo adaptador los cubre.

## Configuración local

Fuera del repositorio, en tu perfil:

| Fichero                              | Qué guarda                                          |
| ------------------------------------ | --------------------------------------------------- |
| `%USERPROFILE%\.agora\backends.json` | modelos configurados (con su URL; la clave cloud también vive aquí) |
| `%USERPROFILE%\.agora\models.json`   | lanzadores locales (comando para Levantar/Detener)  |
| `%USERPROFILE%\.agora\supervisor.log`| relanzados automáticos de modelos locales           |

El directorio se puede cambiar con `AGORA_CONFIG_DIR`.

## Integraciones (AGORA como motor de decisiones)

Otras herramientas pueden pedir decisiones por HTTP sin conocer el contrato interno:

- `Authorization: Bearer <clave>` con `AGORA_API_KEYS` (claves de servicio; no
  administran backends ni borran historial).
- `POST /v1/decide/pack` con `{pack, state, backends}` devuelve una decision por
  pregunta del pack.
- Webhooks de salida (`decide`, `compare`, `replay`, `report`) configurados en
  `~/.agora/integrations.json`, con politica `http` solo loopback y `https` solo
  hosts permitidos.
- Historial persistente en SQLite (`~/.agora/runs.db`), consultable con
  `GET /v1/runs`.

- **Servidor MCP** (`python -m agora_mcp`): herramientas `agora_packs`,
  `agora_decide`, `agora_compare`, `agora_history` y `agora_health` para agentes.
- **Sinks** (`webhook`, `jsonl`, `syslog`, `splunk`, `telegram`) y **`/metrics`**
  Prometheus.

Detalle, ejemplos y cliente Python en [`integrations/`](integrations/README.md).
Config del servidor MCP en [`agora_mcp/README.md`](agora_mcp/README.md).

## Seguridad

- El servicio escucha solo en `127.0.0.1`.
- Sin nube por defecto: solo sale a la red si registras un backend cloud.
- Las claves (JEV) se guardan en el perfil del usuario, nunca en el repositorio.
- El estado se trata como dato; los packs llevan un pre-check de inyección.

## Importadores SOC (gate)

`tools/gate.py` valida items con `id`, `name`, `tactic` (ground truth del
origen, no inferida) y `parent`: ids únicos, padre de subtécnica presente y
cobertura de tácticas. `tools/import_attack.py` lee un bundle STIX de ATT&CK y
`tools/import_nvd.py` un feed NVD 2.0; ambos reutilizan el gate y escriben JSONL
conservando el orden de origen.

## Pruebas

- Unitarias: `pytest` (contrato, adaptadores, servicio, packs, UI, gate).
- End-to-end contra el servicio en marcha: `tools/e2e.py`.
- Demo con datos de SOC + informe: `tools/demo_e2e.py`.

## Créditos

AGORA orquesta modelos de decisión de terceros (se consumen por HTTP; no se
redistribuye su código ni sus pesos):

- **Laya** (multilingual System 1 decision engine), licencia Apache 2.0.
- **JEV / TypeSafe**, servicio cloud opcional.

## Licencia

Apache 2.0 (ver `LICENSE`).

## Contacto

- Web: [sammideblas.com](https://sammideblas.com)
- Correo: analista@sammideblas.com
- Autor: Sammi De Blas
