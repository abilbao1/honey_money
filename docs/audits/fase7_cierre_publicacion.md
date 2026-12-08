# Auditoría de cierre — Fase 7: Publicación y v1.0.0 (Honey Money)

**Fecha:** 2026-12-08
**Versión empaquetada:** `honey-money 1.0.0` (comando CLI `honey_money`)
**Licencia:** MIT (`LICENSE`, titular `abilbao1`)

---

## 1. Resumen de verificación

| Criterio de éxito | Resultado | Evidencia medida |
|---|---|---|
| Higiene de git y privacidad total | **CUMPLE** | `main` y `origin/main` sin `.env`, sin `data/federales.db` y sin claves; `.gitignore` bloquea `data/`, `*.bak`, `*.db-wal`, `*.db-shm` y `.claude/launch.json`. Retirados `docs/project/` y borradores internos sin rastrear. |
| Empaquetado, licencia y CI | **CUMPLE** | `LICENSE` (MIT), `pyproject.toml` (`honey-money 1.0.0`, script `honey_money`), `.github/workflows/tests.yml` (Python 3.14, `pytest -q -m "not local_data"`). |
| Modo Demo (`honey_money demo`) < 30 s sin red ni claves | **CUMPLE** | Generación determinista en **0,35 s** (`src/demo.py`, 4 empresas ficticias `ALDR`, `VLTR`, `KSTR`, `BORL` en SQLite temporal); arranque completo desde instalación limpia hasta HTTP 200 navegable en **4,41 s** (`< 30 s`). |
| Protección de base de datos real | **CUMPLE** | Verificado por test automatizado (`tests/test_demo.py`) y en ejecución real sobre el workspace: `data/federales.db` conserva idéntico SHA-256 y fecha de modificación. |
| Navegación completa y revisión visual | **CUMPLE** | **24 / 24** rutas clave en HTTP 200 con banner visible `MODO DEMO` (Portada, Macro, FAST, DEEP, Técnico, Watchlist, Cartera + 3 pestañas, Dinero nuevo, Noticias, Calendario, Diario, Registro del motor, Ajustes y Vista 360° en sus 6 pestañas). Revisión en navegador en modo claro: `0` errores de consola y `0` peticiones fallidas. |
| Capturas y portada *Social Preview* | **CUMPLE** | `docs/images/demo_portada.png`, `docs/images/demo_cartera.png`, `docs/images/demo_vista360_deep.png` (todas desde la demo con datos ficticios) y `docs/images/social_preview.png` (`1280 × 640` px exactos, emblema 100 % original). |
| Documentación y guías en español | **CUMPLE** | `README.md`, `docs/guia_usuario.md`, `docs/estrategias.md`, `docs/faq.md` (enlazando y reutilizando `docs/usuario/`), y guía sin tecnicismos `docs/crear_estrategia.md`. **0 enlaces relativos rotos** en los 5 documentos. |
| Suite de tests desde instalación limpia | **CUMPLE** | En un `.venv` temporal sin `data/` ni `.env` (instalado en 23,81 s): **`433 passed, 3 skipped, 14 deselected`** en **35,70 s** (`exit 0`). |

---

## 2. Qué se ha implementado y limpiado

1. **Limpieza y privacidad:**
   - `.gitignore` ampliado para ignorar toda la carpeta `data/`, `*.bak`, `*.db-wal`, `*.db-shm` y `.claude/launch.json`.
   - Retirados de git `docs/project/` (memoria interna, roadmap y prompts de sesiones) y el borrador suelto `docs/study/comparativa_estrategias.md`.
   - Conservados `.agents/skills/deep-llm/SKILL.md` y `.claude/skills/deep-llm/SKILL.md` (necesarios para Codex, Antigravity y Claude Code) y `docs/audits/`.
2. **CLI `honey_money`, licencia y CI:**
   - `pyproject.toml` actualizado a `honey-money 1.0.0`, licencia MIT (`SPDX` sin avisos de deprecación) y comando único `honey_money = "src.cli:main"`.
   - Referencias visibles al comando actualizadas en `src/cli.py`, `src/ui/jobs.py`, `src/deep/agent.py`, `src/ui/data.py`, `src/ui/templates/track_record.html`, `src/deep/html_report.py`, `src/deep/report.py`, `.env.example`, `.agents/skills/deep-llm/SKILL.md` y `docs/usuario/guia.md`. Se mantiene `data/federales.db` como nombre de archivo local para no romper bases de datos existentes.
   - Añadidos `LICENSE` (MIT, 2026 `abilbao1`) y `.github/workflows/tests.yml`.
