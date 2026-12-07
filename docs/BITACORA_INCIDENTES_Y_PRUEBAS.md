# Bitácora de Incidentes Operativos, Casos de Error y Pruebas de Regresión

**Empresa:** Intereléctricos Group SAS  
**Proyecto:** Sistema de Liquidación y Auditoría de Bonificaciones en Bodega  
**Responsable:** Mauricio Sierra – Aprendiz ADSO SENA  
**Periodo Documentado:** Noviembre – Diciembre de 2026 (Operación en Producción)  
**Última Actualización:** 2026-12-07  

---

## 1. Propósito y Taxonomía del Registro

Este documento conserva la memoria técnica y operativa de todos los eventos relevantes ocurridos durante la operación real en producción del bot de WhatsApp (Vercel + Green API + Gemini + Google Sheets). Sirve tanto como **guía histórica de soporte para Sistemas** como **evidencia de aseguramiento de calidad (QA)** y estabilización continua del software.

Para mantener claridad técnica, cada registro se clasifica en una de tres categorías:

* **Incidente Operativo:** Evento externo o de infraestructura en producción (cortes de energía, sesiones desconectadas, congestión `HTTP 503` de terceros).
* **Caso de Error (*Edge Case*):** Fallo de código, parseo o interpretación de IA ante una entrada real inesperada.
* **Prueba de Regresión:** Prueba unitaria automatizada incorporada en `tests/test_services.py` a partir de un caso real para garantizar que el error no vuelva a producirse.

---

## 2. Resumen Ejecutivo de Casos Documentados

| ID | Fecha | Categoría | Resumen del Evento | Impacto en Datos | Versión / Fix | Estado |
| :-: | :-: | :--- | :--- | :--- | :-: | :-: |
| **INC-001** | 2026-11-10 | Caso de Error | Timeout de socket (25s) en audio denso de 21 facturas + aviso engañoso de Sheets | 21 facturas recuperadas con timestamp original | v2.5 | Cerrado |
| **INC-002** | 2026-11-18 | Caso Borde | Facturas compartidas entre dos auxiliares (`IC-105631`, `DP-37340`, `IC-105922`, `IR-49052`) | Validación de clave antiduplicados por empleado | Diseño OK | Monitoreado |
| **INC-003** | 2026-11-23 | Incidente Operativo | Corte generalizado de energía eléctrica en la ciudad | 0 pérdida; 34 facturas registradas al día siguiente | N/A | Cerrado |
| **INC-004** | 2026-11-27 | Incidente Operativo | Congelamiento ("sesión zombie") del contenedor WebSocket en Green API | 2 audios represados liberados tras `/reboot/` (19 facturas) | v2.6 | Cerrado |
| **INC-005** | 2026-11-30 | Caso de Error | Gemini devolvió JSON raíz envuelto en lista `[{es_despacho, despachos}]` en audio de 16 facturas | Luis reenvió a los 2 min; parser blindado recursivamente | v2.7 | Cerrado |
| **INC-006** | 2026-12-01 | Caso de Error + Incidente | `responseSchema` disparó timeouts (>42s) + congestión global `HTTP 503` en Google | Lote ya estaba guardado del 30/11; 0 pérdida | v2.7 | Cerrado |
| **INC-007** | 2026-12-02 | Caso de Error + Humano | Respaldo `flash-lite` agregó un `7` extra a 4 `DP`; lapsus humano en 3 prefijos | 7 filas corregidas y 1 duplicada eliminada en Sheets/Excel | v2.8 | Cerrado |
| **INC-008** | 2026-12-07 | Incidente Operativo | Cierre de sesión QR por superar 14 días con celular matriz apagado | 3 audios (81 facturas / 194 pts) recuperados vía `downloadFile` | Operativo | Cerrado |

---

## 3. Detalle Técnico por Caso (Post-Mortem y Acciones)

