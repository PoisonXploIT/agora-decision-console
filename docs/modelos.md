# Conectar cualquier LLM a AGORA

AGORA no tiene modelos escritos a mano: todo modelo se da de alta desde la pestaña
**Modelos** y se asigna a un rol. Dos ideas basta para entenderlo: **dónde vive** el
modelo (local o nube) y **para qué se usa** (traductor o decisor).

## Familias de proveedor

| Familia | API | Ejemplos |
|---|---|---|
| Tipado nativo | `/v1/systemone` | LAYA v2 (:8787), JEV/TypeSafe |
| Chat compatible OpenAI | `/v1/chat/completions` | llama.cpp (:8080), Ollama (:11434), LM Studio (:1234), vLLM (:8000), los LLM de Piloop, OpenRouter, OpenAI |

## Roles

- **Traductor (texto a JSON)**: convierte la descripción en lenguaje natural en el
  estado tipado y genera la pregunta. Solo vale un modelo de chat.
- **Decisor por defecto**: responde a la pregunta ya tipada. Cualquier modelo dado de
  alta puede ser decisor; la demo es siempre la última opción.

## Añadir un modelo local en dos clics

1. Pestaña **Modelos** → **Añadir modelo** → **En este equipo**.
2. Pulsa **Detectar**. AGORA prueba `/v1/models` y `/health` en loopback (1 s de
   timeout) y lista los servidores vivos con su familia y sus modelos; los modelos
   del registro de Piloop muestran su VRAM y avisan si comparten GPU.
3. Pulsa **Añadir** en la tarjeta: se registra con el nombre `<preset>-<modelo>`.

No hace falta que el servidor esté arrancado antes de registrar: el botón
**Arrancar** solo funciona si el lanzador existe (`lanzador: ok`). Si no existe, la
tarjeta dice "sin lanzador" y hay que levantar el servidor por fuera.

## Añadir un modelo de nube con preset

1. **Añadir modelo** → **En la nube** → elige el preset (OpenRouter, OpenAI, JEV...).
2. AGORA muestra la variable de clave del preset y si está presente, por ejemplo
   `OPENROUTER_API_KEY: presente`. Nunca se muestra el valor.
3. Si el host no está en la allowlist, aparece **Autorizar openrouter.ai**. Sin esa
   autorización el botón Guardar está deshabilitado: AGORA no habla con un host que
   no hayas aprobado tú.

## Dónde va la clave

La forma recomendada es una variable de entorno del usuario:

```powershell
setx OPENROUTER_API_KEY "tu-clave"     # hay que reabrir la consola para que surta efecto
```

La variable se lee al usar el backend, no se guarda en el perfil. Alternativa: pegar
la clave en **Avanzado: clave pegada**, que se escribe en el perfil del usuario con
permisos 0600. El estado de la clave (`entorno:VAR`, `fichero` o `ninguna`) se ve en
cada tarjeta; el valor nunca aparece en ninguna respuesta del servidor.

## Traductor por URL (avanzado)

Si prefieres apuntar a una URL concreta sin registrar un backend, usa
**Avanzado: traductor por URL** dentro del diálogo. Sigue siendo un modelo de chat
compatible con OpenAI.

## Qué sale del equipo y cuándo

- Con un backend **local** (127.0.0.1 o localhost) no sale nada: todo queda en la
  máquina.
- Con un backend de **nube** se envían el estado, la pregunta y los criterios al host
  autorizado. AGORA lo pide una vez por sesión (428 + diálogo de confirmación) y la
  elección de host solo puede hacerse desde la interfaz, con confirmación.
- La demo (**Demo (resultados de prueba)**) no llama a ningún modelo: genera
  probabilidades fijas para probar la interfaz.

## Comprobación rápida

```bash
curl http://127.0.0.1:8821/v1/providers/presets   # presets y estado de claves
curl http://127.0.0.1:8821/v1/providers/detect    # servidores locales vivos
curl http://127.0.0.1:8821/v1/providers/hosts     # hosts de nube autorizados
```
