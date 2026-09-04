# Auditoría Global del Proyecto: investment_os y federales

- **Fecha y Hora de Auditoría**: `2026-09-04T19:11:51.760484+00:00`
- **Directorio de Ejecución Verificado**: `C:\Users\angel\Desktop\merkel\federales`
- **Intérprete Python**: `C:\Users\angel\AppData\Local\Python\bin\python.exe` (3.14.7 (tags/v3.14.7:823f032, Aug  5 2026, 10:51:32) [MSC v.1944 64 bit (AMD64)])
- **Artefacto JSON Canónico**: [`global_project_audit_20260904_211500.json`](file:///C:/Users/angel/Desktop/merkel/federales/data/audits/global_project_audit_20260904_211500.json)

---

## 1. Resumen Ejecutivo y Comprobación de Directorios Autorizados

Se ha realizado una detención completa del desarrollo funcional para auditar exhaustivamente ambos repositorios (`investment_os` y `federales`).

### Comprobación de Entorno y Directorios Autorizados:
- **Repositorios Oficiales Autorizados**:
  1. `C:\Users\angel\Desktop\merkel\investment_os`
  2. `C:\Users\angel\Desktop\merkel\federales`
- **Directorios Prohibidos para Ejecución y Escritura**:
  - `C:\Users\angel\Desktop\TIA` (Detectado como espacio de trabajo inicial residual; sólo inspección de lectura realizada).
  - `C:\Users\angel\Desktop` (Directorio raíz de usuario; sólo inspección de lectura de accesos directos y caches).
- **Comprobación de Directorio Pre-Ejecución**: `execution_status = VERIFIED_AUTHORIZED_DIRECTORY` (CWD resuelto en `C:\Users\angel\Desktop\merkel\federales`).

---

## 2. Investigación de Residuos Externos (Desktop y TIA)

Se inventariaron sin modificar todos los elementos encontrados fuera de los dos repositorios autorizados:

| Ruta Absoluta | Tipo | Tamaño | Creación | Modificación | Origen Probable | Referenciado por Repositorio | Seguro Eliminar | Clasificación | Motivo de Eliminación / Retención |
| :--- | :---: | :---: | :---: | :---: | :--- | :---: | :---: | :---: | :--- |
| `...\TIA\outputs` | `DIRECTORY` | 0 B | 2026-09-04T18:08:41 | 2026-09-04T18:08:41 | Subdirectorio generado en TIA ... | NO | SÍ | `TEMPORARY_RESIDUE` | Directorio residual fuera de repositorios oficiales |
| `...\TIA\init.txt` | `FILE` | 16 B | 2026-09-04T17:19:51 | 2026-09-04T17:19:51 | Workspace placeholder... | NO | SÍ | `TEMPORARY_RESIDUE` | Archivo residual generado en carpeta no autorizada |
| `...\TIA\outputs\test_historical` | `DIRECTORY` | 0 B | 2026-09-04T18:08:41 | 2026-09-04T18:08:41 | Subdirectorio generado en TIA ... | NO | SÍ | `TEMPORARY_RESIDUE` | Directorio residual fuera de repositorios oficiales |
| `...\TIA\outputs\test_historical\test_run_amend` | `DIRECTORY` | 0 B | 2026-09-04T18:08:41 | 2026-09-04T18:08:41 | Subdirectorio generado en TIA ... | NO | SÍ | `TEMPORARY_RESIDUE` | Directorio residual fuera de repositorios oficiales |
| `...\TIA\outputs\test_historical\test_run_cutoff` | `DIRECTORY` | 0 B | 2026-09-04T18:08:41 | 2026-09-04T18:08:41 | Subdirectorio generado en TIA ... | NO | SÍ | `TEMPORARY_RESIDUE` | Directorio residual fuera de repositorios oficiales |
| `...\TIA\outputs\test_historical\test_run_nulls` | `DIRECTORY` | 0 B | 2026-09-04T18:08:41 | 2026-09-04T18:08:41 | Subdirectorio generado en TIA ... | NO | SÍ | `TEMPORARY_RESIDUE` | Directorio residual fuera de repositorios oficiales |
| `...\TIA\outputs\test_historical\test_run_reproducibility` | `DIRECTORY` | 0 B | 2026-09-04T18:08:41 | 2026-09-04T18:08:41 | Subdirectorio generado en TIA ... | NO | SÍ | `TEMPORARY_RESIDUE` | Directorio residual fuera de repositorios oficiales |
| `...\TIA\outputs\test_historical\test_run_amend\TEST_AMEND` | `DIRECTORY` | 0 B | 2026-09-04T18:08:41 | 2026-09-04T18:08:41 | Subdirectorio generado en TIA ... | NO | SÍ | `TEMPORARY_RESIDUE` | Directorio residual fuera de repositorios oficiales |
| `...\TIA\outputs\test_historical\test_run_amend\TEST_AMEND\historical_financial_series.json` | `FILE` | 10734 B | 2026-09-04T18:08:41 | 2026-09-04T18:08:41 | Output de test generado por in... | NO | SÍ | `TEMPORARY_RESIDUE` | Archivo residual generado en carpeta no autorizada |
| `...\TIA\outputs\test_historical\test_run_amend\TEST_AMEND\historical_series_audit.json` | `FILE` | 2133 B | 2026-09-04T18:08:41 | 2026-09-04T18:08:41 | Output de test generado por in... | NO | SÍ | `TEMPORARY_RESIDUE` | Archivo residual generado en carpeta no autorizada |
| `...\TIA\outputs\test_historical\test_run_cutoff\TEST` | `DIRECTORY` | 0 B | 2026-09-04T18:08:41 | 2026-09-04T18:08:41 | Subdirectorio generado en TIA ... | NO | SÍ | `TEMPORARY_RESIDUE` | Directorio residual fuera de repositorios oficiales |
| `...\TIA\outputs\test_historical\test_run_cutoff\TEST\historical_financial_series.json` | `FILE` | 10710 B | 2026-09-04T18:08:41 | 2026-09-04T18:08:41 | Output de test generado por in... | NO | SÍ | `TEMPORARY_RESIDUE` | Archivo residual generado en carpeta no autorizada |
| `...\TIA\outputs\test_historical\test_run_cutoff\TEST\historical_series_audit.json` | `FILE` | 1590 B | 2026-09-04T18:08:41 | 2026-09-04T18:08:41 | Output de test generado por in... | NO | SÍ | `TEMPORARY_RESIDUE` | Archivo residual generado en carpeta no autorizada |
| `...\TIA\outputs\test_historical\test_run_nulls\TEST_NULLS` | `DIRECTORY` | 0 B | 2026-09-04T18:08:41 | 2026-09-04T18:08:41 | Subdirectorio generado en TIA ... | NO | SÍ | `TEMPORARY_RESIDUE` | Directorio residual fuera de repositorios oficiales |
| `...\TIA\outputs\test_historical\test_run_nulls\TEST_NULLS\historical_financial_series.json` | `FILE` | 10692 B | 2026-09-04T18:08:41 | 2026-09-04T18:08:41 | Output de test generado por in... | NO | SÍ | `TEMPORARY_RESIDUE` | Archivo residual generado en carpeta no autorizada |
| `...\TIA\outputs\test_historical\test_run_nulls\TEST_NULLS\historical_series_audit.json` | `FILE` | 1584 B | 2026-09-04T18:08:41 | 2026-09-04T18:08:41 | Output de test generado por in... | NO | SÍ | `TEMPORARY_RESIDUE` | Archivo residual generado en carpeta no autorizada |
| `...\TIA\outputs\test_historical\test_run_reproducibility\MU` | `DIRECTORY` | 0 B | 2026-09-04T18:08:41 | 2026-09-04T18:08:41 | Subdirectorio generado en TIA ... | NO | SÍ | `TEMPORARY_RESIDUE` | Directorio residual fuera de repositorios oficiales |
| `...\TIA\outputs\test_historical\test_run_reproducibility\MU\historical_financial_series.json` | `FILE` | 89496 B | 2026-09-04T18:08:41 | 2026-09-04T18:08:41 | Output de test generado por in... | NO | SÍ | `TEMPORARY_RESIDUE` | Archivo residual generado en carpeta no autorizada |
| `...\TIA\outputs\test_historical\test_run_reproducibility\MU\historical_series_audit.json` | `FILE` | 118671 B | 2026-09-04T18:08:41 | 2026-09-04T18:08:41 | Output de test generado por in... | NO | SÍ | `TEMPORARY_RESIDUE` | Archivo residual generado en carpeta no autorizada |
| `...\.pytest_cache\.gitignore` | `FILE` | 37 B | 2026-09-04T18:05:59 | 2026-09-04T18:05:59 | Cache de pytest creado por eje... | NO | SÍ | `PYTHON_CACHE` | Cache de testing fuera de repositorios |
| `...\.pytest_cache\CACHEDIR.TAG` | `FILE` | 191 B | 2026-09-04T18:05:59 | 2026-09-04T18:05:59 | Cache de pytest creado por eje... | NO | SÍ | `PYTHON_CACHE` | Cache de testing fuera de repositorios |
| `...\.pytest_cache\README.md` | `FILE` | 302 B | 2026-09-04T18:05:59 | 2026-09-04T18:05:59 | Cache de pytest creado por eje... | NO | SÍ | `PYTHON_CACHE` | Cache de testing fuera de repositorios |
| `...\.pytest_cache\v\cache\lastfailed` | `FILE` | 241 B | 2026-09-04T18:05:59 | 2026-09-04T18:59:25 | Cache de pytest creado por eje... | NO | SÍ | `PYTHON_CACHE` | Cache de testing fuera de repositorios |
| `...\.pytest_cache\v\cache\nodeids` | `FILE` | 40742 B | 2026-09-04T18:05:59 | 2026-09-04T18:59:25 | Cache de pytest creado por eje... | NO | SÍ | `PYTHON_CACHE` | Cache de testing fuera de repositorios |
| `...\agnda.txt` | `FILE` | 367 B | 2026-07-10T16:52:53 | 2026-09-02T18:41:58 | Acceso directo / archivo perso... | NO | NO | `UNRELATED` | Archivo de usuario o acceso directo del sistema operativo |
| `...\Antigravity IDE.lnk` | `FILE` | 1433 B | 2026-08-28T10:51:54 | 2026-08-28T10:51:54 | Acceso directo / archivo perso... | NO | NO | `UNRELATED` | Archivo de usuario o acceso directo del sistema operativo |
| `...\Antigravity.lnk` | `FILE` | 2393 B | 2026-08-28T10:14:00 | 2026-08-28T10:14:00 | Acceso directo / archivo perso... | NO | NO | `UNRELATED` | Archivo de usuario o acceso directo del sistema operativo |
| `...\Call of Duty Black Ops III.url` | `FILE` | 222 B | 2025-12-23T22:49:28 | 2025-12-23T22:49:28 | Acceso directo / archivo perso... | NO | NO | `UNRELATED` | Archivo de usuario o acceso directo del sistema operativo |
| `...\CloverPit.url` | `FILE` | 223 B | 2026-04-20T16:48:38 | 2026-04-20T16:48:38 | Acceso directo / archivo perso... | NO | NO | `UNRELATED` | Archivo de usuario o acceso directo del sistema operativo |
| `...\Cyberpunk 2077.url` | `FILE` | 223 B | 2025-12-11T16:08:12 | 2025-12-11T16:08:12 | Acceso directo / archivo perso... | NO | NO | `UNRELATED` | Archivo de usuario o acceso directo del sistema operativo |
| `...\desktop.ini` | `FILE` | 282 B | 2025-12-04T11:22:18 | 2025-12-04T11:22:18 | Acceso directo / archivo perso... | NO | NO | `UNRELATED` | Archivo de usuario o acceso directo del sistema operativo |
| `...\Disco Elysium.url` | `FILE` | 222 B | 2026-01-02T23:36:43 | 2026-01-02T23:36:43 | Acceso directo / archivo perso... | NO | NO | `UNRELATED` | Archivo de usuario o acceso directo del sistema operativo |
| `...\Discord.lnk` | `FILE` | 2243 B | 2025-12-04T12:17:15 | 2026-01-15T18:42:20 | Acceso directo / archivo perso... | NO | NO | `UNRELATED` | Archivo de usuario o acceso directo del sistema operativo |
| `...\Filmin.lnk` | `FILE` | 2765 B | 2025-12-04T12:40:09 | 2025-12-04T12:40:09 | Acceso directo / archivo perso... | NO | NO | `UNRELATED` | Archivo de usuario o acceso directo del sistema operativo |
| `...\Google Gemini.lnk` | `FILE` | 3035 B | 2025-12-20T17:30:02 | 2025-12-20T17:30:02 | Acceso directo / archivo perso... | NO | NO | `UNRELATED` | Archivo de usuario o acceso directo del sistema operativo |
| `...\IBKR Desktop.lnk` | `FILE` | 1501 B | 2026-06-12T11:51:27 | 2026-07-05T17:54:12 | Acceso directo / archivo perso... | NO | NO | `UNRELATED` | Archivo de usuario o acceso directo del sistema operativo |
| `...\Joplin.lnk` | `FILE` | 2267 B | 2025-12-04T12:43:45 | 2025-12-04T12:43:45 | Acceso directo / archivo perso... | NO | NO | `UNRELATED` | Archivo de usuario o acceso directo del sistema operativo |
| `...\minecrafj launcrer.bat` | `FILE` | 10007 B | 2025-12-15T17:39:08 | 2025-12-15T17:48:18 | Acceso directo / archivo perso... | NO | NO | `UNRELATED` | Archivo de usuario o acceso directo del sistema operativo |
| `...\Obsidian.lnk` | `FILE` | 2255 B | 2026-08-29T09:14:31 | 2026-08-29T09:14:31 | Acceso directo / archivo perso... | NO | NO | `UNRELATED` | Archivo de usuario o acceso directo del sistema operativo |
| `...\Outlast.url` | `FILE` | 222 B | 2026-04-02T17:57:30 | 2026-04-02T17:57:30 | Acceso directo / archivo perso... | NO | NO | `UNRELATED` | Archivo de usuario o acceso directo del sistema operativo |
| `...\Prime Video.lnk` | `FILE` | 2889 B | 2025-12-04T12:14:29 | 2025-12-04T12:14:29 | Acceso directo / archivo perso... | NO | NO | `UNRELATED` | Archivo de usuario o acceso directo del sistema operativo |
| `...\SumatraPDF.lnk` | `FILE` | 2063 B | 2025-12-04T13:37:30 | 2025-12-04T13:37:30 | Acceso directo / archivo perso... | NO | NO | `UNRELATED` | Archivo de usuario o acceso directo del sistema operativo |

> [!IMPORTANT]
> **Regla de Auditoría Cumplida**: Ningún residuo ha sido eliminado durante esta auditoría. Se documenta su estatus para acción posterior del usuario.

---

## 3. Estado de los Repositorios Git

### Repositorio: `investment_os`
- **Ruta Absoluta**: `C:\Users\angel\Desktop\merkel\investment_os`
- **Rama Actual**: `main`
- **HEAD Commit**: `a8702a49635de32d7424539496bbfa47b4a7173f`
- **Estado Git**: `DIRTY`
- **Comando de Test**: `$env:PYTHONPATH='C:\Users\angel\Desktop\merkel\investment_os'; & 'C:\Users\angel\AppData\Local\Python\bin\python.exe' -m pytest tests -v`

#### Cambios Seguidos (Tracked Modifications):
- `[M ]` `main.py` (`TRACKED_MODIFICATION`)
- `[ M]` `src/__pycache__/candidate_loader.cpython-314.pyc` (`CACHE`)
- `[ M]` `src/__pycache__/metrics.cpython-314.pyc` (`CACHE`)
- `[ M]` `src/__pycache__/models.cpython-314.pyc` (`CACHE`)
- `[ M]` `src/__pycache__/screener.cpython-314.pyc` (`CACHE`)
- `[ M]` `src/candidate_loader.py` (`TRACKED_MODIFICATION`)
- `[ M]` `src/enrichment.py` (`TRACKED_MODIFICATION`)
- `[ M]` `src/metrics.py` (`TRACKED_MODIFICATION`)
- `[ M]` `src/models.py` (`TRACKED_MODIFICATION`)
- `[ M]` `src/providers/edgar_provider.py` (`TRACKED_MODIFICATION`)
- `[ M]` `src/providers/yfinance_provider.py` (`TRACKED_MODIFICATION`)
- `[ M]` `src/screener.py` (`TRACKED_MODIFICATION`)
- `[ M]` `tests/test_gates_and_architecture.py` (`TRACKED_MODIFICATION`)

#### Archivos No Seguidos (Untracked Files):
- `[??]` `audit_functional_equivalence.py` (`UNTRACKED_SOURCE`)
- `[??]` `benchmark.py` (`UNTRACKED_SOURCE`)
- `[??]` `config/strategies.py` (`UNTRACKED_SOURCE`)
- `[??]` `scripts/` (`TEMPORARY_SCRIPT`)
- `[??]` `src/filter_engine.py` (`UNTRACKED_SOURCE`)
- `[??]` `src/historical/` (`UNTRACKED_SOURCE`)
- `[??]` `src/historical_contracts.py` (`UNTRACKED_SOURCE`)
- `[??]` `src/historical_exporter.py` (`UNTRACKED_SOURCE`)
- `[??]` `src/screener_legacy.py` (`UNTRACKED_SOURCE`)
- `[??]` `src/security_master.py` (`UNTRACKED_SOURCE`)
- `[??]` `tests/test_filter_engine_generic.py` (`UNTRACKED_SOURCE`)
- `[??]` `tests/test_historical_exporter.py` (`UNTRACKED_SOURCE`)
- `[??]` `tests/test_historical_series.py` (`UNTRACKED_SOURCE`)
- `[??]` `tests/test_mid_large_v2_gates.py` (`UNTRACKED_SOURCE`)
- `[??]` `tests/test_screener_refactor.py` (`UNTRACKED_SOURCE`)
- `[??]` `tests/test_screener_regression_baseline.py` (`UNTRACKED_SOURCE`)
- `[??]` `tests/test_security_master_and_identity.py` (`UNTRACKED_SOURCE`)
- `[??]` `tests/test_small_cap_v2_gates.py` (`UNTRACKED_SOURCE`)

#### Archivos Ignorados Relevantes (`.gitignore`):
- `.pytest_cache/`
- `config/.env`
- `config/__pycache__/strategies.cpython-314.pyc`
- `data/`
- `outputs/`
- `scripts/__pycache__/`
- `src/__pycache__/enrichment.cpython-314.pyc`
- `src/__pycache__/filter_engine.cpython-314.pyc`
- `src/__pycache__/historical_contracts.cpython-314.pyc`
- `src/__pycache__/historical_exporter.cpython-314.pyc`
- `src/__pycache__/screener_legacy.cpython-314.pyc`
- `src/__pycache__/security_master.cpython-314.pyc`
- `src/__pycache__/validator.cpython-314.pyc`
- `src/historical/__pycache__/`
- `src/providers/__pycache__/`
- `tests/__pycache__/`

### Repositorio: `federales`
- **Ruta Absoluta**: `C:\Users\angel\Desktop\merkel\federales`
- **Rama Actual**: `main`
- **HEAD Commit**: `75b9ad0a8accb0340645ad3c3447a2bcbc6182ce`
- **Estado Git**: `DIRTY`
- **Comando de Test**: `$env:PYTHONPATH='C:\Users\angel\Desktop\merkel\federales'; & 'C:\Users\angel\AppData\Local\Python\bin\python.exe' -m pytest tests -v`

#### Cambios Seguidos (Tracked Modifications):
- *Ningún archivo modificado con seguimiento.*

#### Archivos No Seguidos (Untracked Files):
- `[??]` `config/strategies/mid_large/` (`UNTRACKED_SOURCE`)
- `[??]` `scripts/` (`TEMPORARY_SCRIPT`)
- `[??]` `src/engine/` (`UNTRACKED_SOURCE`)

#### Archivos Ignorados Relevantes (`.gitignore`):
- `.env`
- `.pytest_cache/`
- `data/`
- `tests/`

---

## 4. Inventario de Arquitectura Real

Clasificación estricta de componentes basada exclusivamente en código y tests existentes:

### Componentes en `investment_os`

| Componente | Archivo Fuente | Archivo de Test | Estado de Implementación | Notas de Auditoría |
| :--- | :--- | :--- | :---: | :--- |
| **SEC EDGAR Provider** | [`src/providers/edgar_provider.py`](file:///C:/Users/angel/Desktop/merkel/investment_os/src/providers/edgar_provider.py) | `tests/test_historical_exporter.py` | `IMPLEMENTED_AND_TESTED` | Cliente con rate limiting oficial SEC (10 req/s), exponential backoff y User-Agent formal. |
| **Market Data Provider (yfinance)** | [`src/providers/yfinance_provider.py`](file:///C:/Users/angel/Desktop/merkel/investment_os/src/providers/yfinance_provider.py) | `tests/test_gates_and_architecture.py` | `IMPLEMENTED_AND_TESTED` | Extraccion de precios, shares diluidas y market cap de mercado. |
| **Macro Data Provider** | [`src/providers/macro_provider.py`](file:///C:/Users/angel/Desktop/merkel/investment_os/src/providers/macro_provider.py) | `tests/test_gates_and_architecture.py` | `IMPLEMENTED_AND_TESTED` | Extraccion de tasa libre de riesgo (Treasury 10Y). |
| **Authoritative Security Master (Upstream)** | [`src/security_master.py`](file:///C:/Users/angel/Desktop/merkel/investment_os/src/security_master.py) | `tests/test_security_master_and_identity.py` | `IMPLEMENTED_AND_TESTED` | Carga y valida criptograficamente sec_security_master_snapshot_v1.json (SHA-256: 3315c609...). Impide mezclar CIKs o suplantar identidades. |
| **Filter AST & Evaluation Engine** | [`src/filter_engine.py`](file:///C:/Users/angel/Desktop/merkel/investment_os/src/filter_engine.py) | `tests/test_filter_engine_generic.py` | `IMPLEMENTED_AND_TESTED` | Motor dinamico de filtrado con logica jerarquica ALL, ANY, NOT, conversion de unidades y evaluacion de tolerancias. |
| **Screener Runner** | [`src/screener.py`](file:///C:/Users/angel/Desktop/merkel/investment_os/src/screener.py) | `tests/test_screener_refactor.py` | `IMPLEMENTED_AND_TESTED` | Ejecutor de screening por lotes con persistencia CSV/Parquet. |
| **Legacy Screener** | [`src/screener_legacy.py`](file:///C:/Users/angel/Desktop/merkel/investment_os/src/screener_legacy.py) | `tests/test_screener_regression_baseline.py` | `IMPLEMENTED_AND_TESTED` | Mantenido para tests de regresion comparativa con el motor refactorizado. |
| **Strategy Definitions (Mid/Large & Small Cap)** | [`config/strategies.py`](file:///C:/Users/angel/Desktop/merkel/investment_os/config/strategies.py) | `tests/test_mid_large_v2_gates.py, tests/test_small_cap_v2_gates.py` | `IMPLEMENTED_AND_TESTED` | Reglas de compuertas mecanicas y calidad para MID_LARGE_COMPOUNDER y SMALL_CAP_ASYMMETRY. |
| **Fundamental Metrics & TTM Reconstructor** | [`src/metrics.py`](file:///C:/Users/angel/Desktop/merkel/investment_os/src/metrics.py) | `tests/test_metrics.py` | `IMPLEMENTED_AND_TESTED` | Reconstruccion de cuartos discretos, agregacion TTM y ponderacion de dilucion. |
| **Historical Fact Extractor (SEC Archive)** | [`src/historical/extractor.py`](file:///C:/Users/angel/Desktop/merkel/investment_os/src/historical/extractor.py) | `tests/test_historical_series.py` | `IMPLEMENTED_AND_TESTED` | Lectura directa de companyfacts.zip, resolucion 10-K vs 10-K/A, corte temporal y preservacion de facts originales. |
| **Historical Concept Catalog** | [`src/historical/concept_catalog.py`](file:///C:/Users/angel/Desktop/merkel/investment_os/src/historical/concept_catalog.py) | `tests/test_historical_series.py` | `IMPLEMENTED_AND_TESTED` | Catalogo formal de mapeo de conceptos fundamentales a tags US-GAAP e IFRS. |
| **Historical Derivations (DA, Debt, Cash Composites)** | [`src/historical/derivations.py`](file:///C:/Users/angel/Desktop/merkel/investment_os/src/historical/derivations.py) | `tests/test_historical_series.py` | `IMPLEMENTED_AND_TESTED` | Composicion estricta sin duplicidades ni asunciones de cero no reportado. |
| **Historical Period & Fiscal Year Analyzer** | [`src/historical/period_analyzer.py`](file:///C:/Users/angel/Desktop/merkel/investment_os/src/historical/period_analyzer.py) | `tests/test_historical_series.py` | `IMPLEMENTED_AND_TESTED` | Manejo de anios fiscales de 52/53 semanas y periodos de transicion. |
| **Historical FCFF Component Auditor** | [`src/historical/fcff_auditor.py`](file:///C:/Users/angel/Desktop/merkel/investment_os/src/historical/fcff_auditor.py) | `tests/test_historical_series.py` | `IMPLEMENTED_AND_TESTED` | Diagnostico de disponibilidad de componentes de flujo de caja sin calcular valor productivo. |
| **Historical Series Exporter** | [`src/historical_exporter.py, src/historical/exporter.py`](file:///C:/Users/angel/Desktop/merkel/investment_os/src/historical_exporter.py, src/historical/exporter.py) | `tests/test_historical_exporter.py` | `IMPLEMENTED_AND_TESTED` | Genera historical_financial_series.json y historical_series_audit.json con hash criptografico reproducible. |
| **Contract Runtime Models** | [`src/models.py, src/historical/models.py, src/historical_contracts.py`](file:///C:/Users/angel/Desktop/merkel/investment_os/src/models.py, src/historical/models.py, src/historical_contracts.py) | `tests/test_historical_series.py` | `IMPLEMENTED_AND_TESTED` | Modelos Pydantic V2 para validacion de esquemas de datos. |

### Componentes en `federales`

| Componente | Archivo Fuente | Archivo de Test | Estado de Implementación | Notas de Auditoría |
| :--- | :--- | :--- | :---: | :--- |
| **Consumption Contracts (Historical)** | [`src/engine/contracts/historical_consumption.py, src/engine/contracts/historical.py`](file:///C:/Users/angel/Desktop/merkel/federales/src/engine/contracts/historical_consumption.py, src/engine/contracts/historical.py) | `tests/engine/test_historical_contract_integration.py` | `IMPLEMENTED_AND_TESTED` | Contrato de ingesta y mapeo con backwards-compatibility aliases. |
| **Production FCFF Contracts** | [`src/engine/contracts/historical_fcff.py`](file:///C:/Users/angel/Desktop/merkel/federales/src/engine/contracts/historical_fcff.py) | `tests/engine/test_phase2c_historical_fcff.py` | `IMPLEMENTED_AND_TESTED` | Contrato inmutable para series historicas de FCFF (Fase 2C). |
| **Normalization Methodology Contracts** | [`src/engine/contracts/fcff_normalization_assessment.py`](file:///C:/Users/angel/Desktop/merkel/federales/src/engine/contracts/fcff_normalization_assessment.py) | `tests/engine/test_phase3a_definitive_run.py` | `IMPLEMENTED_AND_TESTED` | Contratos para politicas de diagnostico, assessments y reportes agregados. |
| **Canonical Security Master (Federales)** | [`src/engine/security_master.py`](file:///C:/Users/angel/Desktop/merkel/federales/src/engine/security_master.py) | `tests/engine/test_security_master_and_identity.py` | `IMPLEMENTED_AND_TESTED` | Verificacion criptografica de identidad SEC (CIK <-> Ticker) en ingesta. |
| **FCFF Production Auditor (Fase 2C)** | [`src/engine/auditors/fcff_production_auditor.py`](file:///C:/Users/angel/Desktop/merkel/federales/src/engine/auditors/fcff_production_auditor.py) | `tests/engine/test_phase2c_source_forensic_audit.py` | `IMPLEMENTED_AND_TESTED` | Calcula el FCFF historico observado bajo politica fiscal e intereses 1.0.0. |
| **FCFF Normalization Methodology Auditor (Fase 3A)** | [`src/engine/auditors/fcff_normalization_auditor.py`](file:///C:/Users/angel/Desktop/merkel/federales/src/engine/auditors/fcff_normalization_auditor.py) | `tests/engine/test_phase3a_definitive_run.py` | `DIAGNOSTIC_ONLY` | Reconciliacion exacta sin tolerancia y diagnostico en 5 metodos. Bloqueado para valoracion. |
| **General Operating Valuation Profile (DCF/Reverse DCF Engine)** | [`src/engine/profiles/general_operating.py`](file:///C:/Users/angel/Desktop/merkel/federales/src/engine/profiles/general_operating.py) | `tests/engine/test_phase1_controlled_mu_and_economic_status.py` | `IMPLEMENTED_AND_TESTED` | DCF Enterprise Value, Reverse DCF biseccion, proteccion semantica ERR_LEVERED_FCF_USED_AS_FCFF y deduccion estricta de deuda neta. |
| **Unsupported Valuation Profile** | [`src/engine/profiles/unsupported.py`](file:///C:/Users/angel/Desktop/merkel/federales/src/engine/profiles/unsupported.py) | `tests/engine/test_adapter_and_plausibility.py` | `IMPLEMENTED_AND_TESTED` | Bloquea perfiles financieros y entidades no aptas. |
| **Legacy Deterministic Models Helper** | [`src/valuation/deterministic_models.py`](file:///C:/Users/angel/Desktop/merkel/federales/src/valuation/deterministic_models.py) | `Sin tests directos (usado por CLI)` | `PLACEHOLDER` | Script standalone con DCF simplificado que ignora deuda neta (equity_value = enterprise_value) y carece de tipado de flujos. |
| **Deterministic Scoring Engine** | [`src/synthesizer/scoring_engine.py`](file:///C:/Users/angel/Desktop/merkel/federales/src/synthesizer/scoring_engine.py) | `tests/deep_synthesizer_tests.py` | `IMPLEMENTED_NOT_INTEGRATED` | Calcula Company Score e Investment Score deterministamente, pero no esta cableado en fast_orchestrator.py. |
| **LLM Abstraction Layer (Groq & Gemini)** | [`src/llm/router.py, src/llm/providers/groq_provider.py, src/llm/providers/gemini_provider.py`](file:///C:/Users/angel/Desktop/merkel/federales/src/llm/router.py, src/llm/providers/groq_provider.py, src/llm/providers/gemini_provider.py) | `tests/test_llm_layer.py` | `IMPLEMENTED_AND_TESTED` | Router unificado con fallback automatico, rate limiting, control de concurrencia y reparacion de schema. |
| **FAST Context & Synthesizer Pipeline** | [`src/orchestration/fast_orchestrator.py, src/orchestration/fast_schemas.py`](file:///C:/Users/angel/Desktop/merkel/federales/src/orchestration/fast_orchestrator.py, src/orchestration/fast_schemas.py) | `tests/fast_agent_mock_test.py, tests/fast_input_tests.py` | `IMPLEMENTED_AND_TESTED` | Ejecutor cualitativo con salidas estructuradas en Pydantic y prompts en .agents/. |
| **Validator Runner** | [`src/orchestration/validator_runner.py`](file:///C:/Users/angel/Desktop/merkel/federales/src/orchestration/validator_runner.py) | `tests/integration_tests.py` | `IMPLEMENTED_AND_TESTED` | Ejecuta agente validador y construye validated_baseline aplicando used_value devuelto por el LLM. |
| **Ranking Runner** | [`src/orchestration/ranking_runner.py`](file:///C:/Users/angel/Desktop/merkel/federales/src/orchestration/ranking_runner.py) | `tests/integration_tests.py` | `DIAGNOSTIC_ONLY` | Ordena candidatos en base al score emitido por Synthesizer FAST. |
| **DEEP Context & Synthesizer Pipeline** | [`.agents/agents/deep_context_thesis/agent.md, .agents/agents/synthesizer_deep/agent.md`](file:///C:/Users/angel/Desktop/merkel/federales/.agents/agents/deep_context_thesis/agent.md, .agents/agents/synthesizer_deep/agent.md) | `tests/deep_context_tests.py` | `NOT_IMPLEMENTED` | Solo existen prompts y funciones mock; no existe runner ejecutable (deep_orchestrator.py). |
| **SEC History Extractor (Federales)** | [`src/engine/extraction/sec_history_extractor.py`](file:///C:/Users/angel/Desktop/merkel/federales/src/engine/extraction/sec_history_extractor.py) | `Sin tests asociados` | `REVOKED` | Implementacion duplicada de extraccion SEC en Federales. Codigo muerto no importado por ningun modulo. |
| **End-to-End Orchestrator** | [`src/orchestrator/init_run.py, src/orchestrator/batch_generator.py`](file:///C:/Users/angel/Desktop/merkel/federales/src/orchestrator/init_run.py, src/orchestrator/batch_generator.py) | `Sin tests completos` | `PARTIALLY_IMPLEMENTED` | Orquestacion fragmentada en scripts independientes sin pipeline continuo. |

---

## 5. Contratos y Fronteras (Duplicaciones Detectadas)

Se identificaron las siguientes violaciones de frontera de propiedad intelectual y arquitectura:

| Componente | Repositorio Actual | Propietario Correcto | Lógica Duplicada | Riesgo | Acción Requerida |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **SEC History Extractor (sec_history_extractor.py)** | `federales/src/engine/extraction/sec_history_extractor.py` | `investment_os/src/historical/extractor.py` | Lectura de archivos zip de SEC, resolucion de conceptos XBRL (CONCEPT_TAG_MAP), parseo de hechos y gestion de enmiendas. | Divergencia en criterios de extraccion y mantenimiento de codigo muerto. | Eliminar formalmente el modulo en federales. |
| **Security Master Snapshot (sec_security_master_snapshot_v1.json)** | `Ambos (investment_os/data/security_master y federales/data/security_master)` | `investment_os (productor) -> federales (consumidor)` | Archivo identico de 1.28 MB (SHA-256: 3315c609...). Logica de carga y verificacion criptografica duplicada. | Desincronizacion en caso de actualizacion del universo en un solo repositorio. | Formalizar a investment_os como unico repositorio que genera y versiona el snapshot; federales debe validar el hash sin duplicar la generacion. |
| **Scoring Logic (calculate_company_score / calculate_investment_score)** | `federales/src/synthesizer/scoring_engine.py vs fast_schemas.py (LLM)` | `federales (Motor Determinista de Python)` | El calculo del score de empresa y de inversion existe en Python pero fast_orchestrator.py le pide al LLM que invente/estime el final_score en el prompt. | Alucinacion de notas numericas, incoherencia con las reglas de penalizacion de la estrategia. | Conectar scoring_engine.py al final de fast_orchestrator.py y forzar que el LLM solo emita diagnostico cualitativo. |

---

## 6. Inventario de Contratos Versionados

| Nombre de Contrato | Repositorio Propietario | Versión | Productor | Consumidor | Modelo Runtime | Tests | Estado Actual |
| :--- | :---: | :---: | :--- | :--- | :--- | :--- | :---: |
| **CandidatesEnrichedContract** | `investment_os` | `1.0.0` | `src/screener.py` | `federales/src/orchestration/validator_runner.py, fast_orchestrator.py` | `src/models.py` | `tests/test_screener_refactor.py` | `ACTIVE_PRODUCTION` |
| **HistoricalFinancialSeriesContract** | `investment_os` | `1.0.0` | `src/historical_exporter.py` | `federales/src/engine/auditors/fcff_production_auditor.py` | `src/historical/models.py, src/historical_contracts.py` | `tests/test_historical_series.py, tests/test_historical_exporter.py` | `ACTIVE_PRODUCTION` |
| **HistoricalFcffSeries** | `federales` | `1.0.0` | `src/engine/auditors/fcff_production_auditor.py` | `src/engine/auditors/fcff_normalization_auditor.py` | `src/engine/contracts/historical_fcff.py` | `tests/engine/test_phase2c_historical_fcff.py` | `ACTIVE_PRODUCTION` |
| **FcffNormalizationMethodAssessment** | `federales` | `1.0.0` | `src/engine/auditors/fcff_normalization_auditor.py` | `None (valuation_eligibility = NOT_AUTHORIZED)` | `src/engine/contracts/fcff_normalization_assessment.py` | `tests/engine/test_phase3a_definitive_run.py` | `DIAGNOSTIC_VALID` |
| **ValuationInput / GeneralOperatingValuationData** | `federales` | `1.0.0` | `src/engine/adapters/historical_adapter.py (o fixtures)` | `src/engine/profiles/general_operating.py` | `src/engine/contracts/valuation_inputs.py` | `tests/engine/test_phase1_controlled_mu_and_economic_status.py` | `ACTIVE_PRODUCTION` |
| **GeneralOperatingValuationResult** | `federales` | `1.0.0` | `src/engine/profiles/general_operating.py` | `Persistencia de valoracion` | `src/engine/contracts/valuation_results.py` | `tests/engine/test_phase1_vertical.py` | `ACTIVE_PRODUCTION` |
| **ContextFastSchema** | `federales` | `1.0.0` | `fast_orchestrator.py (Context FAST Agent)` | `fast_orchestrator.py (Synthesizer FAST Agent)` | `src/orchestration/fast_schemas.py` | `tests/fast_agent_mock_test.py` | `ACTIVE_PRODUCTION` |
| **SynthesizerFastSchema** | `federales` | `1.0.0` | `fast_orchestrator.py (Synthesizer FAST Agent)` | `src/orchestration/ranking_runner.py` | `src/orchestration/fast_schemas.py` | `tests/fast_agent_mock_test.py` | `ACTIVE_PRODUCTION` |

### Anomalías e Inconsistencias Contractuales Detectadas:
1. **Aliases Legacy**: `federales/src/engine/contracts/historical.py` mantiene alias obsoletos (`HistoricalFinancialSeriesContract = HistoricalFinancialSeriesInput`, `HistoricalAnnualPeriod = HistoricalYearInput`).
2. **Uso de `Dict[str, Any]` sin tipar**: `ValuationInput.raw_fundamental_data` y `GeneralOperatingValuationData.metadata` permiten diccionarios arbitrarios sin validación Pydantic.
3. **Contratos Desconectados**: `src/synthesizer/scoring_engine.py` no está conectado a los esquemas Pydantic de salida de FAST (`SynthesizerFastSchema`).
4. **Esquemas No Probados**: `deep_context_thesis_schema.json` y `synthesizer_deep_schema.json` en `config/schemas/` carecen de modelos Pydantic y tests unitarios.

---

## 7. Linaje de Extremo a Extremo (MSFT y MCFT)

### Linaje: **MSFT** — MICROSOFT CORP (CIK: `0000789019`)
- **Estado Global**: `VERIFIED_UP_TO_DIAGNOSTIC_ISOLATED_FROM_DCF`

| Paso | Transición | Productor | Consumidor | Estado | Evidencia de Trazabilidad |
| :---: | :--- | :--- | :--- | :---: | :--- |
| 1 | **SEC_FACTS_TO_OBSERVATION** | `SEC EDGAR API / companyfacts.zip` | `investment_os.src.historical.extractor.py` | `VERIFIED` | CIK 0000789019 en companyfacts.zip (1.4 GB, official SEC snapshot) |
| 2 | **OBSERVATIONS_TO_HISTORICAL_CONTRACT** | `investment_os.src.historical.exporter.py` | `C:\Users\angel\Desktop\merkel\investment_os\outputs\historical\upstream_run_20260904_identity_verified\MSFT\historical_financial_series.json` | `VERIFIED` | Contract hash: 25a0b466f3650b5fa3696ba22829226f97f325d47f6866286a298b1789c7f24b (sha256: a44e3a33430969f8ea6c62f0243137fb9749f66fc3541d1551de6b7f2911d9b6) |
| 3 | **HISTORICAL_CONTRACT_TO_FEDERALES_ADAPTATION** | `investment_os.src.historical_contracts.py` | `federales.src.engine.contracts.historical_consumption.py` | `BROKEN` | upstream_artifact_hash coincide: False |
| 4 | **HISTORICAL_CONTRACT_TO_HISTORICAL_FCFF_SERIES** | `federales.src.engine.auditors.fcff_production_auditor.py` | `C:\Users\angel\Desktop\merkel\federales\data\runs\run_20260904_phase2c_verified\MSFT\historical_fcff_series.json` | `VERIFIED` | Phase 2C FCFF series hash: 79f84fa081fef05d212e180c1bab1f4e1797d2f27d28c099e9005de2fed80160 |
| 5 | **HISTORICAL_FCFF_TO_DIAGNOSTIC_NORMALIZATION** | `federales.data.runs.run_20260904_phase2c_verified` | `C:\Users\angel\Desktop\merkel\federales\data\runs\run_20260904_phase3a_normalization_final\MSFT\fcff_normalization_assessment.json` | `VERIFIED` | Reconciliation status: EXACT_MATCH (5/5 periodos exactos) |
| 6 | **DIAGNOSTIC_NORMALIZATION_TO_VALUATION_DCF** | `C:\Users\angel\Desktop\merkel\federales\data\runs\run_20260904_phase3a_normalization_final\MSFT\fcff_normalization_assessment.json` | `federales.src.engine.profiles.general_operating.py (ValuationEngine)` | `NOT_CONNECTED` | valuation_eligibility = 'NOT_AUTHORIZED'. Candidatos son DIAGNOSTIC_ONLY, prohibido su uso en valoracion. |

### Linaje: **MCFT** — MasterCraft Boat Holdings, Inc. (CIK: `0001638290`)
- **Estado Global**: `VERIFIED_UP_TO_DIAGNOSTIC_ISOLATED_FROM_DCF`

| Paso | Transición | Productor | Consumidor | Estado | Evidencia de Trazabilidad |
| :---: | :--- | :--- | :--- | :---: | :--- |
| 1 | **SEC_FACTS_TO_OBSERVATION** | `SEC EDGAR API / companyfacts.zip` | `investment_os.src.historical.extractor.py` | `VERIFIED` | CIK 0001638290 en companyfacts.zip (1.4 GB, official SEC snapshot) |
| 2 | **OBSERVATIONS_TO_HISTORICAL_CONTRACT** | `investment_os.src.historical.exporter.py` | `C:\Users\angel\Desktop\merkel\investment_os\outputs\historical\upstream_run_20260904_identity_verified\MCFT\historical_financial_series.json` | `VERIFIED` | Contract hash: 304c5c59cdc3ffff50f93548ccd82e2e0477325c07799650040ee80293ac3724 (sha256: 11b643e2f4512eef2d8d571bab2b8a22b5f96ae4e71fceebeefb2960daa0c8fe) |
| 3 | **HISTORICAL_CONTRACT_TO_FEDERALES_ADAPTATION** | `investment_os.src.historical_contracts.py` | `federales.src.engine.contracts.historical_consumption.py` | `BROKEN` | upstream_artifact_hash coincide: False |
| 4 | **HISTORICAL_CONTRACT_TO_HISTORICAL_FCFF_SERIES** | `federales.src.engine.auditors.fcff_production_auditor.py` | `C:\Users\angel\Desktop\merkel\federales\data\runs\run_20260904_phase2c_verified\MCFT\historical_fcff_series.json` | `VERIFIED` | Phase 2C FCFF series hash: 011db67c9c45304d2e90ad99f5fa2ddddf41a34510b336b8f7ce5ef7ddded4d2 |
| 5 | **HISTORICAL_FCFF_TO_DIAGNOSTIC_NORMALIZATION** | `federales.data.runs.run_20260904_phase2c_verified` | `C:\Users\angel\Desktop\merkel\federales\data\runs\run_20260904_phase3a_normalization_final\MCFT\fcff_normalization_assessment.json` | `VERIFIED` | Reconciliation status: EXACT_MATCH (5/5 periodos exactos) |
| 6 | **DIAGNOSTIC_NORMALIZATION_TO_VALUATION_DCF** | `C:\Users\angel\Desktop\merkel\federales\data\runs\run_20260904_phase3a_normalization_final\MCFT\fcff_normalization_assessment.json` | `federales.src.engine.profiles.general_operating.py (ValuationEngine)` | `NOT_CONNECTED` | valuation_eligibility = 'NOT_AUTHORIZED'. Candidatos son DIAGNOSTIC_ONLY, prohibido su uso en valoracion. |

---

## 8. Inventario de Runs y Últimos Artefactos Válidos

### Últimos Artefactos Válidos por Dominio:
- **HISTORICAL_CONTRACT**: `upstream_run_20260904_identity_verified (y upstream_run_20260904_repx_capex_verified)` (Ubicación: `investment_os/outputs/historical/`) — Estado: `VALID_BASELINE`
- **HISTORICAL_FCFF**: `run_20260904_phase2c_verified` (Ubicación: `federales/data/runs/run_20260904_phase2c_verified`) — Estado: `VALID_BASELINE`
- **DIAGNOSTIC_NORMALIZATION**: `run_20260904_phase3a_normalization_final` (Ubicación: `federales/data/runs/run_20260904_phase3a_normalization_final`) — Estado: `VALID_DIAGNOSTIC`
- **VALUATION**: `val_phase1_controlled_mu_v2 / val_phase1_controlled_001` (Ubicación: `federales/data/runs/`) — Estado: `VALID_BASELINE (PROVISIONAL por WACC manual e ingresos no normalizados)`
- **SCORING**: `fast_run_final_001` (Ubicación: `federales/data/runs/fast_run_final_001`) — Estado: `DIAGNOSTIC_HEURISTIC (Scores generados por LLM; formulas deterministas en scoring_engine.py sin integrar)`
- **RANKING**: `fast_run_final_001` (Ubicación: `federales/data/runs/fast_run_final_001/ranking`) — Estado: `DIAGNOSTIC_ONLY`

### Inventario Completo de Runs en `federales/data/runs/`:

| Run ID | Fase | Estado de Auditoría | Revocado | Superseded | Apto como Input | Creación |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `benchmark_val_001` | `UNKNOWN` | `UNKNOWN` | NO | NO | NO | 2026-09-04T06:15:18 |
| `fast_run_001` | `PHASE_2_FAST` | `VALID_DIAGNOSTIC` | NO | SÍ | NO | 2026-09-01T13:01:09 |
| `fast_run_final_001` | `PHASE_2_FAST` | `VALID_DIAGNOSTIC` | NO | SÍ | NO | 2026-09-02T19:15:42 |
| `fast_run_llm_migrated_001` | `PHASE_2_FAST` | `VALID_DIAGNOSTIC` | NO | SÍ | NO | 2026-09-03T16:22:03 |
| `fast_run_regression_001` | `PHASE_2_FAST` | `TEMPORARY` | NO | SÍ | NO | 2026-09-02T19:05:45 |
| `real_test_phase2a` | `UNKNOWN` | `UNKNOWN` | NO | NO | NO | 2026-09-04T13:14:56 |
| `run_20260904_phase2c_verified` | `PHASE_2C` | `VALID_BASELINE` | NO | NO | SÍ | 2026-09-04T17:07:40 |
| `run_20260904_phase3a_normalization` | `PHASE_3A` | `REVOKED` | SÍ | SÍ | NO | 2026-09-04T17:21:44 |
| `run_20260904_phase3a_normalization_corrected` | `PHASE_3A` | `REVOKED` | SÍ | SÍ | NO | 2026-09-04T17:32:01 |
| `run_20260904_phase3a_normalization_final` | `PHASE_3A` | `VALID_DIAGNOSTIC` | NO | NO | SÍ | 2026-09-04T18:58:55 |
| `test_run` | `TEST_FIXTURE` | `TEMPORARY` | NO | SÍ | NO | 2026-09-02T18:56:11 |
| `test_run_35` | `TEST_FIXTURE` | `TEMPORARY` | NO | SÍ | NO | 2026-09-02T18:56:18 |
| `test_val_001` | `TEST_FIXTURE` | `TEMPORARY` | NO | SÍ | NO | 2026-09-02T19:03:33 |
| `test_val_groq_001` | `TEST_FIXTURE` | `TEMPORARY` | NO | SÍ | NO | 2026-09-03T16:22:29 |
| `test_val_small_001` | `TEST_FIXTURE` | `TEMPORARY` | NO | SÍ | NO | 2026-09-02T19:16:59 |
| `upstream_run_20260904_fase2a` | `PHASE_2B_UPSTREAM_MIRROR` | `SUPERSEDED_BY_PHASE2C` | NO | SÍ | NO | 2026-09-04T13:31:59 |
| `upstream_run_20260904_identity_verified` | `PHASE_2B_UPSTREAM_MIRROR` | `SUPERSEDED_BY_PHASE2C` | NO | SÍ | NO | 2026-09-04T16:38:09 |
| `upstream_run_20260904_repx_capex_verified` | `PHASE_2B_UPSTREAM_MIRROR` | `SUPERSEDED_BY_PHASE2C` | NO | SÍ | NO | 2026-09-04T16:57:42 |
| `validation_test_001` | `UNKNOWN` | `UNKNOWN` | NO | NO | NO | 2026-08-29T20:29:21 |
| `val_phase1_controlled_001` | `PHASE_1` | `VALID_BASELINE` | NO | SÍ | NO | 2026-09-04T11:04:07 |
| `val_phase1_controlled_mu_v2` | `PHASE_1` | `VALID_BASELINE` | NO | SÍ | NO | 2026-09-04T11:19:25 |
| `val_phase1_mu_pure_upstream` | `PHASE_1` | `TEMPORARY` | NO | SÍ | NO | 2026-09-04T11:19:25 |
| `val_phase1_real_mu_upstream` | `PHASE_1` | `TEMPORARY` | NO | SÍ | NO | 2026-09-04T11:34:54 |
| `val_phase2a_historical` | `UNKNOWN` | `UNKNOWN` | NO | NO | NO | 2026-09-04T12:34:13 |
| `_template` | `TEST_FIXTURE` | `TEMPORARY` | NO | SÍ | NO | 2026-08-30T21:35:10 |

---

## 9. Auditoría del Motor de Valoración

### Identidad del Flujo de Caja:
- **Representación de `fcf_ttm`**: En candidates_enriched.parquet representa CFO - CapEx (flujo de caja libre apalancado / proxy observado). En HistoricalFcffSeries representa FCFF no apalancado formal con ajuste fiscal e intereses.
- **Bases Admitidas por DCF**: `TTM, NORMALIZED_5Y_AVG, LEVERED_CASH_FLOW_PROXY`
- **Tipado del Flujo**: Estrictamente tipado via FcfBaseTypeEnum (FcfBaseTypeEnum.TTM, NORMALIZED_5Y_AVG, LEVERED_CASH_FLOW_PROXY).
- **Protección Semántica Contra Flujo Apalancado**: IMPLEMENTADO y ACTIVO: Linea 372 de general_operating.py genera incidencia BLOCKING ERR_LEVERED_FCF_USED_AS_FCFF y aborta el calculo si LEVERED_CASH_FLOW_PROXY se combina con WACC.
- **Riesgo en Helper Legacy**: deterministic_models.py (src/valuation/) carece de tipado y descuenta flujos genericos sin validar si son apalancados o no.

### Arquitectura del DCF (`general_operating.py`):
- **Modelo**: Enterprise Value DCF (FCFF descontado con WACC).
- **Tasa de Descuento**: WACC parametrizado en WaccParameters.
- **Enterprise Value**: Suma de flujos descontados en horizonte explicito + Terminal Value descontado.
- **Tratamiento de Deuda Neta**: Deducido estrictamente de Enterprise Value (Equity Value = EV - Net Debt). Prohibido asumir deuda cero por defecto (ERR_MISSING_NET_DEBT). En deterministic_models.py se ignora (equity_value = enterprise_value).
- **Tratamiento de Acciones y Dilución**: Acciones diluidas TTM proyectadas con senda de dilucion anual (shares_projected = shares_diluted_ttm * (1 + annual_dilution_rate)^years).
- **Valor Terminal**: Modelo de Gordon Growth: (FCFF_horizonte * (1 + g)) / (WACC - g), con salvaguarda de spread minimo (WACC - g >= 1.5%).
- **Convención Temporal**: Descuento a fin de periodo (1 + WACC)^t. No se aplica convencion de mitad de anio.
- **Sensibilidades y Reverse DCF**: Reverse DCF biseccion para resolver CAGR implicito; calculo de impacto de shock de crecimiento (-2pp) y shock de WACC (+1pp).

### Normalización y WACC:
- **Métodos Diagnósticos**: `HISTORICAL_MEDIAN, HISTORICAL_MEAN, RECENCY_WEIGHTED_MEAN, MEDIAN_FCFF_MARGIN_CURRENT_REV, MEDIAN_FCFF_MARGIN_HISTORICAL_MEDIAN_REV`
- **Métodos Conectados a DCF**: `NINGUNO. valuation_eligibility = 'NOT_AUTHORIZED' en todo el catalogo de candidatos de Fase 3A.`
- **Bloqueos Declarados**: `SYSTEMATIC_TAX_EXCLUSION (MU), STRUCTURAL_BREAK_REQUIRES_REVIEW (NVDA), UNALIGNED_REVENUE_REFERENCE (AVGO)`
- **WACC y Capacidad para Alcanzar `VALIDATED`**: BLOQUEADO: general_operating.py exige WaccSourceTypeEnum.EXTERNAL_VERIFIED para emitir valuation_status = VALIDATED. Al usar asuncion manual, toda valoracion queda forzada a PROVISIONAL.

---

## 10. Auditoría de Agentes

| Agente | Modo | Contrato Entrada | Contrato Salida | Campos Deterministas | Campos Cualitativos | Estado Operativo |
| :--- | :---: | :--- | :--- | :--- | :--- | :---: |
| **Context FAST Agent** | `FAST` | `CandidatesEnrichedContract + quantitative_baseline` | `ContextFastSchema` | `Ninguno` | `5 campos` | `OPERATIONAL` |
| **Synthesizer FAST Agent** | `FAST` | `ContextFastSchema + quantitative_baseline` | `SynthesizerFastSchema` | `score_calculation.final_score (ANOMALIA: campo numerico estimado por LLM)` | `5 campos` | `OPERATIONAL_WITH_HEURISTIC_LEAK` |
| **Validator Agent** | `FAST / HYBRID` | `Row de Parquet con issues de validacion` | `ValidationResult (validated_baseline)` | `used_value` | `2 campos` | `OPERATIONAL_UNVERIFIED_EVIDENCE` |
| **Ranking Runner** | `BATCH_DETERMINISTIC` | `synthesizer_fast.json por empresa` | `SynthesizerRankingSchema (ranking.json, csv, md)` | `fast_score, rank` | `2 campos` | `OPERATIONAL_DIAGNOSTIC_ONLY` |
| **Context DEEP Agent** | `DEEP` | `ContextFastSchema + 10-K filings profundos` | `DeepContextThesisSchema` | `Ninguno` | `3 campos` | `DESIGN_ONLY` |
| **Synthesizer DEEP Agent** | `DEEP` | `DeepContextThesisSchema + DCF outputs` | `SynthesizerDeepSchema` | `Ninguno` | `3 campos` | `DESIGN_ONLY` |

### Comprobaciones Críticas sobre los Agentes:
- **fast_calculates_python_data**: SI: final_score, pre_constraint_score y penalizaciones se solicitan al LLM en SynthesizerFastSchema en vez de llamar a scoring_engine.py.
- **synthesizer_values_or_scores**: SI: El Synthesizer FAST emite puntuacion cuantitativa y evalua señales de valoracion.
- **deep_implementation_status**: Solo disenado en prompts markdown (.agents/agents/deep_*); no existe orchestrator ejecutable.
- **agents_modify_deterministic_metrics**: En el flujo actual de ValidatorRunner, el LLM puede devolver used_value que sobreescribe campos en validated_baseline sin comprobacion de hechos SEC en Python.
- **validator_completes_without_evidence**: SI: validator_runner.py inyecta used_value en validated_baseline confiando en el texto del LLM si el status es VALIDATED o VALIDATED_WITH_ADJUSTMENT.
- **ranking_consumes_comparable_results**: PARCIAL: Ranking ordena por fast_score, pero dicho score proviene de estimaciones subjetivas del LLM que pueden mezclar calidades dispares de datos.

---

## 11. Batería de Tests y Métricas de Ejecución

Se ejecutó la suite completa de pruebas en ambos repositorios bajo su entorno oficial de Python 3.14:

| Repositorio | Comando Ejecutado | Tests Colectados | Pasados | Fallidos | Errores | Warnings | Duración | Código Salida |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **investment_os** | `$env:PYTHONPATH='C:\Users\angel\Desktop\merkel\investment_os'; & 'C:\Users\angel\AppData\Local\Python\bin\python.exe' -m pytest tests -v` | 87 | **87** | 0 | 0 | 3 | 10.36s | `0` |
| **federales** | `$env:PYTHONPATH='C:\Users\angel\Desktop\merkel\federales'; & 'C:\Users\angel\AppData\Local\Python\bin\python.exe' -m pytest tests -v` | 263 | **263** | 0 | 0 | 5 | 2.84s | `0` |

> [!NOTE]
> 100% de tests pasando en ambos repositorios (87/87 en `investment_os`, 263/263 en `federales`). Ningún test fue modificado para superar la auditoría.

---

## 12. Diferencias entre Documentación y Realidad

| Afirmación Documentada | Clasificación de Realidad | Evidencia Observada en Código / Artefactos |
| :--- | :---: | :--- |
| **Las series de FCFF de Fase 2C son canónicas e inmutables** | `VERIFIED_BY_CODE_AND_ARTIFACT` | run_20260904_phase2c_verified contiene los 6 tickers con hashes criptograficos verificados y cero modificaciones. |
| **Fase 3A definitiva utiliza exactamente las series de Fase 2C sin tolerancias** | `VERIFIED_BY_CODE_AND_ARTIFACT` | 30/30 periodos en EXACT_MATCH en run_20260904_phase3a_normalization_final, verificado por 14 tests automatizados. |
| **Fase 3B (Politica fiscal normalizada) esta implementada en el pipeline** | `DOCUMENTED_NOT_IMPLEMENTED` | No existe normalized_tax_assessment.py ni run_phase3b_tax_audit.py. Desarrollo estrictamente detenido por orden de usuario. |
| **Los candidatos de normalizacion de Fase 3A alimentan el modelo DCF** | `CONTRADICTED_BY_CODE` | valuation_eligibility = 'NOT_AUTHORIZED' en todos los candidatos y assessments; DCF no tiene conexion con candidatos diagnosticos. |
| **El script deterministic_models.py descuenta deuda neta en DCF** | `CONTRADICTED_BY_CODE` | deterministic_models.py linea 17: 'equity_value = enterprise_value # Ignoring net debt for this minimal example'. |
| **Pipeline DEEP esta completamente implementado** | `DOCUMENTED_NOT_IMPLEMENTED` | Solo existen prompts markdown (.agents/agents/deep_*) y tests aislados con diccionarios simulados; no existe deep_orchestrator.py. |
| **Synthesizer FAST emite scores basados en scoring_engine.py** | `CONTRADICTED_BY_CODE` | fast_orchestrator.py pide el final_score directamente al LLM; scoring_engine.py no es importado ni llamado en el pipeline FAST. |
| **Validator valida y ajusta datos cotejando contra filings SEC** | `CONTRADICTED_BY_CODE` | validator_runner.py aplica used_value devuelto por el LLM en validated_baseline sin comprobacion independiente de filings. |

---

## 13. Evaluación de Preparación por Bloque (15 Bloques)

| Bloque Funcional | Estado | Evidencia | Requisitos Faltantes | Dependencias Bloqueantes | Acción Recomendada |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **Filtrado (Screening)** | `READY` | 87 tests pasando en investment_os. Multi-gate, ast parser, separacion mid/large vs small cap operativos. | Ninguno para screening inicial. | Ninguna. | Mantener congelado. |
| **Historicos (SEC Fact Extraction)** | `READY` | Extraccion de facts de 10-K, deduplicacion, corte temporal y generacion de contratos verificada. | Ninguno. | Ninguna. | Mantener como fuente canonica upstream. |
| **FCFF Historico Observado** | `READY` | Fase 2C aceptada formalmente (run_20260904_phase2c_verified). Hashes inmutables. | Ninguno. | Ninguna. | Mantener inmutable. |
| **Normalizacion Metodologica** | `READY_WITH_LIMITATIONS` | Fase 3A definitiva aceptada como diagnostico (run_20260904_phase3a_normalization_final). | Fase 3B (politica fiscal normalizada) para resolver sesgo de seleccion en MU/AVGO/REPX. | Aprobacion de la especificacion de politica fiscal normalizada. | Desarrollar Fase 3B en cuanto sea autorizada. |
| **WACC** | `NOT_READY` | ValuationInput solo admite MANUAL_CONTROLLED_ASSUMPTION, forzando estado PROVISIONAL en DCF. | Pipeline determinista de derivacion de WACC de mercado (CAPM, beta fundamental, spread de deuda). | Diseno de politica de WACC verificada. | Implementar modulo determinista de calculo y versionado de WACC. |
| **Escenarios** | `READY_WITH_LIMITATIONS` | Intervalos de Reverse DCF y sensibilidades basicas implementadas. | Motor formal de escenarios macro y operativos (Bull/Base/Bear). | Definicion contractual de escenarios. | Disenar contrato MultiScenarioValuation. |
| **DCF (Discounted Cash Flow)** | `READY_WITH_LIMITATIONS` | GeneralOperatingProfileExecutor implementa logica estricta de EV, deduccion de deuda y proteccion contra flujos apalancados. | Conexion a flujos normalizados autorizados y WACC validado. | Fase 3B (normalizacion productiva) y WACC determinista. | Conectar candidatos normalizados una vez aprobada la Fase 3B. |
| **Company Assessment** | `NOT_READY` | Logica en scoring_engine.py esta desconectada del pipeline FAST. | Cableado de Company Score determinista en el orquestador. | Refactorizacion de fast_orchestrator.py. | Integrar scoring_engine.py con la salida de FAST. |
| **Investment Score** | `NOT_READY` | calculate_investment_score existe en scoring_engine.py pero no se ejecuta en produccion. | Integracion con la valoracion DCF y el gap de expectativas de Reverse DCF. | Conexion DCF determinista. | Cablear Investment Score a los resultados de GeneralOperatingProfileExecutor. |
| **Decision Engine** | `NOT_READY` | next_action lo decide el LLM sin matriz formal de decision en codigo. | Matriz de decision determinista basada en Company Score, Margin of Safety y Calidad de Datos. | Company Score e Investment Score integrados. | Construir DecisionEngine determinista en Python. |
| **FAST Agents** | `READY_WITH_LIMITATIONS` | Context FAST y Synthesizer FAST funcionan con Groq y fallback a Gemini. | Separar analisis cualitativo de la emision de notas numericas. | Scoring engine integration. | Eliminar campos numericos libres de SynthesizerFastSchema. |
| **DEEP Agents** | `NOT_STARTED` | Solo existen archivos .agents/agents/deep_*. No hay codigo ejecutable. | Diseno e implementacion de deep_orchestrator.py y sus contratos. | Pipeline FAST y Valoracion estabilizados. | Mantener para fase posterior. |
| **Ranking** | `READY_WITH_LIMITATIONS` | ranking_runner.py genera ranking.json, ranking.csv y ranking.md ordenando por fast_score. | Consumo de scores deterministas comparables en vez de notas subjetivas de LLM. | Integracion de scoring_engine.py. | Actualizar ranking_runner para ordenar por score determinista. |
| **Orquestacion Transversal** | `NOT_READY` | Los procesos requieren scripts manuales sucesivos. | Pipeline maestro unificado con gestion de estados y checkpoints. | Estabilizacion de contratos entre fases. | Construir MasterOrchestrator tras completar la Fase 3B. |
| **Validacion Final de Inversion** | `NOT_READY` | No existe compuerta automatica final para validar la tesis completa antes de cartera. | Criterios de validacion de tesis y consistencia holistica. | Todos los bloques previos. | Disenar comite de validacion final. |

---

## 14. Riesgos, Deuda Técnica y Bloqueos

1. **Riesgo de Sesgo de Selección en Normalización**: Normalizar sin reconstruir ejercicios excluidos exclusivamente por impuestos (MU, AVGO, REPX) distorsiona la media/mediana histórica.
2. **Fuga Heurística en Scoring de Agentes**: `Synthesizer FAST` emite notas cuantitativas libres en vez de consumir el motor determinista de Python (`scoring_engine.py`).
3. **Ausencia de WACC Determinista**: Al no existir un cálculo de WACC verificado de mercado, el motor de DCF queda permanentemente confinado al estado `PROVISIONAL`.
4. **Código Muerto en Federales**: El archivo `sec_history_extractor.py` duplica la extracción SEC de `investment_os` y debe eliminarse.
5. **Fragmentación Operativa**: La ejecución depende de scripts dispersos sin un orquestador maestro transversal.

---

## 15. Hoja de Ruta Restante

1. **Fase 3B (Prioridad 1)**: Política fiscal normalizada determinista y reconstrucción auditable de huecos fiscales.
2. **Fase 4A**: Conexión formal y autorizada de candidatos normalizados al perfil de valoración `GeneralOperatingProfileExecutor`.
3. **Fase 4B**: Módulo determinista de cálculo de WACC de mercado para desbloquear el estado `VALIDATED`.
4. **Fase 5A**: Integración obligatoria de `scoring_engine.py` en `fast_orchestrator.py` y saneamiento de `validator_runner.py`.
5. **Fase 5B**: Orquestador maestro integral y comisiones de validación.

---

## 16. Próxima Acción Recomendada

### `NEXT_ACTION`: **Implementar y autorizar la Fase 3B (Politica Fiscal Normalizada y Reconstruccion de Flujos)**
- **RATIONALE**: La Fase 3A definitiva demostro que excluir ejercicios fiscales por anomalias impositivas (como el valle ciclico FY2023 de MU o la deduccion extraordinaria FY2025 de AVGO) induce sesgo de seleccion severo. Para que los flujos puedan conectarse de forma valida al DCF, se debe aplicar una tasa impositiva corporativa normalizada determinista (e.g. 21% marginal o mediana historica) sobre el EBIT antes de normalizar el FCFF.
- **REQUIRED_INPUTS**:
  - Contrato HistoricalFinancialSeriesInput de Fase 2A/2B para las entidades evaluadas
  - Contrato HistoricalFcffSeries de Fase 2C (run_20260904_phase2c_verified)
  - Diagnostico de huecos y observaciones de Fase 3A (run_20260904_phase3a_normalization_final)
  - Especificacion formal de la politica fiscal normalizada
- **SUCCESS_CRITERIA**:
  - Creacion de contrato auditado NormalizedTaxAssessment con hash determinista
  - Reconstruccion explicita y auditable del FCFF de ejercicios excluidos por politica impositiva
  - Resolucion del sesgo de seleccion en MU sin excluir el valle del ciclo
  - Aprobacion formal del informe de normalizacion antes de conectar flujos al DCF

> [!WARNING]
> **Regla de Auditoría Cumplida**: `NEXT_ACTION` NO ha sido ejecutada. Se somete formalmente a revisión y decisión del usuario.