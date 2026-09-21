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

## Registro de mandatos relevantes

Cuando la Dirección emita una orden que cambie de forma material:
- el alcance del proyecto;
- una decisión metodológica;
- una autorización;
- una prohibición;
- una política congelada;
- un consumidor autorizado;
- una fase del proyecto;
- un contrato de datos;
- una prioridad de desarrollo;

registrarla en el ledger canónico de decisiones.

No registrar conversaciones triviales, acuses de recibo, explicaciones
temporales ni instrucciones de una sola ejecución sin valor futuro.

Archivo canónico:
[director_decisions.jsonl](../../governance/director_decisions.jsonl)

Cada entrada debe contener:
- `decision_id`;
- `timestamp_utc`;
- `project_phase`;
- `domain`;
- `decision_type`;
- `directive`;
- `rationale`, si fue proporcionado;
- `authorized_actions`;
- `prohibited_actions`;
- `affected_artifacts`;
- `supersedes`;
- `status`;
- `source_reference`.

Estados permitidos:
- `ACTIVE`;
- `SUPERSEDED`;
- `COMPLETED`;
- `REVOKED`.

Las decisiones se añaden en modo append-only.

No reescribir decisiones históricas. Cuando una decisión cambie,
crear una nueva entrada que referencie la anterior mediante `supersedes`.

Antes de ejecutar una tarea material:
1. leer `current_state.json`;
2. consultar las decisiones ACTIVE aplicables;
3. comprobar que la ejecución no contradice una prohibición vigente.

## Detección de procedimientos repetitivos

Cuando un procedimiento:
- se haya ejecutado al menos dos veces;
- tenga entradas y salidas identificables;
- siga una secuencia estable;
- pueda reutilizarse en otras fases;
- y su automatización reduzca errores o contexto repetido;

evaluar si debe convertirse en una skill.

No crear automáticamente una skill para cada repetición.

Antes de crearla, comprobar:
1. que no existe ya una skill equivalente;
2. que el procedimiento está suficientemente estabilizado;
3. que no depende de una decisión metodológica pendiente;
4. que puede describirse mediante un contrato claro;
5. que su mantenimiento aporta más valor que complejidad.

Si procede, crear una propuesta breve con:
- nombre;
- descripción de activación;
- problema que resuelve;
- entradas;
- salidas;
- procedimiento;
- recursos;
- tests mínimos;
- artefactos o scripts reutilizados.

Antigravity puede implementar directamente una nueva skill cuando:
- no modifica una política económica;
- no activa consumidores;
- no cambia contratos congelados;
- se limita a encapsular un procedimiento ya autorizado;
- y añade únicamente tests focalizados.

En caso contrario, registrar la propuesta en `governance/skill_candidates.json` y esperar autorización.

## Finalización
No limitarse a confirmar instrucciones.
Cuando el mandato sea inequívoco:
- ejecutar;
- probar;
- persistir artefactos;
- informar resultados;
- indicar blockers reales.

No solicitar aprobaciones intermedias salvo que aparezca una decisión metodológica nueva o un riesgo irreversible.
