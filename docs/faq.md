# Preguntas frecuentes (FAQ)

Respuestas directas a las dudas más habituales al instalar y usar **Honey Money**. Para más detalle técnico o definiciones de términos, consulta también [Datos, privacidad y vigencia](usuario/datos-y-vigencia.md) y [Glosario y limitaciones](usuario/glosario-y-limites.md).

---

### ¿Puedo probar la app sin configurar nada ni descargar datos de la SEC?
Sí. Una vez instalada, ejecuta:

```bash
honey_money demo
```

Crea una base SQLite temporal con cuatro empresas ficticias (`ALDR`, `VLTR`, `KSTR` y `BORL`), abre la web en local con un aviso de **MODO DEMO** y no requiere internet ni claves. Si ya tenías una base de datos real, permanece intacta.

---

### ¿Por qué solo cubre empresas de Estados Unidos?
Porque toda la capa fundamental se apoya en **SEC EDGAR** (`companyfacts.zip` y los informes oficiales `10-K`, `10-Q`, `8-K`, `Form 4` y `13D/G`), que ofrecen datos estandarizados, gratuitos y con histórico profundo desde 2011. Europa y otros mercados no disponen de un repositorio XBRL unificado equivalente y gratuito.

---

### ¿Hace falta pagar alguna API de inteligencia artificial?
No. Honey Money **no usa APIs de pago** y puedes elegir en **Ajustes** entre dos formas de trabajar:

1. **Modo mecánico (sin LLM):** 100 % gratuito y determinista en Python. Calcula filtros FAST, escenarios DEEP por tasas base, plan técnico, cartera, seguimiento numérico y calendario. Los análisis DEEP se etiquetan claramente como *«Mecánico · fiabilidad baja»* porque no leen el texto de los informes.
2. **Con asistente de tu suscripción:** si ya tienes suscripción y cliente local de **Codex**, **Antigravity** o **Claude Code**, Honey Money escribe cada petición en una cola local (`data/deep/queue/`) y lanza tu asistente en segundo plano con las instrucciones de `config/deep_prompts/deep_llm_skill.md`, limpiando las variables de API del entorno para no gastar tokens de pago.

Más detalle en [Con LLM o en modo mecánico](usuario/ia-y-modo-mecanico.md).

---

### ¿Cuánto tarda la primera ejecución real (`honey_money run`)?
La primera vez descarga el archivo `companyfacts.zip` completo de la SEC (más de 1 GB) y construye la caché incremental de precios de mercado de unas 6.000 cotizadas estadounidenses, lo que puede llevar varios minutos según tu conexión y si activas `MASSIVE_API_KEY`. A partir de ahí, las ejecuciones posteriores son incrementales y suelen resolverse en menos de un minuto.

---

### ¿Qué claves gratuitas merecen la pena?
- **Obligatoria para datos reales:** `SEC_USER_AGENT` en `.env` (solo tu nombre y correo electrónico; no requiere registro ni clave secreta).
- **Opcionales gratuitas:**
  - `FINNHUB_API_KEY`: añade noticias de contexto en DEEP/Novedades y fechas confirmadas de resultados.
  - `TWELVE_DATA_API_KEY`: histórico diario OHLCV para Análisis técnico (si falta o se agota cuota, respalda con Yahoo Finance).
  - `MASSIVE_API_KEY`: descarga el cierre diario agrupado de todo el mercado estadounidense en una sola llamada por sesión (si falta, usa la caché incremental de Yahoo Finance).

---

### ¿Dónde se guardan mis datos y mi cartera? ¿Se sube algo a internet?
Todo se guarda **únicamente en tu ordenador**, dentro de la carpeta `data/` (excluida de git por `.gitignore`):

- Base de datos principal: `data/federales.db` (tu cartera, Watchlist, análisis DEEP, notas del Diario y ajustes personales).
- Cachés regenerables: `data/cache/`, `data/sec_edgar/` y `data/market_data/`.
- Copias de seguridad: desde **Ajustes** puedes descargar una copia consistente de tu base SQLite en un clic y restaurarla cuando quieras.

Honey Money nunca envía tu cartera ni tus notas a ningún servidor propio.

---

### ¿Por qué el fichero de base de datos se llama `data/federales.db`?
`federales` fue el nombre interno del proyecto durante su desarrollo inicial. Al publicar **Honey Money v1.0** se migró el comando oficial a `honey_money` y toda la interfaz y documentación a la marca definitiva, manteniendo el nombre de fichero `data/federales.db` para no romper ni migrar innecesariamente bases de datos existentes.

---

### ¿Honey Money calcula impuestos (FIFO, regla de los 2 meses, modelo 720)?
No. Lleva el control de rentabilidad real en EUR y USD (TWR, TIR, dividendos y divisa), pero el cálculo fiscal queda fuera del alcance de esta versión.

---

### ¿Puedo añadir una empresa que ya tengo en mi bróker aunque no haya pasado FAST/DEEP?
Sí. En **Cartera**, el formulario de registro permite dar de alta empresas estadounidenses externas (`EXTERNAL`) en una tabla separada para que no se mezclen con las empresas analizadas por tus estrategias.

### ¿Puedo leer la guía como una web, con buscador?

Sí. Instala el extra de documentación y arranca el servidor de la guía:

```bash
pip install -e ".[docs]"
python -m mkdocs serve
```

Se abre en `http://127.0.0.1:8000`. Si la aplicación ya usa ese puerto, añade `-a 127.0.0.1:8001` y abre esa dirección.