3. **Modo Demo (`src/demo.py` + `honey_money demo` + `tests/test_demo.py`):**
   - Genera en una carpeta temporal una base SQLite íntegra (`integrity_check = ok`, `foreign_key_check = []`) y cachés sintéticos para 4 empresas 100 % ficticias: `ALDR` (Value Investing, en Cartera), `VLTR` (Compounders, en Cartera), `KSTR` (Small Caps, en Cartera con aviso de vigilancia Nivel 1) y `BORL` (Value Investing, en Watchlist en zona atractiva + operación cerrada histórica en el Diario).
   - Muestra el banner **MODO DEMO** en todas las pantallas (`src/ui/templates/base.html`), desactiva la actualización automática de arranque y bloquea limpiamente cualquier tarea de red desde `/jobs/run`. Al cerrar, borra el directorio temporal.
4. **Imágenes y documentación:**
   - Tres capturas reales de la demo en `docs/images/` y portada original `docs/images/social_preview.png` (`1280 × 640`).
   - Nuevo `README.md` con badges, capturas, flujo completo, dos inicios rápidos, tabla de servicios/claves gratuitas (incluidos modo mecánico y asistentes por suscripción Codex, Antigravity y Claude Code) y aviso financiero.
   - Rutas `docs/guia_usuario.md`, `docs/estrategias.md`, `docs/faq.md` (reutilizando `docs/usuario/`) y `docs/crear_estrategia.md` (guía divulgativa para diseñar nuevas estrategias).

---

## 3. Notas y detalles detectados fuera de alcance

- **Icono de la app (`src/ui/static/logo.png`):** actualmente usa una ilustración de un personaje con billetes (personaje con derechos de autor de terceros). La portada de GitHub (`docs/images/social_preview.png`) se ha diseñado con un emblema 100 % original libre de derechos; antes o después de publicar el repositorio conviene valorar sustituir también `src/ui/static/logo.png` por ese mismo emblema original (si se cambia, habría que refrescar las 3 capturas de `docs/images/`).
- **Tags y ramas antiguas en git local:** existen etiquetas históricas (`federales-baseline-*`, `seal/*`, `pre-cleanup`) y ramas locales de sesiones anteriores (`claude/*`, `codex/*`) además de un checkpoint local de agente `refs/agents/...`. Solo se recomienda publicar `main` y la nueva etiqueta `v1.0.0` (no hacer `git push --tags` ni `--all`).
- **Tests marcados `local_data` (14) y omitidos (3):** quedan fuera del CI por diseño al depender de snapshots locales de `data/` o servicios externos.

---

## 4. Borrador listo para la Release `v1.0.0`

```markdown
# Honey Money v1.0.0

Primera versión pública de **Honey Money**: aplicación web local y gratuita en español para analizar empresas cotizadas en Estados Unidos con datos de **SEC EDGAR**, estimar su valor mediante escenarios DCF en Python y seguir tu cartera y diario de inversión sin servidores externos ni APIs de pago.

## Qué incluye esta versión

- **Modo Demo en 30 segundos (`honey_money demo`):** abre la aplicación completa con cuatro empresas ficticias en una base SQLite temporal, sin conexión a internet, sin claves y sin tocar tu base de datos real.
- **Embudo completo de análisis gobernado por configuración:**
  - **Macro:** clima de mercado diario (tipos reales, diferenciales de crédito, VIX y tendencia del S&P 500) y orientación de reparto.
  - **FAST:** filtrado contable y puntuación determinista de **Calidad** y **Valoración** con contraste automático frente al 10-K.
  - **DEEP:** diez preguntas clave antes de invertir, señales de peligro por gravedad, fortalezas, escenarios DCF y DCF inverso en Python con probabilidades dinámicas por empresa.
  - **Análisis técnico:** perfil técnico y zonas de entrada escalonadas respetando siempre el techo de valoración DEEP.
- **Tres estrategias calibradas:** *Value Investing*, *Compounders* y *Small Caps*, más una guía práctica para diseñar y validar estrategias propias (`docs/crear_estrategia.md`).
- **Modo mecánico o asistente LLM por suscripción:** funciona sin LLM (modo mecánico en Python) o conectado en local a **Codex**, **Antigravity** o **Claude Code** sin pagar APIs aparte.
- **Cartera, Watchlist, Seguimiento, Calendario y Diario:** rentabilidad real en EUR/USD (TWR frente al S&P 500, MWR/TIR, dividendos y splits), alertas SEC/Insiders con doble confirmación cruzada, Asistente de dinero nuevo y Registro del motor.

## Inicio rápido

```bash
git clone https://github.com/abilbao1/honey_money.git
cd honey_money
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
pip install -e . --no-deps