### INC-001 — Timeout en Audio Denso (21 Facturas) y Aviso Engañoso
* **Fecha:** 2026-11-10
* **Categoría:** Caso de Error
* **Síntoma:** Un audio de 1 minuto 28 segundos con 21 facturas falló por `The read operation timed out` y devolvió a WhatsApp un mensaje con etiqueta estática `⚠ ERROR EN GOOGLE SHEETS:`.
* **Causa Raíz:** El socket HTTP en `src/services/gemini_client.py` tenía un timeout rígido de `25s`, insuficiente cuando Google AI Studio presentaba latencia alta en audios largos. Adicionalmente, `dispatch_exporter.py` etiquetaba cualquier excepción como error de Google Sheets.
* **Acción de Recuperación:** Se descargó el audio desde Green API, se procesó localmente y se insertaron las 21 facturas con su timestamp original (`2026-11-10 18:11:57`).
* **Medida Preventiva (v2.5):** Ampliación de timeout para audios a `42s` y rediseño completo de `formatear_error_operativo()` en lenguaje operativo claro sin tecnicismos.

---

### INC-002 — Facturas Compartidas entre Dos Auxiliares
* **Fecha:** 2026-11-18 (recurrente el 23/11 y 25/11)
* **Categoría:** Caso Borde Operativo
* **Síntoma:** En auditoría diaria aparecieron facturas con igual serie y consecutivo asignadas a dos auxiliares distintos (`IC-105631`, `DP-37340`, `IC-105922`, `IR-49052`).
* **Causa Raíz:** En bodega existen alistamientos compartidos entre dos auxiliares. La regla antiduplicados evalúa la tupla `(id_empleado, tipo_factura, numero_factura)`, permitiendo conscientemente que dos colaboradores participen en la misma factura pero bloqueando duplicados del mismo colaborador.
* **Acción y Seguimiento:** Se mantiene la regla actual y se reportan estas coincidencias en las auditorías diarias para verificación rápida con el despachador.

---

### INC-003 — Corte Generalizado de Energía Eléctrica
* **Fecha:** 2026-11-23 (jornada tarde)
* **Categoría:** Incidente Operativo (Externo)
* **Síntoma:** Cero envíos de Luis en la tarde del lunes 23/11 tras una mañana de 94 registros.
* **Causa Raíz:** Apagón eléctrico prolongado en varios sectores de la ciudad que impidió dictar el cierre de la tarde.
* **Acción de Recuperación:** La infraestructura en la nube (Vercel + Green API + Sheets) permaneció estable. El 24/11 entre las 08:27 y 08:30 a. m. Luis envió dos audios (14 y 20 facturas = 34 registros), procesados automáticamente en 9 y 11 segundos.

---

### INC-004 — Sesión "Zombie" en Contenedor de Green API
* **Fecha:** 2026-11-27
* **Categoría:** Incidente Operativo (Infraestructura de Terceros)
* **Síntoma:** Luis envió dos notas de voz a las 08:27 a. m. (1:14 min) y 08:29 a. m. (0:04 min). Los audios aparecían en WhatsApp Web, pero el bot no respondía y `lastIncomingMessages` devolvía vacío, pese a que `getStateInstance` seguía reportando `authorized`.
* **Causa Raíz:** Congelamiento interno del proceso WebSocket en el contenedor virtualizado de Green API (`waInstance710722740631`).
* **Acción de Recuperación:** Se ejecutó `GET /waInstance{id}/reboot/{token}` (`200 {"isReboot": true}`). Al reiniciarse el contenedor, Green API destrabó la cola y entregó automáticamente ambos audios al webhook de Vercel (19 facturas registradas a las 08:50 y 08:54 a. m.).
* **Medida Preventiva (v2.6):** Creación del endpoint Serverless `/api/cron_reboot` (`api/cron_reboot.py`) como **Acceso Manual de Emergencia** (documentado en la sección 6.2 y 6.6 de `docs/RUNBOOK_SOPORTE_TECNICO.md`) para destrabar Green API en 5 segundos desde cualquier navegador.

---

### INC-005 — Respuesta JSON de Gemini Envuelta en Arreglo Externo
* **Fecha:** 2026-11-30 (10:08 a. m.)
* **Categoría:** Caso de Error (Bug de Parseo)
* **Síntoma:** Un audio claro de 1:07 min con 16 facturas fue rechazado completamente con el aviso: `⚠ DATOS INCOMPLETOS — Despacho #1: falta tipo de factura (IC, DP o IR), número de factura, nombre del auxiliar asignado.`
* **Causa Raíz:** Al descargar y reproducir el audio contra Gemini, se comprobó que la IA **sí extrajo las 16 facturas correctamente**, pero envolvió el objeto raíz dentro de una lista externa:
  `[{"es_despacho": true, "despachos": [...16 facturas...]}]`.  
  `DispatchParser.parse_ai_json_response()` asumía que cualquier `list` contenía despachos directos, por lo que trató el objeto envoltorio como un único "Despacho #1" con todos sus campos en `None`.
