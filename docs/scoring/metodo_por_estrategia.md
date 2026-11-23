# Método de valoración de FAST por estrategia — propuesta

Estado: **decidido en lo esencial** (2026-11-21). Lo redacta la sesión central. Las decisiones del usuario están en la sección 9 y prevalecen sobre la propuesta de las secciones 3 a 8 donde la contradigan. Es el diseño de partida de la Fase 0.9.

Las cifras de la sección 1 salen de una ejecución offline de mid/large a 2026-11-21 con el código actual (86 candidatas, 81 puntuadas). Ojo: esa ejecución todavía tiene los errores de datos de la 0.7, como la deuda inflada o el beneficio bruto antiguo, que se corrigen en la 0.8. Sirve para ver el **comportamiento del método**, no para sacar conclusiones sobre empresas concretas.

---

## Resumen

**El problema.** El Company Score actual tiene tres fallos de diseño:
- **No mira el precio.** Entre las 12 empresas que pasan a DEEP, el precio sobre el flujo de caja libre va de 8 (ADBE) a 60 (MSFT), y el score no distingue entre ellas.
- **Es una media que compensa.** Un riesgo letal resta pocos puntos, porque lo tapan las demás notas buenas.
- **Usa las mismas curvas para todos los tipos de negocio.** Ninguna de las 31 empresas con margen bruto inferior al 50 % llega a DEEP.

Además, solo existe para mid/large.

**La propuesta.** Un único motor, igual para todas las estrategias, con cinco capas. Cada estrategia fija en su `.json` qué hace cada capa y con qué parámetros.

| Capa | Qué hace | Ejemplo de parámetro en la estrategia |
|---|---|---|
| 0. Higiene | Deja fuera lo que no se puede o no se debe analizar: falta de datos, quiebra, sectores excluidos | rango de capitalización, sectores excluidos |
| 1. Tipo de negocio | Clasifica cada empresa por sector, etapa del ciclo de vida y modelo económico | qué perfiles se puntúan y con qué reglas |
| 2. Calidad (Q) | Puntúa varios **pilares** (rentabilidad, crecimiento, solidez, reinversión, dilución) | pesos de pilares y métricas; si se compara con valores fijos o con empresas parecidas |
| 3. Penalizaciones | Multiplica la calidad por factores entre 0 y 1 por riesgos que no se compensan | qué riesgos y cuánto restan |
| 4. Precio (V) | Mide lo barata o cara que está la empresa, con rentabilidades sobre el valor de empresa y frente a lo que «debería» valer por su calidad | qué rentabilidades y con qué pesos |
| 5. Selección para DEEP | Combina calidad y precio | mínimo de calidad, peso del precio, número máximo, margen de permanencia |

Así se separan dos preguntas que hoy están mezcladas: **¿es un buen negocio?** (Q) y **¿está a buen precio?** (V). Con los mismos pilares, mid/large y small son dos configuraciones distintas.

**Qué hay que decidir.** Diez preguntas, agrupadas en la sección 8. La más importante es si se acepta esta arquitectura. Las demás son parámetros.

---

## 1. Qué falla en el método actual, medido

### 1.1 No mira el precio

- **Correlación nula.** La correlación de rangos entre el score y el precio sobre el flujo de caja libre es de **0,08**, y con el PER, de −0,11. El score es ciego al precio.

  No se confirma que prefiera las empresas caras, como decía el análisis externo. Hay un ligero sesgo en el valor de empresa sobre ventas: 8,7 de mediana en el cuartil alto, frente a 5–6 en el resto.
- **Las 12 de DEEP:**

  | Empresa | Score | Precio / FCF | PER |
  |---|---|---|---|
  | NVDA | 90,5 | 23,8 | 15,7 |
  | QLYS | 90,4 | 20,0 | 30,4 |
  | FTNT | 90,1 | 25,8 | 40,1 |
  | MSFT | 89,1 | **60,0** | 25,2 |
  | DECK | 88,3 | **9,9** | 9,8 |
  | DOCS | 88,1 | 16,8 | 36,7 |
  | VEEV | 87,9 | 25,9 | 42,5 |
  | ADBE | 87,4 | **8,0** | 11,6 |
  | ANET | 87,1 | 42,2 | 170,7 |
  | RMBS | 86,9 | 22,7 | 26,7 |
  | PCTY | 86,6 | 18,4 | 32,3 |
  | MNST | 86,5 | 44,5 | 39,4 |

- **Fuera de DEEP por poco y con múltiplos bajos:** MELI (84,4 y precio/FCF de 5,6), POWL (80,1 y 13,0), CBOE (84,3 y 14,8), SEIC (81,7 y 18,0).
- La estrategia mid/large dice buscar negocios «a un precio que no descuente completamente ese potencial», y su score no lo comprueba. El precio se dejó para DEEP. Pero DEEP solo puede valorar lo que FAST le manda, y FAST elige sin mirarlo.

### 1.2 La media compensa lo que no debería

- **Going concern.** Una salvedad del auditor sobre continuidad vale 10 en un componente que pesa el 10 % del score. Le quita unos 8 puntos a una empresa que en lo demás saque 95, que se queda en 87 y pasa a DEEP.

  Con la decisión D5 pasará a bloquear en la 0.8, pero la lógica sigue igual para todo lo demás. Una reexpresión de cuentas, una dilución del 10 % o un apalancamiento extremo los puede tapar un buen margen.