honey_money demo
```

> *Aviso: Honey Money no ofrece asesoramiento financiero. Toda decisión de inversión conlleva riesgo.*
```

---

## 5. Checklist de publicación en GitHub (5 minutos)

1. **Publicar código y etiqueta `v1.0.0`** (solo tras tu visto bueno a esta auditoría):
   ```bash
   git push origin main
   git tag -a v1.0.0 -m "Honey Money v1.0.0"
   git push origin v1.0.0
   ```
   *(Importante: usar `git push origin v1.0.0` y **no** `--tags`, para no subir etiquetas internas antiguas.)*
2. **About (barra derecha del repositorio → icono de engranaje):**
   - **Description:** `App web local y gratuita para filtrar empresas de EE. UU. con SEC EDGAR, valorarlas con DCF, planificar entradas y seguir tu cartera y diario.` *(o tu versión original: `Aplicación local y gratuita para analizar empresas de EE. UU. con datos de SEC EDGAR, estimar su valor y seguir tu cartera.`)*
   - **Topics:** `analisis-fundamental`, `inversion-en-valor`, `cartera`, `sec-edgar`, `value-investing`, `dcf-valuation`, `portfolio-tracker`, `self-hosted`, `fastapi`, `sqlite`, `python`
3. **Social Preview (`Settings → General → Social preview → Edit → Upload an image`):**
   - Subir [`docs/images/social_preview.png`](../images/social_preview.png) (`1280 × 640`).
4. **Crear Release `v1.0.0` (`Releases → Draft a new release`):**
   - Elegir tag `v1.0.0`, título `Honey Money v1.0.0`, pegar el borrador de la sección 4 y publicar.
5. **Comprobar GitHub Actions (`Actions → Tests`):** verificar que el workflow `.github/workflows/tests.yml` pasa en verde tras el push.

---

## 6. Propuestas de cierre para `PROJECT_MEMORY.md` y `ROADMAP.md` (si se mantienen en privado)

*(Como `docs/project/` se ha retirado del repositorio público según lo indicado, se dejan aquí las propuestas para tu registro privado o sesión central):*

- **`PROJECT_MEMORY.md`:**
  - Sección 2 (*Usuarios y alcance*): actualizar de «Uso propio y de un grupo de amigos. No se distribuye públicamente.» a «Repositorio público open source bajo licencia MIT (`abilbao1/honey_money`), orientado a inversores particulares en local sin APIs de pago.»
  - Sección 6 (*Estado actual*): añadir el cierre de la Fase 7 / publicación `v1.0.0` (`honey_money` CLI, `honey_money demo`, `LICENSE` MIT, CI GitHub Actions, `README.md`, guías en `docs/` y `docs/crear_estrategia.md`, `433` tests en verde desde instalación limpia).
  - Sección 7 (*Registro de decisiones*): registrar la publicación open source bajo licencia MIT, la migración del comando CLI a `honey_money` (conservando `data/federales.db`), la retirada de `docs/project/` del repo público y la incorporación del Modo Demo temporal.
- **`ROADMAP.md`:**
  - Marcar como cerradas las tareas `7.3`, `7.4`, `8.1` y `8.2` con referencia a `docs/audits/fase7_cierre_publicacion.md` y `v1.0.0`.
  - Mantener en Backlog el cambio opcional de `src/ui/static/logo.png` por un emblema original libre de copyright y los elementos futuros ya acordados (caché de precios única, multidivisa externa, fiscalidad española).
