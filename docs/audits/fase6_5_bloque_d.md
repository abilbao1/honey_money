# Auditoría de cierre — Fase 6.5, Bloque D: Ejecuciones con LLM y sin LLM

Fecha: 2026-12-06  
Ámbito: Bloque D de la Fase 6.5 (`docs/project/ROADMAP.md`) — cerrar la lógica de ejecuciones con LLM y en modo mecánico (sin LLM), punto único de decisión, escenarios mecánicos por tasas base, regla de prevalencia, cambios de configuración a mitad de camino, migración `SCHEMA_12` y visibilidad en la app.

---

## 1. Decisiones metodológicas validadas por el usuario

1. **Alcance del modo:** opción global única (`config/deep.json` como defecto, preferencia personal en `user_setting.deep_llm_mode` desde Ajustes). En modo con LLM, `--explain` en Macro y Técnico sigue siendo opcional; en modo mecánico ninguna etapa invoca al LLM ni escribe en `data/deep/queue/`.
2. **Cambio de configuración a mitad de camino:**
   - La configuración gobierna los análisis nuevos y si el asistente de IA puede lanzarse.
   - Un análisis con LLM a medias (`collect`/`reading`/`thesis`…) queda **en pausa** («Necesita LLM para continuar») al pasar a modo mecánico: `federales deep resume` nunca lo convierte en mecánico ni crea filas huérfanas.
   - Una empresa con análisis mecánico al cambiar a modo LLM lanza un análisis LLM desde cero al pulsar «Revisar DEEP».
   - Macro nunca altera el modo de las empresas; si la configuración global es mecánica, `--explain` se omite con aviso explícito.
3. **Regla de prevalencia entre análisis LLM y mecánico por `(CIK, estrategia)`:**
   - **Nuevos resultados financieros (`facts_as_of`) ganan siempre:** si se publican nuevos informes/resultados (`facts_as_of` más reciente) y el usuario ejecuta en modo mecánico, el nuevo análisis mecánico sustituye al análisis LLM anterior como vigente (evitando mantener tesis LLM caducadas indefinidamente); el análisis LLM previo se conserva en el historial.
   - **Sobre la misma información financiera (`facts_as_of`), manda el análisis con LLM.**
   - Los análisis mecánicos y los análisis con LLM no se concilian entre sí en `reconcile` (se concilian LLM → LLM y se comparan mecánico → mecánico con `basic_changes`).
4. **Invalidación de `_inputs_key`:**
   - Un análisis terminado (`stage='done'`) nunca se invalida retroactivamente.
   - En modo mecánico, `_inputs_key` solo depende de las secciones económicas de cálculo (`valuation`, `base_rates`, `signals`, `capital`, perfil económico, `cutoff` y `facts_as_of`); cambios en prompts o secciones LLM no duplican análisis.
   - En modo LLM, se excluyen de `_inputs_key` las secciones ajenas al análisis inicial (`llm`, `tracking`, `milestones`, `writing`, prompts de `review`/`reconcile`).

---

## 2. Qué se ha implementado