- **Integridad contable casi constante.** Da 90 a 71 de 80 empresas (0.7, H23). Resta lo mismo a todas y no separa a nadie.

### 1.3 Las mismas curvas para todos los negocios

Para dar 100 puntos, las curvas piden un margen bruto del 80 % y un margen operativo del 45 %. Es el perfil del software.

| Margen bruto | Empresas | Score mediano | En DEEP |
|---|---|---|---|
| < 35 % | 9 | 71,1 | 0 |
| 35–50 % | 22 | 67,3 | 0 |
| 50–65 % | 17 | 77,5 | 3 |
| > 65 % | 33 | 76,3 | 9 |

- Ninguna de las 31 empresas con margen bruto inferior al 50 % llega a DEEP. Parte se debe a datos erróneos que corrige la 0.8: el beneficio bruto antiguo de NFLX, KLAC o EXEL. Pero el sesgo es de diseño: un distribuidor o un minorista con margen bruto del 30 % y rotación alta nunca puede sacar buena nota en margen.
- La mitad de las empresas puntuadas (26 de 81) y la mitad de las de DEEP (6 de 12) son de servicios informáticos (SIC 73).
- **Liquidez:** la curva da 0 puntos con un ratio corriente de 0,5. Así castiga a negocios que cobran antes de pagar, como el software con ingresos diferidos o los minoristas con ciclo de caja negativo.

### 1.4 Lo que ya se sabía de la 0.7

- **Medidas repetidas.** Crecimiento, persistencia y resistencia a caídas tienen correlaciones de 0,69 a 0,82 entre sí. El margen operativo y su estabilidad, de 0,82.
- **ROIC contado dos veces.** El nivel y el diferencial frente al coste de capital son la misma medida, porque el coste de capital es fijo (8,5 %).
- **Conversión de caja.** Va en contra del resto del score: correlación de −0,24.
- **Umbral absoluto frágil.** Hay 15 empresas entre 80 y 85 puntos: un error pequeño de datos decide quién entra en DEEP.
- **Un dato que falta vale 0 puntos** y la empresa sigue con cobertura HIGH.
- **En small no hay score.**

### 1.5 Lo que el análisis externo dijo y no es cierto

Comprobado en la configuración y el código:
- **ROIC:** no está dividido entre 10, el motor lo reescala.
- **Software:** no está excluido. El rango SIC 7370–7389 es una salvaguarda para no confundir fintech con bancos.
- **Biotech de 10 a 100 M$:** sí se puntúan, con aviso.
- **MELI:** no es emisor extranjero, presenta 10-K.
- **Campos «requeridos» y `missing_data_policy`:** no expulsan a nadie, porque nadie los lee.

---

## 2. Qué dice la investigación

Métodos publicados que se pueden aplicar con datos de la SEC y precios gratuitos, y cómo se usan aquí. Todos son **parametrizables**: el método fija la forma y la estrategia pone los números.

| Método | Qué propone | Qué tomamos |
|---|---|---|
| **Quality Minus Junk** (Asness, Frazzini y Pedersen, AQR, 2019) | La calidad tiene cuatro pilares: rentabilidad, crecimiento, seguridad y reparto al accionista. Cada uno se mide con varias métricas puntuadas **frente al resto del universo** y promediadas | La estructura por pilares y la comparación con el universo. Su hallazgo: las empresas de calidad son algo más caras, pero no tanto como justifica su calidad |
| **Rentabilidad bruta** (Novy-Marx, 2013) y **rentabilidad operativa en caja** (Ball, Gerakos, Linnainmaa y Nikolaev, 2016) | El beneficio bruto **sobre activos** es la medida más limpia de rentabilidad económica. Restando los gastos de estructura y quitando los ajustes contables (devengos), predice todavía mejor | Medir la rentabilidad **sobre activos o capital invertido**, no solo sobre ventas. Así se trata igual a un negocio de margen bajo y rotación alta que a uno de margen alto |
| **F-score** (Piotroski, 2000) y **G-score** (Mohanram, 2005) | Señales binarias (sí/no) sumadas, del 0 al 8 o al 9: rentabilidad, mejora del margen y de la rotación, sin emitir acciones, devengos bajos… El G-score está pensado para empresas de crecimiento y añade I+D, capex y estabilidad | Señales de **mejora o deterioro** robustas y fáciles de explicar. Un F-score bajo es una buena penalización; el G-score, un pilar para small |
| **Ciclo de vida por flujos de caja** (Dickinson, 2011) | La combinación de signos de los flujos operativo, de inversión y de financiación clasifica cada empresa en introducción, crecimiento, madurez, sacudida o declive | Una **clasificación automática del tipo de negocio** que no depende del sector. Cada estrategia decide qué etapas puntúa y con qué pesos |
| **Funciones de deseabilidad** (Derringer y Suich) | Cada criterio se pasa a una escala de 0 a 1 y se combinan con una **media geométrica**: un criterio a 0 hunde el total. Un parámetro de tolerancia suaviza ese efecto | La forma matemática de las **penalizaciones que no se compensan** (capa 3) y de la combinación de calidad y precio (capa 5) |
| **Valor razonable por regresión** (Bartram y Grinblatt, 2018; Damodaran) | Se ajusta, con todas las empresas a la vez, el múltiplo que paga el mercado en función de la calidad, el crecimiento y el riesgo. La diferencia con lo observado indica si está barata o cara **para lo que es** | El eje de precio relativo (capa 4): no «PER bajo», sino «PER bajo para su calidad y su crecimiento». Damodaran advierte de que los coeficientes cambian mucho de un año a otro, así que se recalculan en cada ejecución |
| **Normalización por sector** (metodologías de índices de MSCI) | Puntuación relativa al sector, con los extremos recortados. El dato que falta cuenta como neutro. Y un margen para que las empresas no entren y salgan de la selección en cada revisión | Comparar con empresas parecidas, recortar extremos, dato que falta = neutro con aviso, y un **margen de permanencia** en la selección para DEEP |
| **Size matters, if you control your junk** (Asness y otros, 2018) | La prima de las small caps solo aparece cuando se controla su calidad: las pequeñas son, de media, de peor calidad | Small **también necesita un score de calidad y supervivencia**, no solo crecer > 15 % y ordenarse por precio |
| **Expectations investing** (Rappaport y Mauboussin) | En vez de proyectar, partir del precio y calcular qué crecimiento implica (DCF inverso) | Se queda para **DEEP**. En FAST basta el eje de precio con múltiplos simples |
| **Regla del 40** (McKinsey, Stout) | Crecimiento + margen FCF ≥ 40 % en software; se relaciona con el múltiplo sobre ventas | Una métrica opcional del pilar de crecimiento, para negocios de software o en fase temprana |

