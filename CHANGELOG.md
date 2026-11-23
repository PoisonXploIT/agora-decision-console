# CHANGELOG

Registro del plan de salto profesional (2026-11-21). Una linea por tarea; la fecha
es la del commit. Etiquetas de referencia: `antes-plan-2026-11-21` (estado previo
al plan), `antes-tanda5-2026-11-23`, `fase3b-cerrada`, `fase4-cerrada` y
`fase5-cerrada` (autocomprobaciones de puerta superadas). La etiqueta `v0.1.0`
la crea el ejecutor sobre el HEAD limpio y la publica Sammi (tarea A6-07).

## Fase 0 - red de seguridad
- A0-02 (2026-11-22, commit b32e2f4): banco.py compactado (docstring y llamadas multilinea)
- A0-02 (2026-11-22, commit 43e36e4): banco de pruebas de AGORA en el puerto 8821 (arrancar/parar, config temporal, sin claves de nube)
- A0-03 (2026-11-22, commit 9bc243c): guardian de textos de la UI (xfail hasta la fase 4)
- BASE-00 (2026-11-22, commit 47d2507): ruff de partida limpio (os sin usar en questions.py, assert concreto en test_chat_ask)

## Fase 1 - privacidad y seguridad
- A1-01 (2026-11-22, commit 89db770): el motivo del enrutado avisa cuando se descarta la nube
- A1-01 (2026-11-22, commit 98d8675): el enrutado automatico de /v1/ask nunca elige un backend de nube
- A1-02 (2026-11-22, commit 2175c3e): tests de que /v1/ask no sale a la nube sin pedirla
- A1-03 (2026-11-22, commit 62f7e41): las decisiones contra la nube exigen la cabecera X-AGORA-Cloud-OK
- A1-04 (2026-11-22, commit 9354ae8): tests del consentimiento de nube en /v1/decide y /v1/decide/compare
- A1-05 (2026-11-22, commit 0fd8e86): dialogo de consentimiento de nube en la consola
- A1-06 (2026-11-22, commit 29d858e): si no hay backend local real, el select cae en la demo
- A1-06 (2026-11-22, commit 7ccbfee): el select de backend abre en local real y la demo va al final
- A1-07 (2026-11-22, commit 1df1aee): fuera los style= de las barras (clase barra-fill + ancho por CSSOM)
- A1-08 (2026-11-22, commit efbb763): clases .barra-fill y .w-num en styles.css; #c-timeout pasa a class="mono w-num"
- A1-09 (2026-11-22, commit 51f472d): CSP sin unsafe-inline
- A1-10 (2026-11-22, commit 97da95e): requirements.lock y auditoria de dependencias en CI

## Fase 1c - retirar Eikos
- E-01 (2026-11-22, commit 2186448): fuera el adaptador de Eikos, sus tests, el servidor falso y su guia
- E-02 (2026-11-22, commit 6fe9c41): fase F10 retirada de verificar.py y de FASES.md
- E-03 (2026-11-22, commit a9810ba): fuera Eikos-4B y el LLM de chat :8099 del catalogo del servidor
- E-04 (2026-11-22, commit 9b219b1): menciones de Eikos fuera de comentarios, docstrings y el scan de chat
- E-05 (2026-11-22, commit 02dc74c): fuera Eikos de los textos de la consola (y LAYAA pasa a LAYA)
- E-06 (2026-11-22, commit 03e9d77): fuera Eikos de README, contrato, pyproject y e2e; CHANGELOG con la retirada

## Fase 1d - correcciones de la puerta P1
- C-01 (2026-11-22, commit 1624de0): _resolve_backends elige backends sin nube implicita
- C-02 (2026-11-22, commit 14fb28b): report, compare, pack y replay usan _resolve_backends y piden consentimiento de nube (ask lo exige cuando la peticion trae estado)
- C-03 (2026-11-22, commit 8f4dbf7): tests de la regla unica de nube (pack, report, compare, replay y ask)
- C-04 (2026-11-22, commit 4ad7992): la cabecera de consentimiento cubre ask, report y runs
- C-04b (2026-11-23, commit 9284fbb): el consentimiento de nube se recuerda tambien en las rutas del traductor
- C-05 (2026-11-22, commit 315c69c): el informe PDF pide consentimiento de nube y avisa si se cancela

