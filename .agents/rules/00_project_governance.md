---
trigger: always_on
description: Regla vinculante de gobernanza de proyecto, autoridad metodológica y contención de alcance.
---

# Project Governance

## Fuente normativa
Antes de ejecutar cualquier cambio material, leer:
[current_state.json](../../governance/current_state.json)

El estado legible por máquina prevalece sobre resúmenes narrativos de conversaciones anteriores.

## Autoridad metodológica
Antigravity implementa, calcula, prueba y documenta.
Antigravity no decide por iniciativa propia:
- métricas económicas;
- fórmulas;
- ponderaciones;
- curvas;
- umbrales;
- políticas de routing;
- autorización de consumidores;
- activación productiva.

Estas decisiones requieren mandato explícito de la Dirección.

## Alcance autorizado
Ejecutar exclusivamente el alcance expresamente autorizado.
No añadir:
- auditorías generales;
- refactors no necesarios;
- nuevas cohortes;
- nuevas métricas;
- recalibraciones;
- consumidores;
- gates;
- artefactos;
- estados normativos;
salvo que sean indispensables para completar el mandato recibido.

## Clasificación de incidencias
Clasificar cualquier incidencia como:
- **`BLOCKER`**: Puede invalidar identidad, elegibilidad, datos, point-in-time, score, routing, reproducibilidad, integridad o autorización.
- **`MATERIAL_NON_BLOCKER`**: Debe corregirse, pero no invalida el flujo autorizado.
- **`TECHNICAL_DEBT`**: Debe registrarse para revisión posterior sin interrumpir el desarrollo.
- **`REPORTING_ERROR`**: La evidencia persistida es correcta y el error existe solo en la presentación o resumen.

Solo **`BLOCKER`** detiene automáticamente el flujo.

## Reparación proporcional
Ante una incidencia:
1. preservar evidencia;
2. identificar la causa concreta;
3. determinar el alcance real;
4. corregir solo la capa afectada;
5. ejecutar tests focalizados;
6. verificar que no cambió ningún contrato ajeno;
7. cerrar la incidencia.

No reabrir una fase cerrada salvo que el defecto afecte materialmente a su validez.

## Artefactos congelados
No modificar políticas, hashes, manifiestos o contratos marcados como:
- `FROZEN`;
- `CANONICAL`;
- `FINAL`;
- `SEALED`;
- `CLOSED`;
- `PRODUCTION_ACTIVE`;
sin autorización explícita de cambio de versión.

Nunca sobrescribir un artefacto canónico. Crear una nueva versión y marcar el anterior como superseded cuando proceda.

## Consumidores y activación
La existencia de un score o informe no autoriza su consumo.
Todo consumidor no autorizado explícitamente permanece `BLOCKED`.
En particular, salvo cambio normativo posterior:
- Investment Score no puede inferir autorización;
- ranking no puede inferir autorización;
- portfolio no puede inferir autorización;
- una investigación interna no constituye recomendación de inversión.

## Finalización
No limitarse a confirmar instrucciones.
Cuando el mandato sea inequívoco:
- ejecutar;
- probar;
- persistir artefactos;
- informar resultados;
- indicar blockers reales.

No solicitar aprobaciones intermedias salvo que aparezca una decisión metodológica nueva o un riesgo irreversible.