Límites de esta evidencia:
- Casi toda viene de **carteras amplias**, con compras y ventas en corto de cientos de empresas, no de elegir 12.
- No podemos hacer un backtest fiable: el universo histórico solo existe desde 2026-09-08 y hay sesgo de supervivencia (0.7, H30).

Por eso la propuesta usa estos métodos como **forma de razonar y de medir**, no como garantía de rentabilidad. Los parámetros los decide el usuario.

---

## 3. La arquitectura propuesta

### Capa 0. Higiene (filtro duro, poco y con motivo)

Solo deja fuera lo que no se puede analizar o lo que la estrategia no quiere:
- capitalización y liquidez mínimas;
- sectores excluidos;
- emisores extranjeros (excluidos **aquí**, no al final);
- quiebra, going concern o liquidación (D5);
- datos insuficientes, según una política explícita.

Las reglas económicas continuas que hoy están en el filtro pasan al score: crecimiento, dilución del 2 %, FCF del 12 %. Ahí dejan de ser un acantilado (2,01 % fuera, 1,99 % dentro) y restan de forma gradual.

Una estrategia puede seguir teniendo una regla dura de **mandato**, como «crecimiento ≥ 5 %» en una estrategia de crecimiento. Lo decide el usuario regla a regla.

Parámetro opcional: **zona de transición**. La regla resta poco a poco en un intervalo, por ejemplo de 2 % a 4 % de dilución, en lugar de cortar.

### Capa 1. Tipo de negocio

Tres etiquetas, todas calculadas en Python y con los umbrales en configuración:
1. **Perfil sectorial** (SIC, como hoy): banco, aseguradora, biotech, materias primas, REIT o normal. Una sola definición para filtro y score (0.7, H17).
2. **Etapa del ciclo de vida** (Dickinson), con los signos de los flujos operativo, de inversión y de financiación del último año o de la media de 3: introducción, crecimiento, madurez, sacudida o declive.
3. **Modelo económico**, por intensidad de capital: rotación de activos (ventas / activos) y capex sobre ventas. Por ejemplo:
   - «ligero en activos» (margen alto, rotación baja);
   - «rotación alta» (margen bajo, rotación alta);
   - «intensivo en capital».

Para cada combinación, la estrategia decide:
- si se puntúa, se excluye o tiene reglas propias;
- con qué **grupo de comparación** se normalizan sus métricas.

Por ejemplo, mid/large puede excluir las empresas en introducción y en declive. Small puede puntuar las de introducción con otros pesos.

### Capa 2. Calidad (Q): pilares

Cinco pilares. Cada estrategia elige las métricas de cada pilar y sus pesos:

| Pilar | Métricas candidatas (del catálogo de la 0.8) |
|---|---|
| **Rentabilidad** | beneficio bruto / activos, beneficio operativo / capital invertido (ROIC), rentabilidad operativa en caja, margen operativo (solo frente a empresas parecidas) |
| **Crecimiento** | CAGR de ingresos (3 y 5 años, mezcla por antigüedad), crecimiento por acción, crecimiento del beneficio bruto, regla del 40, aceleración (crecimiento reciente frente al anterior) |
| **Solidez** | deuda neta / beneficio operativo, cobertura de intereses, estabilidad del margen, peor caída de ingresos, runway para las que queman caja |
| **Reinversión** | ROIC incremental (beneficio operativo adicional / capital adicional invertido), conversión de beneficio en FCF, I+D y capex sobre ventas (para small, como en el G-score) |
| **Asignación al accionista** | dilución neta (emisiones menos recompras), remuneración en acciones sobre ventas, rentabilidad por recompras y dividendos |

**Cómo se puntúa cada métrica** (parámetro `normalization`, por métrica):
- `absolute`: curva fija como las de hoy. Sirve para lo que tiene sentido absoluto: cobertura de intereses, dilución.
- `peer_percentile`: percentil dentro del grupo de comparación (sector, modelo económico o etapa), recortando el 2,5 % de cada extremo. Sirve para márgenes y rotación.
- `blend`: mezcla de las dos con un peso. Evita que «la mejor de un sector malo» saque 100.