## Fase 1e - correcciones de la puerta P1c
- D-01 (2026-11-22, commit 61a01d7): /v1/ask pide consentimiento de nube aunque no haya estado (test de A1-02 con cabecera)
- D-02 (2026-11-22, commit 1bbceb3): los backends chat locales vuelven a contar por defecto en _resolve_backends
- D-03 (2026-11-22, commit 638396d): (ajuste): privacidad 'cloud' del traductor cuenta como nube
- D-03 (2026-11-22, commit bbf3805): _require_translator_consent en ask, questions/from-text y state/from-text
- D-04 (2026-11-22, commit 3dd91f0): tests del traductor por backend y de su consentimiento de nube

## Fase 2 - partir app.js
- A2-01 (2026-11-22, commit 6fd6dc2): ruff limpio en la herramienta y su test
- A2-01 (2026-11-22, commit af4c26c): herramienta determinista para mover funciones de app.js, con tests
- A2-02 (2026-11-22, commit 4dda56a): la consola carga los scripts por vista (js/*.js con defer, v21)
- A2-03 (2026-11-22, commit 431d3ff): funciones de utilidad a js/util.js
- A2-04 (2026-11-22, commit 79bef49): jsonFetch a js/api.js
- A2-05 (2026-11-22, commit f4c5d89): funciones de la vista Modelos a js/modelos.js
- A2-06 (2026-11-22, commit fe6a26c): funciones de la vista Decidir a js/decidir.js
- A2-07 (2026-11-22, commit c21a573): , A2-08 y A2-09: historial, integraciones e informe a sus ficheros
- A2-09 (2026-11-22, commit 42ee6c3): el arranque (listeners y init) queda en app.js; aplicarAnchos a util.js
- A2-10 (2026-11-22, commit 3a5408b): el test de carga lee app.js y todos los js referenciados

## Fase 3 - sistema de diseno
- A3-01 (2026-11-22, commit 4b0ae7a): (ajuste): el acento de los dos temas cumple 4.5:1 tambien usado como texto
- A3-01 (2026-11-22, commit 858aa7f): tokens de diseno con tema claro y oscuro, contraste medido
- A3-01b (2026-11-22, commit 2e8b246): nube en violeta y token borde-control para campos y selects
- A3-02 (2026-11-22, commit defe4e2): se cargan tokens.css y se declaran los dos temas
- A3-02b (2026-11-22, commit e3fe977): color-scheme vuelve a dark hasta que los estilos usen los tokens
- A3-03 (2026-11-22, commit 071b86a): las variables de styles.css se aliasan a los tokens y el fondo pasa a ser liso
- A3-04 (2026-11-22, commit 86cd9c1): cabecera mas baja y titulo sin degradado
- A3-05 (2026-11-22, commit d00ed75): paneles sin degradado ni sombra pesada y titulos en tipo de frase
- A3-06 (2026-11-22, commit bc9f4f5): campos y selects con fuente de interfaz, borde de control y foco del acento
- A3-07 (2026-11-22, commit 1d668c6): jerarquia de botones con acento liso, alto 36px y estado disabled
- A3-07b (2026-11-22, commit b54ec8c): los botones ghost recuperan borde de control y fondo al pasar el raton
- A3-08 (2026-11-22, commit 9656e26): chips con punto de estado y tarjetas con radio del token
- A3-08b (2026-11-22, commit 0db07eb): tokens en preguntas, barras de probabilidad y comparador
- A3-08c (2026-11-22, commit def42b7): tokens en traza, registro, modelos, tablas, salto y titulo de movil
- A3-09 (2026-11-22, commit c253b84): conmutador de tema en la cabecera y color-scheme por bloque
- A3-09b (2026-11-23, commit bcc3d4c): el tema se aplica desde js/tema.js en el head, con try/catch y boton con nombre accesible

## Fase 3b - modelos locales y de nube
- B-01 (2026-11-22, commit 1688cde): catalogo de proveedores como datos (providers.py)
- B-02 (2026-11-22, commit 59d3c62): tests del catalogo y la deteccion; el falso OpenAI responde /v1/models
- B-03 (2026-11-22, commit 9802ddf): el catalogo sale de providers.py y se anaden /v1/providers/presets y /v1/providers/detect
- B-04 (2026-11-22, commit 27df5ff): y B-05 correccion: un chat de host remoto se declara nube, la clave del preset se busca por host y los presets dicen si su clave existe (sin el valor)
- B-04 (2026-11-22, commit a366fdd): y B-05: clave de los backends chat desde el entorno; /backends informa del origen de la clave sin el valor
- B-06 (2026-11-22, commit 7f93ff5): correccion: la clave de servicio sigue rechazada por el gate (401); la ruta conserva su 403 defensivo
- B-06 (2026-11-22, commit 25808c2): allowlist de nube ampliable desde la UI (hosts_api.json 0600) y 403 a la clave de servicio en rutas de consola
- B-07 (2026-11-22, commit 0fcab71): GET y POST /v1/providers/hosts con confirmacion y registro en audit.log
- B-08 (2026-11-22, commit be5ebfe): lanzador honesto (ok/no_encontrado/sin_lanzador), 409 al arrancar sin lanzador y servidores de Piloop con VRAM y GPU compartida
- B-08b (2026-11-23, commit ac5329b): /catalog devuelve el estado del lanzador
- B-09 (2026-11-22, commit f59d651): el traductor puede ser cualquier backend registrado (modo backend) y manda la clave del entorno si es de nube
- B-10 (2026-11-23, commit e22f4d7): la vista Modelos se reorganiza por roles, tarjetas, alta en dialogo y servidores plegados
- B-11 (2026-11-23, commit 6aa4786): una tarjeta por modelo con familia, privacidad, estado, latencia y acciones
- B-11b (2026-11-23, commit d2620fc): la lista de modelos configurados sale solo de /backends
- B-12 (2026-11-23, commit 1c1e2b8): Detectar lista los servidores locales y se añaden con un clic
- B-13 (2026-11-23, commit 1d02963): el alta de nube muestra la variable de clave y exige autorizar el host
- B-14 (2026-11-23, commit 43dcd34): (ajuste): some sobre las opciones del desplegable
- B-14 (2026-11-23, commit 1584ada): roles de traductor y decisor con estado y privacidad
- B-15 (2026-11-23, commit 9ce752e): tarjetas de modelo, etiquetas de estado, roles y pestanas del dialogo con tokens
- B-15b (2026-11-23, commit 554f096): el boton Eliminar de las tarjetas usa el color de peligro
- B-16 (2026-11-23, commit 1a951f4): guia de conexion de modelos y enlace desde el README

## Fase 4 - Decidir
- A4-01 (2026-11-23, commit 537f84a): Decidir se organiza en tres modos con control segmentado
- A4-02 (2026-11-23, commit ad8e8e8): el control de modos remembers el ultimo y navega con flechas
- A4-03 (2026-11-23, commit 521065e): cada tarjeta muestra el veredicto destacado
- A4-04 (2026-11-23, commit 2ad5cda): bandas de resultado de demo y de distribucion plana
- A4-05 (2026-11-23, commit 899717b): estilos del control segmentado, veredicto y bandas
- A4-06 (2026-11-23, commit bcfed85): (ajuste): la muestra de demo de app.js no lleva flecha en el titulo
- A4-06 (2026-11-23, commit 0a54355): textos de la vista con tildes y sin flechas; test de textos sin xfail
- A4-07 (2026-11-23, commit 9af7f66): textos con tildes y estado de carga en Decidir
- A4-08 (2026-11-23, commit f0f3cf3): Ctrl+Enter lanza la accion del modo visible
- A4-09 (2026-11-23, commit 3ffed47): resumen de acuerdo al comparar y etiquetas demo/nube en las columnas

## Fase 5 - historial e integraciones
- A5-04 (2026-11-23, commit 27e0644): (ajuste): el filtro de backend se rellena al cargar, no al leer el fichero
- A5-04 (2026-11-23, commit 73c94c3): filtro por backend, busqueda y paginas de 50 en el historial
- A5-05 (2026-11-23, commit 88182ff): filtros de backend, busqueda y paginacion del historial en el HTML
- A5-06 (2026-11-23, commit 7312aee): boton Copiar del bloque MCP y estado vacio de sinks con enlace

## Fase 6 - acabado profesional
- A6-00 (2026-11-23, commit 299d29c): /health expone la version del paquete con respaldo 0.0.0-dev
- A6-01 (2026-11-23, commit d5c48ba): pie con version, estado de privacidad y enlace al contrato
- A6-02 (2026-11-23, commit c4c1995): avisos efimeros con role=status (excepcion declarada: styles.css para posicionarlos)
- A6-02b (2026-11-23, commit 585b789): los avisos de exito de Modelos pasan por aviso()
- A6-02c (2026-11-23, commit 3dc20c9): los avisos de exito de Decidir pasan por aviso()
- A6-03 (2026-11-23, commit 5c897d3): responsive de modos, tarjetas, historial y dialogos bajo 760 px
- A6-04 (2026-11-23, commit 4f56b55): glosario accesible desde la cabecera (dialogo con Esc)
- A6-05 (2026-11-23, commit 264cc94): README con primeros pasos, capturas y tabla de privacidad
- A6-08 (2026-11-23, commit a6406e2): banda de sesion caducada y sondeo detenido al recibir 401

## Correcciones de la auditoria final (2026-11-23)
- T-01 (2026-11-23, commit 836af4e): `#mcp-config` y `#metrics` con tabindex y aria-label (axe scrollable-region-focusable)
- T-02 (2026-11-23, commit 8f017f6): el fixture D-02 retira sus backends falsos y cada test tiene su AGORA_CONFIG_DIR; la suite ya no depende del orden
- T-03 (2026-11-23, commit 17ba874): el traductor por defecto es el primer chat local vivo de `scan()`; sin ninguno, `disponible: false` en lugar de apuntar a :8099
- T-04 (2026-11-23, commit d96fe87 y ajuste 82b1d30): sin traductor, Decidir y el estado dicen "No hay traductor disponible. Elige uno en Modelos" con boton
- T-05 (2026-11-23, commit 22b8c17): "Probar" escribe "Responde en N ms" o "No responde: motivo" en su tarjeta, actualiza latencia y hora, y avisa
- T-06 (2026-11-23, commit 4c82b50 y ajuste 5153cd4): estado vacío de Modelos cuando no hay modelos reales, con boton de alta
- T-07 (2026-11-23, commit 99c94a1 y ajuste aca849f): la vista la marca el hash de la URL; se abre en Decidir y se deja de leer `agora-vista`
- T-08 (2026-11-23, commit d9e4f74): token `--r-pildora: 999px` en los 9 radios y eliminado el alias `--mono`

## Retoques finales (2026-11-23)
- U-01 (2026-11-23, commit 81d2c6a): el aviso de estado vacío de Modelos va arriba y las tarjetas, incluida la demo, siguen debajo
- U-02 (2026-11-23, commit 59c0d73): timeout por defecto del traductor 60 s (antes 180); sigue configurable desde Modelos o `AGORA_CHAT_TIMEOUT`

## Limpieza antes de publicar (2026-11-23, repo público)
- P-01 (2026-11-23, commit fa5ad66): la ruta por defecto del `.env` de LAYA se construye con `Path.home()`; `AGORA_LAYA_ENV` sigue pudiendo cambiarla
- P-02 (2026-11-23, commit ef18b6e): los ejemplos de configuración MCP usan `<ruta-del-repo>/.venv/Scripts/python.exe` en lugar de una ruta personal
- P-04 (2026-11-23, commit 0eec1b6): el docstring de `_env_key` no nombra al usuario