| Área | Cambios realizados |
|---|---|
| **Punto único de decisión** (`src/deep/llm.py`, `src/deep/agent.py`, `src/financials/health.py`, `src/macro/engine.py`, `src/technical/engine.py`, `src/deep/reconcile.py`, `src/cli.py`) | API centralizada `backend(conn)`, `mode(conn)` (`'llm' | 'mechanical'`), `is_llm_enabled(conn)` y `mode_label()`. Corregida la fuga de caché en `llm.ask()` (ahora rechaza antes de leer `llm_call` en modo mecánico). Avisos explícitos al omitir LLM en `macro --explain`, `technical --explain` (`explain_status='skipped_no_llm'`), `health --review` y `reconcile` (`python_only` sin excepción). |
| **Base de datos (`SCHEMA_12`, `src/db.py`) y consultor único (`src/deep/current.py`)** | Añadidas con `CHECK` y backfill automático: `analysis.mode`, `analysis.strategy_id`, `analysis.facts_as_of`, `review.mode`, `review.needs_llm_review` y `technical_plan.analysis_mode`; migrados los antiguos `stage='basic'` a `stage='done' + mode='mechanical'`. Creado `src/deep/current.py` con `current_analysis`, `current_analyses`, `latest_for_mode`, `previous_analysis_id`, `superseded_llm_analysis`, `in_progress_analyses` y `pending_llm_triggers`, reemplazando las ~15 consultas SQL duplicadas en `invalidation`, `tracking`, `reconcile`, `run`, `technical/bridge`, `macro`, `monitoring/triggers`, `portfolio/*`, `study/track_record` y `ui/data`. |
| **Escenarios mecánicos y DEEP sin LLM** (`src/deep/numbers.py`, `src/deep/run.py`, `src/deep/tracking.py`) | `mechanical_scenarios()` construye `bear`/`base`/`bull` desde tasas base empíricas (`P25`/`P50`/`P75`) y margen FCF − SBC actual con probabilidades dinámicas Opción A, guardados en `scenario`/`assumption`/`projection`/`result.numbers` marcados `reliability='low'` y `source='base_rates'`. Eliminada la lectura de `fact`/`datum` (origen LLM) en modo mecánico. `resume()` respeta `paused_needs_llm`. `review()` respeta la regla de prevalencia por `facts_as_of` y `tracking.check()` incluye análisis mecánicos y registra `review.mode` + `needs_llm_review`. |
| **Técnico, Cartera, Asistente y UI** (`src/technical/*`, `src/portfolio/*`, `src/ui/*`) | `technical/bridge.py`, `technical/engine.py`, `technical/planner.py`, `portfolio/metrics.py` y `portfolio/allocator.py` consumen análisis mecánicos con techo y rentabilidad esperada marcados `Mecánico · fiabilidad baja`. En la app (`/deep`, `/deep/{id}`, `/company/{ticker}`, `/technical`, `/portfolio`, `/watchlist`, `/allocate`, `/macro`, `/jobs`, `/settings`, Portada): insignias explícitas `Con LLM` / `Mecánico · fiabilidad baja` en cada análisis y revisión, aviso `Revisión pendiente: necesita LLM` para disparadores documentales, estado de cola en pausa en modo mecánico y botones LLM deshabilitados/avisados cuando el modo es mecánico. |
| **Asistentes de suscripción sin ventana** (`config/llm_agent.json v1.1.0`, `src/deep/agent.py`) | Añadido **Antigravity (`agy.exe`)** como tercer asistente elegible en Ajustes (`gemini-4-hydrogen-medium` para lecturas/noticias y `gemini-4-neon-medium` para el resto, eliminando `GEMINI_API_KEY` y `GOOGLE_API_KEY` del entorno), con soporte genérico `{prompt}` por argumento además de `stdin` y `CREATE_NO_WINDOW` en Windows para que ningún asistente ni consulta de paquete abra consola. En Codex se añaden `-c approval_policy="never"` y `--ephemeral`, y el prompt de cola instruye explícitamente a no leer `PROJECT_MEMORY.md`/`ROADMAP.md` y a verificar en disco cada `<clave>.response.json`. |

---

## 3. Verificación con pruebas y ejecución real

### Ejecución real de punta a punta en modo mecánico (sin LLM)
Probado sobre una copia temporal aislada de `data/federales.db` y los datos reales del repositorio (con `deep_llm_mode='none'` y `DEEP_LLM_BACKEND=none`):
- **FAST (`screen` + `score`):** `rc=0`, 0 ficheros en cola.
- **Salud financiera (`federales health --review`):** `rc=0`, omite la revisión LLM con aviso claro, 0 ficheros en cola.
- **DEEP nuevo (`EXEL`, `VALUE_INVESTING`):** `rc=0`, crea análisis `#29` con `stage='done'`, `mode='mechanical'`, `facts_as_of='2026-10-02'` y **4 escenarios** (`price`, `bear`, `base`, `bull`) por tasas base + Opción A, 0 ficheros en cola.
- **DEEP `review`:** `DECK` (LLM con mismos resultados) conserva LLM `#25` y ejecuta `deep check` numérico (`stage='check'`); `EXEL` (mecánico) ejecuta nuevo análisis mecánico; 0 ficheros en cola.
- **DEEP `check`:** evalúa los 7 análisis LLM y también el análisis mecánico de `EXEL`, 0 ficheros en cola.
- **DEEP `resume`:** pausa limpiamente `DECK #28` (`paused-needs-llm`) sin convertirlo en mecánico ni dejar huérfanos, 0 ficheros en cola.
- **Seguimiento (`federales update --offline`):** `rc=0`, 0 ficheros en cola.
- **Macro (`federales macro --offline --explain`):** `rc=0`, `explain_status='skipped_no_llm'` con aviso explícito en consola, 0 ficheros en cola.
- **Técnico (`federales technical --offline --explain`):** sobre `DECK` LLM y sobre un análisis 100 % mecánico con OHLCV local genera `ENTER_INITIAL` (`max_acceptable_price=105,90 $`, `analysis_mode='mechanical'`, `explain_status='skipped_no_llm'`), 0 ficheros en cola.
- **Conciliación (`reconcile(..., run_llm=True)`):** `rc=0`, degrada limpiamente a `python_only`, 0 ficheros en cola.

### Ejecución real de punta a punta en modo con LLM (Codex y Antigravity)
Probado en real contra los ejecutables instalados en el equipo sobre copias temporales aisladas dentro de `data/` (sin tocar `data/federales.db` ni `data/deep/queue/`), cubriendo tanto el nivel fuerte (`federales macro --cutoff 2026-12-05 --explain --offline` a través del bucle completo `_with_agent`) como el nivel ligero (`news:DECK`):
- **Codex (`codex.exe`, suscripción de ChatGPT):**
  - Nivel fuerte (`gpt-6.2-sol`): `rc=0`, `explain_status='done'`, `50` titulares integrados y validados en **36,8 s**, 0 peticiones pendientes, sin ventana ni avisos de aprobación.
  - Nivel ligero (`gpt-6-luna`): `1 de 1` contestada en **13,0 s**, JSON válido con cita literal exacta.