**El grupo de comparación** se forma con todo el universo de la estrategia después de la higiene (unas 1.300 empresas en mid/large), no solo con las que pasan el filtro. Así los grupos tienen tamaño suficiente. Si un grupo tiene menos de N empresas (parámetro), se usa el grupo más amplio.

**La ponderación por antigüedad** (Opción C) se mantiene dentro de cada métrica multianual.

**Datos que faltan** (parámetro `missing`, por métrica):
- `reweight`: su peso se reparte dentro del pilar, con tope;
- `neutral`: cuenta como percentil 50;
- `fail`: 0, como hoy.

La cobertura HIGH exige un mínimo **por pilar**, no solo en el total.

**Q** = media ponderada de los pilares, de 0 a 100.

### Capa 3. Penalizaciones (multiplicativas)

$Q_{aj} = Q \times \prod_j M_j$, con cada $M_j$ entre 0 y 1. La estrategia define cada penalización con su disparador y su factor. Ejemplo de partida:

| Riesgo | Disparador | Factor (ejemplo) |
|---|---|---|
| Reexpresión importante o debilidad material | portada del 10-K | 0,85 |
| Retraso de presentación en los últimos 3 años (sin NT 11-K) | formularios NT | 0,95 |
| Dilución extrema | dilución neta a 3 años > X % | de 1 a 0,7, gradual |
| Apalancamiento extremo | deuda neta / beneficio operativo > Y | de 1 a 0,6, gradual |
| Deterioro general | F-score ≤ 2 sobre 9 | 0,8 |
| Devengos altos (beneficio que no llega a caja) | devengos / activos en el decil peor | 0,9 |

- **La integridad contable deja de ser un componente con peso** y pasa a ser estas penalizaciones (0.7, D3b).
- La forma gradual es la de las funciones de deseabilidad. Un mínimo configurable, por ejemplo 0,5, evita que una sola señal hunda a 0 una empresa salvo que la estrategia lo pida.

### Capa 4. Precio (V)

Dos partes, con su peso en la estrategia:
1. **Rentabilidades frente al universo** (percentil):
   - FCF / valor de empresa;
   - beneficio operativo / valor de empresa;
   - beneficio bruto / valor de empresa;
   - ventas ajustadas por crecimiento / valor de empresa, para empresas sin beneficio.

   Es lo que ya hace small (`valuation_ranking`), generalizado. El valor de empresa necesita la deuda correcta de la 0.8.
2. **Precio relativo a la calidad** (opcional). En cada ejecución se ajusta, con todo el universo de la estrategia, una regresión del múltiplo (por ejemplo, el logaritmo del valor de empresa sobre beneficio bruto) en función de Q, el crecimiento y el sector. El **residuo** dice cuánto más barata o cara cotiza la empresa que lo que el mercado paga por empresas parecidas. Se guarda el ajuste (R², número de empresas) y, si es pobre, esta parte no se usa.

Las rentabilidades son preferibles a los múltiplos: con beneficio negativo el PER no tiene sentido, la rentabilidad sí (es negativa).

### Capa 5. Selección para DEEP

La estrategia elige el modo:
- **`combined`** (recomendado): $S = Q_{aj}^{\,a} \times V^{\,1-a}$, con $a$ entre 0 y 1. Pasan las que tienen $Q_{aj}$ ≥ mínimo y mejor $S$, hasta un número máximo.

  Es media geométrica: una empresa muy cara no se salva por ser excelente, ni una muy barata por ser barata. Con $a = 1$ es el comportamiento actual (solo calidad).
- **`pareto`:** las empresas que ninguna otra supera a la vez en calidad y en precio. No necesita pesos, pero no controla cuántas salen.
- **`threshold`:** el umbral de hoy, solo sobre $Q_{aj}$.

En los tres, un **margen de permanencia**: una empresa seleccionada en la ejecución anterior sigue mientras no caiga más de X puestos o puntos. Así la selección no cambia por ruido.

El número máximo de empresas importa porque DEEP usa un LLM gratuito con límites.

---

## 4. Cómo quedaría en el `.json` de la estrategia

Esquema de ejemplo. **Los valores son ilustrativos**: se deciden en la sección 8 y se calibran en la 0.9. La política de score deja de ser un fichero aparte común y pasa a la estrategia, o cada estrategia nombra la suya.