* **Acción de Recuperación:** Luis reenvió el audio a las 10:10 a. m. y las 16 facturas quedaron registradas completas.
* **Medida Preventiva (v2.7):** Refactorización de `src/services/dispatch_parser.py` con `_extraer_items_despacho()` para desenvolver recursivamente listas anidadas, envoltorios múltiples y bloques Markdown, respaldado por dos nuevas pruebas de regresión en `tests/test_services.py`.

---

### INC-006 — Timeout Causado por `responseSchema` + Congestión `HTTP 503`
* **Fecha:** 2026-12-01 (08:32 a 08:45 a. m.)
* **Categoría:** Caso de Error + Incidente Operativo
* **Síntoma:** Audios cortos y medianos (24s a 57s) comenzaron a devolver `⚠ AUDIO MUY LARGO O CONGESTIÓN TEMPORAL`.
* **Causa Raíz Dual (comprobada con benchmarks en vivo):**
  1. La introducción de `responseSchema` en `generationConfig` (desplegada a las 08:24 a. m.) provocó bloqueos de decodificación >25–42s en `gemini-3-flash-preview` y `gemini-3.5-flash` (sin `responseSchema`, el mismo audio tardaba **4.45s**).
  2. En paralelo, todo el clúster principal de Gemini Flash presentó una congestión global `HTTP 503: "This model is currently experiencing high demand"`, y `dispatch_exporter.py` mostraba el aviso de "audio muy largo" también para errores `503`.
* **Acción de Recuperación:** Auditoría literal de los 5 audios de esa mañana (confirmando que correspondían al lote ya guardado el 30/11, salvo `IC-106153` que se reportó a Luis y fue ingresada al día siguiente).
* **Medida Preventiva (v2.7):** Retiro inmediato de `responseSchema` (manteniendo el parser recursivo defensivo), incorporación de failover multi-clúster hacia `flash-lite` y separación del aviso operativo `⚠ CONGESTIÓN TEMPORAL EN EL SERVICIO DE VOZ` en `src/services/dispatch_exporter.py` con prueba unitaria dedicada.

---

### INC-007 — Dígito Duplicado por Modelo Ligero y Prefijos Cruzados al Dictar
* **Fecha:** 2026-12-02 (auditado y corregido el 2026-12-03)
* **Categoría:** Caso de Error de IA + Error Humano de Dictado
* **Síntoma:** En la auditoría de 127 facturas del 02/12 se detectaron 8 anomalías de formato: cinco `DP` con 6 dígitos (`DP-377800`, `DP-377808`, `DP-377809`, `DP-377811`, `DP-377814`) en el audio de las 11:39 a. m., y tres siglas cruzadas (`IC-37741`, `IC-37742`, `DP-106271`) en el audio de las 12:19 p. m.
* **Causa Raíz (verificada mediante transcripción literal de los audios en `scratch/`):**
  1. **Audio 11:39 a. m.:** Luis dictó correctamente 5 dígitos (`DP 37808`, `37809`, `37811`, `37814`) y `gemini-3-flash-preview` los transcribió perfectos; sin embargo, al caer en `503` entró `gemini-3.5-flash-lite`, que arrastró un dígito `7` extra del registro anterior (`DP-37798`).
  2. **Audio 12:19 p. m.:** Error humano al leer la planilla física (Luis pronunció literalmente `IC 37741`, `IC 37742` y `DP 106271`, siendo esta última un duplicado de `IC-106271` ya guardada a las 11:34 a. m. para Sneider).
* **Acción de Recuperación:** Corrección verificada de las 7 celdas en Google Sheets, eliminación de la fila duplicada `DP-106271` y resincronización limpia del Excel local (`1.430` filas).
* **Medida Preventiva (v2.8):** Nueva cascada en `src/services/gemini_client.py` que agota primero los **4 modelos Flash completos** (`gemini-3-flash-preview` → `gemini-3.8-flash` → `gemini-3.7-flash` → `gemini-3.5-flash`) antes de recurrir a `gemini-3.5-flash-lite` como último recurso, controlada por un presupuesto global de `46s` y verificada con prueba unitaria de cascada.

---