- **Antigravity (`agy.exe`, suscripción de Google):**
  - Nivel fuerte (`gemini-4-neon-medium`): `rc=0`, `explain_status='done'`, `50` titulares integrados y validados en **103,2 s**, 0 peticiones pendientes, sin ventana.
  - Nivel ligero (`gemini-4-hydrogen-medium`): `1 de 1` contestada en **32,5 s**, JSON válido con cita literal exacta, sin ventana.

### Descubrimientos reales detectados y corregidos en las pruebas en vivo
1. **Sobrecarga de contexto en cola (`AGENTS.md`):** en la primera prueba real con Codex, tanto `gpt-6.2-sol` como `gpt-6-luna` leían `PROJECT_MEMORY.md` y `ROADMAP.md` (~80 KB, >20.000 tokens por llamada) obedeciendo `AGENTS.md`. En `gpt-6-luna` ese exceso provocó que anunciara haber contestado sin escribir el fichero en disco (`0 de 1`). Al acotar `agent.prompt()` a leer solo `.agents/skills/deep-llm/SKILL.md` + los `.request.json` y comprobar que cada `.response.json` existe, los logs cayeron `4–15×` (`126 KB → 29 KB` en fuerte; `105 KB → 7 KB` en ligero) y ambos modelos contestaron `1/1` a la primera.
2. **Política de aprobación y sesiones efímeras en Codex:** `codex exec` emitía aviso `approval: on-request` y dejaba sesiones en el historial. Añadidos `-c approval_policy="never"` y `--ephemeral` en `config/llm_agent.json v1.1.0`.
3. **Aislamiento del sandbox elevado de Codex en Windows:** si `FEDERALES_DATA_DIR` apunta a una carpeta temporal fuera del proyecto (`AppData\Local\Temp\...`), el sandbox elevado de Codex puede crear el `.response.json` con ACL ilegible para Python (`PermissionError [Errno 13]`); dentro de `data/` del repositorio funciona con permisos correctos. Conviene tenerlo en cuenta en futuras pruebas reales automatizadas.

### Tests automatizados
- **Nuevos tests de comportamiento (`tests/deep/test_llm_modes.py` + `tests/deep/test_agent.py`):** 9 nuevos tests en verde (punto único de decisión y aislamiento de caché `llm_call`, degradación de `reconcile`, prevalencia por `facts_as_of` y desempate LLM > mecánico, pausa en cambio de modo y `resume()`, `_inputs_key` selectivo, separación de disparadores documentales `needs_llm_review`, escenarios mecánicos → Técnico/Portfolio, verificación HTTP en UI y ejecución de Antigravity con `{prompt}`, `gemini-4-hydrogen-medium`/`gemini-4-neon-medium` y limpieza de claves `GEMINI_API_KEY`/`GOOGLE_API_KEY`).
- **Suite completa (`py -m pytest -q`):** **`391 passed, 0 failed`** antes del ajuste final de `agent.py` + **`16 passed, 0 failed`** en tests focalizados de agente/modos/ajustes tras añadir Antigravity (**392 tests** en total).
- **FAST (`screening`/`scoring`):** no se ha tocado ningún fichero en `src/screening/` ni `src/scoring/`; sin cambios respecto a la salida de referencia.
- **Cero dependencias nuevas:** `pyproject.toml` y `requirements.txt` intactos.

---

## 4. Notas para el futuro Bloque C y hallazgos fuera de alcance

- **Encaje con el Bloque C (no ejecutado aquí):**
  - `src/deep/current.py` concentra en un único módulo la resolución del análisis vigente, en curso y avisos que necesitan LLM; cuando el Bloque C cree la tabla única de estado actual por `(CIK, estrategia)` con claves foráneas completas y orden obligatorio de etapas, solo hará falta adaptar las consultas internas de `src/deep/current.py` sin tocar los módulos consumidores.
  - Queda anotado para el Bloque C que `/technical` (`list_technical_plans` en `src/ui/data.py`) y `/macro` (`load_macro_view`) todavía leen de ficheros JSON en `data/` en lugar de SQLite.
- **Hallazgo fuera de alcance (para el Bloque 3 — Auditoría técnica):**
  - `tests/ui/test_ui.py` ejecuta algunas rutas contra la base de datos real `data/federales.db` en lugar de usar siempre `tmp_path` (durante los tests migró `data/federales.db` a `SCHEMA_12`, comprobada con `PRAGMA integrity_check = ok` y todos los registros intactos). Conviene aislar todos los tests de `tests/ui/test_ui.py` en directorio temporal.
- **Documentación actualizada:** `docs/project/PROJECT_MEMORY.md` y `docs/project/ROADMAP.md` actualizados al cerrar el Bloque D (incluidos los hallazgos de las rondas reales con Codex y Antigravity).