```json
{
  "strategy_id": "MID_LARGE_COMPOUNDER",
  "hygiene": {
    "market_cap_usd": [3600000000, null],
    "min_adv_20d_usd": 20000000,
    "exclude_profiles": ["BANK", "INSURANCE", "REIT", "COMMODITY", "PRE_REVENUE_BIOTECH"],
    "exclude_foreign_issuers": true,
    "mandate_rules": [
      {"metric": "revenue_cagr_3y", "op": "GTE", "value": 0.05, "soft_band": 0.03}
    ]
  },
  "business_classification": {
    "lifecycle_stages_scored": ["GROWTH", "MATURE", "SHAKE_OUT"],
    "peer_group": "business_model",
    "min_peer_group_size": 25
  },
  "quality": {
    "pillars": {
      "profitability": {"weight": 0.30, "metrics": {
        "gross_profit_to_assets": {"weight": 0.35, "normalization": "peer_percentile"},
        "roic": {"weight": 0.40, "normalization": "blend", "blend_absolute": 0.5},
        "cash_operating_profitability": {"weight": 0.25, "normalization": "peer_percentile"}}},
      "growth": {"weight": 0.25, "metrics": {"…": {}}},
      "resilience": {"weight": 0.20, "metrics": {"…": {}}},
      "reinvestment": {"weight": 0.15, "metrics": {"…": {}}},
      "shareholder": {"weight": 0.10, "metrics": {"…": {}}}
    },
    "missing": "reweight",
    "min_pillar_coverage": 0.6
  },
  "penalties": [
    {"id": "restatement", "trigger": "integrity.restatement_material", "factor": 0.85},
    {"id": "extreme_dilution", "metric": "net_dilution_3y", "from": 0.03, "to": 0.10, "factor_at_to": 0.7}
  ],
  "price": {
    "weight_yields": 0.7,
    "yields": {"fcf_to_ev": 0.4, "ebit_to_ev": 0.35, "gp_to_ev": 0.25},
    "weight_relative": 0.3,
    "relative_model": {"multiple": "log_ev_to_gp", "drivers": ["quality", "revenue_cagr_3y", "sector"], "min_r2": 0.3}
  },
  "deep_selection": {
    "mode": "combined",
    "quality_exponent": 0.65,
    "min_quality": 70,
    "min_coverage_tier": "HIGH",
    "max_companies": 15,
    "retention_buffer_rank": 5
  }
}
```

La estrategia **solo puede nombrar métricas del catálogo** (0.8). Si nombra una que no existe, la ejecución se para con un error claro. Eso evita que vuelva a haber parámetros que «no hacen nada».

---

## 5. Mid/large y small con el mismo motor

| | Mid/large (compounder) | Small (asimetría) |
|---|---|---|
| Historia mínima | 5 años | 3 años; las recientes con aviso |
| Etapas que se puntúan | crecimiento, madurez | introducción (con caja), crecimiento, madurez |
| Peso de pilares (ejemplo) | rentabilidad y reinversión altos | crecimiento, solidez (supervivencia) y asignación altos |
| Métricas propias | ROIC incremental, estabilidad | aceleración, apalancamiento operativo (margen que mejora), runway, señales tipo G-score |
| Normalización | mezcla absoluta y por modelo económico | más relativa (los niveles absolutos de una pequeña dicen poco) |
| Penalizaciones | integridad, apalancamiento, devengos | integridad, dilución (más estricta), runway corto, apalancamiento en cíclicas |
| Precio | peso medio; la calidad manda | peso alto: la asimetría es sobre todo precio |
| Bancos y aseguradoras | excluidos | excluidos o con perfil propio, si tu estrategia lo define |

La estrategia small que estás diseñando encaja aquí: las 12 preguntas de la sección 5.4 de `docs/audits/fase0_7.md` pasan a ser los campos de este `.json`.

---

## 6. Qué necesita del catálogo de métricas (Fase 0.8)

Para que la 0.9 no tenga que volver a tocar la extracción, la 0.8 debe dejar disponibles, con fecha, cobertura y motivo cuando falten:
- **Precio y estructura:** capitalización (con el respaldo de D1c), **valor de empresa** con la deuda correcta (deuda + arrendamientos − caja − inversiones a corto plazo) y ADV.
- **Flujos de caja completos:** operativo, **de inversión** y **de financiación** (para el ciclo de vida); capex; **recompras** y **dividendos**; emisión de acciones.
- **Balance para rentabilidad sobre capital:** activos totales (y su media), capital invertido operativo, circulante operativo y patrimonio.
- **Señales tipo F-score:**
  - rentabilidad sobre activos y su variación;
  - flujo operativo frente a beneficio (devengos);
  - variación del apalancamiento, del ratio corriente, del margen bruto y de la rotación;
  - emisión de acciones.
- **Para small:** I+D, capex y su intensidad, variación del margen operativo y aceleración del crecimiento.
- **Series anuales de 5–6 años** de todo lo anterior, para la ponderación por antigüedad.

Hoy el código no extrae ni los flujos de inversión y financiación ni las recompras y los dividendos. Están en companyfacts y son baratos de añadir en la extracción única.

---

## 7. Riesgos y límites

- **Sin backtest fiable.** El universo histórico solo existe desde 2026-09-08 y hay sesgo de supervivencia. La validación será de coherencia, no de rentabilidad:
  - casos que se explican solos;
  - estabilidad entre cortes;
  - quién entra y sale de DEEP y por qué.
- **Lo relativo depende del universo.** Un percentil alto en un sector caro sigue siendo caro. Por eso se proponen la mezcla absoluta/relativa y la regresión del precio, con su control de calidad.
- **La regresión del precio es inestable** entre fechas (Damodaran). Se recalcula en cada ejecución, se guarda su ajuste y es opcional.
- **Complejidad.** Cinco capas es más que hoy. La compensación es que el código es uno solo para todas las estrategias y que hoy hay dos motores de reglas, evaluadores en Python y un score solo para mid/large. Se mantiene la regla del proyecto: cada parámetro tiene efecto o no existe.
- **FAST no valora.** El eje de precio ordena con múltiplos simples. La valoración por escenarios y el precio máximo aceptable siguen siendo de DEEP.

---

## 8. Decisiones para el usuario

Agrupadas para decidirlas de una vez. Para cada una, mi recomendación primero.