### INC-008 — Cierre de Sesión QR por 14 Días con Celular Matriz Apagado
* **Fecha:** 2026-12-07
* **Categoría:** Incidente Operativo
* **Síntoma:** Los 3 audios enviados por Luis en la mañana (`08:52`, `09:03` y `09:04 a. m.`) no recibieron respuesta del bot ni ingresaron a Google Sheets.
* **Causa Raíz:** Por política de seguridad de WhatsApp Multi-Device, si el teléfono físico principal (`573185796837`) permanece **14 días continuos apagado o sin conexión**, WhatsApp cierra automáticamente todas las sesiones web vinculadas (incluida Green API). Al revincular el QR a las 11:39 a. m., los 3 audios entraron por sincronización de historial pero no dispararon webhooks en vivo.
* **Acción de Recuperación:**
  1. Consulta de historial y descarga directa de los 3 audios `.oga` mediante el endpoint `POST /downloadFile/` de Green API.
  2. Validación en seco (*dry-run*) con `gemini-3.5-flash`: **81 facturas válidas** (29 + 37 + 15), **194 puntos de esfuerzo**, **0 duplicados**, **0 incompletos**, **0 anomalías de dígitos**.
  3. Inserción atómica en Google Sheets conservando las horas exactas de envío (`1.430` → `1.511` filas), sincronización de `BD_BONIFICACIONES_BODEGA.xlsx` y envío de notificación automática resumida (*desde – hasta*) al WhatsApp de Luis.
* **Medida Preventiva:** Encender el celular matriz de Sistemas con Wi-Fi al menos una vez cada 7–10 días (o migrar a futuro a WhatsApp Cloud API oficial de Meta para eliminar la dependencia de un dispositivo físico).

---

## 4. Matriz de Pruebas de Regresión Automatizadas (`tests/test_services.py`)

Cada caso de error crítico de software quedó cubierto por la suite automatizada (`python -m unittest tests/test_services.py` — **10/10 pruebas aprobadas**):

| Prueba Unitaria | Incidente Asociado | Qué Garantiza |
| :--- | :-: | :--- |
| `test_rutas_absolutas_config` | Base v2.3 | Portabilidad de rutas absolutas en Windows y Serverless |
| `test_parser_ai_response_valida` | Base v2.3 | Lectura estándar de `{es_despacho: true, despachos: [...]}` |
| `test_parser_mensaje_no_despacho` | Base v2.3 | Silencio controlado (`NO_ES_DESPACHO`) ante saludos o ruido |
| `test_parser_respuesta_envuelta_en_lista` | **INC-005** | Desenvolvimiento correcto cuando Gemini retorna `[{es_despacho, despachos}]` |
| `test_parser_no_despacho_envuelto_en_lista_y_markdown` | **INC-005** | Manejo limpio de bloques ` ```json ` y no-despachos envueltos en lista |
| `test_analizador_reglas_despacho_individual` | Base v2.3 | Normalización de siglas, números y signo negativo en errores |
| `test_analizador_resolucion_empleados_fonetica` | Base v2.3 | Coincidencia sin tildes ni mayúsculas contra catálogo activo |
| `test_analizador_segregacion_y_duplicados` | **INC-002** | Tolerancia a fallos parciales y antiduplicados por `(empleado, tipo, numero)` |
| `test_exportador_formateo_mensajes` | **INC-001 / INC-006** | Formato de confirmación WhatsApp y diferenciación `503` vs timeout |
| `test_gemini_cascada_prioriza_flash_completos_antes_de_lite` | **INC-006 / INC-007** | Orden exacto de 4 modelos Flash completos antes de `flash-lite` |

---

## 5. Plantilla para Futuros Registros

Para continuar alimentando esta bitácora ante cualquier novedad futura, copiar y completar el siguiente bloque:

```markdown
### INC-00X — Título Breve del Incidente o Caso de Error
* **Fecha:** YYYY-MM-DD
* **Categoría:** Incidente Operativo / Caso de Error / Caso Borde
* **Síntoma:** Qué observó el usuario o qué falló en producción.
* **Causa Raíz:** Explicación técnica comprobada con evidencia (logs, audios, API).
* **Acción de Recuperación:** Cómo se rescataron o corrigieron los datos afectados.
* **Medida Preventiva:** Cambio en código, prueba de regresión agregada o ajuste operativo.
```