| # | Decisión | Recomendación | Alternativas |
|---|---|---|---|
| M1 | **Arquitectura** | Las cinco capas, con calidad y precio separados y combinados al final | Mantener un único score de calidad y añadir el precio como un componente más (más simple, pero la calidad vuelve a tapar el precio) |
| M2 | **Filtro** | Solo higiene y reglas de mandato decididas una a una; lo continuo, al score con transición gradual | Mantener el filtro actual (crecimiento, dilución del 2 %, FCF del 12 %) |
| M3 | **Tipo de negocio** | Perfil sectorial + etapa de Dickinson + modelo económico, y cada estrategia decide qué puntúa | Solo perfil sectorial (como hoy) |
| M4 | **Normalización** | Mezcla: absoluta para lo que tiene sentido absoluto (cobertura, dilución) y por grupo de comparación para márgenes y rotación | Todo absoluto (hoy) o todo relativo |
| M5 | **Métricas de rentabilidad** | Sobre activos y capital (beneficio bruto / activos, ROIC, rentabilidad operativa en caja), con el margen como métrica relativa | Mantener los márgenes absolutos |
| M6 | **Penalizaciones** | Multiplicativas, con integridad contable, dilución y apalancamiento extremos, F-score bajo y devengos altos; mínimo 0,5 | Mantener la integridad contable como componente con peso |
| M7 | **Dato que falta** | `reweight` dentro del pilar, con tope, y cobertura mínima por pilar | 0 puntos (hoy) o neutro (50) |
| M8 | **Precio** | Rentabilidades frente al universo (70 %) + precio relativo a la calidad por regresión (30 %), si el ajuste es aceptable | Solo rentabilidades; o solo la regresión |
| M9 | **Selección para DEEP** | `combined`: mínimo de calidad + media geométrica de calidad y precio + número máximo + margen de permanencia. Peso del precio por estrategia (mid/large ~35 %, small ~50 %) | Frontera de Pareto; o umbral solo de calidad (hoy) |
| M10 | **Dónde vive la política** | Dentro del `.json` de cada estrategia (un fichero por estrategia, con su versión) | Política aparte que la estrategia nombra |

Decisiones aplazadas de la 0.7 y cómo quedan con esta propuesta:

| Decisión de la 0.7 | Dónde queda |
|---|---|
| D2a (beneficio bruto sin coste de ventas) | M5: la métrica pasa a ser relativa y, si no se puede calcular, sigue M7 |
| D2b (rama B) | M2: desaparece como regla; el ROIC entra en el pilar de rentabilidad |
| D2c (perfiles no puntuables) | Capa 0 |
| D3a (dato que falta) | M7 |
| D3b (integridad contable) | M6 |
| D3c (dobles conteos) | Pilares con métricas elegidas por la estrategia |
| D3d (conversión de caja) | Pilar de reinversión |
| D3e (umbral) | M9 |
| D4 (small) | Sección 5 y tu estrategia |
| D6 (marco de estrategias) | Todo el documento |

**Siguiente paso.** Con tus respuestas a M1–M10, esta propuesta se convierte en el diseño de la Fase 0.9. Los valores de ejemplo los calibra la 0.9 con datos ya corregidos, con comparación antes/después y tu aprobación.

---

## 9. Decisiones del usuario (2026-11-21)

- **Aceptadas tal como se recomiendan:** M1, M2, M4, M5, M6, M7, M8, M9 y M10.
- **La higiene va en el filtro previo.** La capa 0 es el filtro de cada estrategia, con sus exclusiones, su política de datos insuficientes y el distress (quiebra, going concern y liquidación), aplicado en las dos estrategias antes del score.
- **Dos scores en lugar de tres capas visibles:**
  - **Calidad**, que ya incluye las penalizaciones: $Q_{aj} = Q \times \prod_j M_j$;
  - **Valoración** (V).

  La selección para DEEP los combina (M9). La salida enseña los dos, y dentro de la calidad, cuánto ha restado cada penalización.
- **Rescatar lo que funciona.** La calidad de mid/large se construye sobre los componentes actuales, reorganizados en pilares (ver la tabla siguiente). La calidad de small, las penalizaciones y la valoración de las dos estrategias se diseñan en la 0.9.
- **M3, tipo de negocio: pendiente de viabilidad.** Medido en la sección 10. La decisión final se toma en el plan de la 0.9.

Punto de partida para la calidad de mid/large, a partir de los 14 componentes actuales:

| Pilar | Componentes actuales que se rescatan | Cambio |
|---|---|---|
| Rentabilidad | ROIC (curva C), margen operativo, margen bruto | Se queda el nivel del ROIC y se quita el diferencial, que repite la misma medida. Los márgenes pasan a mezcla absoluta y relativa (M4) y se añade el beneficio bruto sobre activos (M5) |
| Crecimiento | crecimiento de ingresos (mezcla de CAGR 3/4/5 con ponderación por antigüedad), tendencia del margen bruto, persistencia del crecimiento | La persistencia y la resistencia a caídas se funden en una (0.7, D3c) |
| Solidez | apalancamiento y cobertura de intereses, estabilidad del margen operativo, resistencia a caídas de ingresos, liquidez | La liquidez se rediseña o se quita, porque castiga el circulante negativo. La estabilidad del margen deja de duplicar el nivel del margen |
| Reinversión | conversión incremental de caja, conversión de caja ajustada | La conversión ajustada se rehace con el FCF menos la remuneración en acciones frente al beneficio operativo más amortización (0.7, D3d) |
| Asignación | dilución neta y remuneración en acciones | La dilución pasa a ser neta de recompras |
| — | integridad contable | Deja de tener peso y pasa a penalización (M6) |

## 10. Viabilidad de clasificar el tipo de negocio (M3)

Medido sobre `companyfacts.zip` del 2026-11-21: último 10-K presentado en los 18 meses anteriores. La capitalización sale del snapshot de mercado de la misma fecha. Los datos son los de hoy, antes de las correcciones de la 0.8.

**¿Cuántos tipos de negocio hay?** Depende de la clasificación:

| Clasificación | Tipos | ¿Gratis con nuestros datos? |
|---|---|---|
| SIC de la SEC (la que ya usamos) | en nuestro universo, 391 códigos de 4 cifras distintos y 71 grupos de 2 cifras (de 5.595 emisores con SIC); 10 divisiones | Sí: el 100 % de los emisores con 10-K tiene SIC |
| Industrias de Fama y French, construidas sobre el SIC | 5, 10, 12, 17, 30, 38, 48 o 49 grupos | Sí: es una tabla pública de rangos SIC (web de Kenneth French) |
| GICS (MSCI y S&P) | 11 sectores, 25 grupos, 74 industrias, 163 subindustrias | **No:** es de pago |
| Ciclo de vida de Dickinson | 5 etapas | Sí, con los tres flujos de caja |
| Modelo económico (propuesta) | 3: ligero en activos, rotación alta, intensivo en capital | Sí, con ventas, activos y capex |

No se cruzan las tres. Cada una tiene un papel distinto:
- **el perfil sectorial decide qué se excluye o tiene reglas propias:** bancos, seguros, REIT, materias primas, biotech;
- **el grupo de industria o el modelo económico es el grupo de comparación** para normalizar los márgenes;
- **la etapa decide si se puntúa y con qué pesos.**

Con 1.300 empresas en mid/large, 12 grupos de Fama y French dan unas 100 por grupo. Con 49 grupos serían unas 25, muchas con menos.

**Cobertura de los datos necesarios** (% de emisores con 10-K reciente):

| Grupo | Emisores con 10-K | SIC | Los tres flujos (Dickinson) | Ventas y activos (rotación) | Capex y ventas |
|---|---|---|---|---|---|
| Mid/large (≥ 3.600 M$) | 1.128 | 100 | **98,2** | 93,0 | 78,7 |
| Small (300–4.400 M$) | 1.257 | 100 | **94,3** | 79,5 | 66,4 |
| Universo | 4.177 | 100 | 91,5 | 79,3 | 65,1 |

Donde faltan los flujos, casi siempre falta el flujo de inversión. La rotación y el capex bajan por las financieras (sin «ventas» ni capex en el sentido habitual) y por las etiquetas de ingresos que la 0.8 corrige.

**Distribución por etapa (Dickinson literal, último año):**
- **mid/large:** madurez 60 %, crecimiento 24 %, sacudida 8 %, introducción 5 %, declive 1,5 %;
- **small:** madurez 39 %, crecimiento 25 %, introducción 16 %, sacudida 13 %, declive 8 %.

**El problema.** La versión literal tiene ruido en empresas sanas con mucha caja. Entre las 80 puntuadas, 13 salen en «sacudida», entre ellas DOCS, CBOE, ISRG, DXCM y POWL. Les pasa porque su flujo de inversión es positivo al vencer o venderse sus inversiones financieras, no porque vendan el negocio. DOCS, seleccionada para DEEP, saldría como «sacudida».

**Conclusión sobre M3:**
- **El sector es viable ya.** Recomendación: perfiles sectoriales para exclusiones y reglas propias, y las 12 industrias de Fama y French como grupo de comparación, con el modelo económico como alternativa a medir.
- **El ciclo de vida es viable en datos, pero no en su versión literal.** Recomendación: una versión ajustada, con el flujo de inversión sin compras ni ventas de inversiones financieras (capex más adquisiciones) y la suma de 3 años en lugar de uno. La 0.9 mide cuántas empresas cambian de etapa respecto a la literal y si las etapas son estables entre cortes. Hasta que se demuestre estable, la etapa se muestra en la salida, pero no decide.
- **El modelo económico es viable** (93 % en mid/large, 80 % en small). Los umbrales de los tres grupos se calibran en la 0.9. Con la regla provisional (capex/ventas > 10 % o rotación ≥ 1), mid/large queda en 62 % ligero, 18 % rotación alta, 13 % intensivo y 7 % sin dato.

## 11. Qué cambia tras la Fase 0.8 (2026-11-22)

- **La base de datos es otra.**
  - Las cifras de las secciones 1 y 10 se midieron con la extracción antigua.
  - Con la de la 0.8, mid/large tiene 125 candidatas (antes 86) y 17 empresas con score ≥ 85 (antes 12), con 25 entre 80 y 85. Entran empresas de margen bruto bajo o medio, como LLY, SPGI y MCO, y también META, DASH y TTD.
  - La 0.9 repite las mediciones (correlación score–precio, sesgo por margen bruto, cobertura del tipo de negocio) sobre los datos nuevos antes de proponer pesos.
- **El catálogo ya tiene lo que pedía la sección 6:** valor de empresa, flujos de inversión y financiación, recompras, dividendos, señales tipo F-score y 33 series anuales. Las recompras faltan en el 57 % de las small, porque muchas no recompran, y los dividendos en el 80 %. Un dato que falta en esas métricas puede significar «cero», y no «desconocido». La 0.9 decide cómo tratarlo, métrica a métrica.
- **El umbral de 85 no se recalibra.** Lo sustituye la selección combinada de M9 (mínimo de calidad, combinación con el precio, número máximo y margen de permanencia), que se calibra en la 0.9.
- **Extranjeros y financieras.** Los emisores extranjeros (hoy DLO y TEN en small) quedan fuera en la higiene de las dos estrategias. Los bancos y las aseguradoras se excluyen explícitamente en small, salvo que la estrategia del usuario los defina.
- **Control de los datos de las empresas que pasan a DEEP.** Cada fase de datos ha encontrado errores nuevos. Por eso toda empresa que pase a DEEP tendrá sus cifras clave contrastadas con su 10-K, y la salida tendrá controles de plausibilidad (escala ×1.000, saltos interanuales inverosímiles, signos imposibles).

---

## 12. Cómo quedó tras la Fase 0.9 (2026-11-23)

Prevalece sobre las secciones anteriores donde difieran; la fuente de verdad es el `.json` de cada estrategia (`docs/audits/fase0_9.md`).
- **M3:** grupo de comparación = 12 industrias de Fama y French. Ciclo de vida (Dickinson literal y ajustado) y modelo económico se muestran, no deciden.
- **Mandato mid/large:** solo las vías de crecimiento A/B y FCF > 0. Fuera la dilución ≤ 2 %, el FCF ≥ 12 % y la rama B con su coste de capital; la dilución puntúa en el pilar de asignación y en la penalización por dilución extrema.
- **Selección:** exponente de calidad 0,8 en mid/large (0,5 en small), calidad mínima 70 (55), 15 empresas, margen de permanencia de 5 puestos.
- **Penalizaciones:** sin devengos. **Valoración:** rentabilidades con FCF − remuneración en acciones; suelo del valor de empresa al 50 % de la capitalización; la regresión relativa solo entra con R² ≥ 0,3 (hoy no entra).
- **Small (versión inicial):** sin biotech clínica, materias primas ni cíclicas. Las cifras medias de 5 años no bastaron: incluían el pico de 2022.
- **10-K:** retiene de DEEP si ingresos, beneficio operativo o FCF difieren más del 5 %; el resto, aviso.

## Fuentes

- Asness, Frazzini y Pedersen, [*Quality Minus Junk*](https://research-api.cbs.dk/ws/portalfiles/portal/60211462/lasse_heje_pedersen_et_al_quality_minus_junk_publishersversion.pdf), Review of Accounting Studies (2019).
- Asness, Frazzini, Israel, Moskowitz y Pedersen, [*Size Matters, If You Control Your Junk*](https://research-api.cbs.dk/ws/files/57307999/lasse_heje_pedersen_et_al_size_matters_if_you_control_your_junk_publishersversion.pdf), Journal of Financial Economics (2018).
- Novy-Marx, [*The Other Side of Value: The Gross Profitability Premium*](https://www.nber.org/papers/w15940), Journal of Financial Economics (2013).
- Ball, Gerakos, Linnainmaa y Nikolaev, [*Accruals, cash flows, and operating profitability in the cross section of stock returns*](https://faculty.tuck.dartmouth.edu/images/uploads/faculty/joseph-gerakos/Ball,_Gerakos,_Linnainmaa,_et_al._2016.pdf), Journal of Financial Economics (2016).
- Mohanram, [*Separating Winners from Losers among Low Book-to-Market Stocks*](https://ideas.repec.org/a/spr/reaccs/v10y2005i2d10.1007_s11142-005-1526-4.html), Review of Accounting Studies (2005).
- Dickinson, [*Cash Flow Patterns as a Proxy for Firm Life Cycle*](https://econbiz.de/Record/cash-flow-patterns-as-a-proxy-for-firm-life-cycle-dickinson-victoria/10009502151), The Accounting Review (2011).
- Bartram y Grinblatt, [*Agnostic Fundamental Analysis Works*](https://econpapers.repec.org/RePEc:eee:jfinec:v:128:y:2018:i:1:p:125-147), Journal of Financial Economics (2018).
- Damodaran, [regresiones de múltiplos sobre sus determinantes](https://pages.stern.nyu.edu/~adamodar/podcasts/valspr23/session19slides.pdf) (NYU Stern, apuntes de clase).
- NIST, [*Engineering Statistics Handbook*: funciones de deseabilidad](https://itl.nist.gov/div898/handbook/pri/section5/pri5322.htm).
- MSCI, [*Quality Indexes Methodology*](https://www.msci.com/indexes/documents/methodology/2_MSCI_Quality_Indexes_Methodology_20250520.pdf) (2025).
- Rappaport y Mauboussin, [*Expectations Investing*](https://business.columbia.edu/faculty/research/expectations-investing-reading-stock-prices-better-returns-revised-and-updated) (2021).
- McKinsey, [*SaaS and the Rule of 40*](https://www.mckinsey.com/industries/technology-media-and-telecommunications/our-insights/saas-and-the-rule-of-40-keys-to-the-critical-value-creation-metric).
- Kenneth R. French, [definiciones de industrias por SIC](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html) (Data Library).
- Piotroski, *Value Investing: The Use of Historical Financial Statement Information to Separate Winners from Losers*, Journal of Accounting Research (2000).
