---
trigger: always_on
description: Regla vinculante del contrato de reporte e integridad de evidencia entre artefactos persistidos e informes narrativos.
---

# Reporting Contract

## Fuente de los valores
Todo valor presentado como resultado real debe proceder de un artefacto persistido o de una ejecución verificable.
Queda prohibido:
- inventar ejemplos ilustrativos sin etiquetarlos;
- reutilizar cifras recordadas de una conversación;
- completar tablas con valores aproximados;
- sustituir silenciosamente entidades;
- mezclar resultados de diferentes cutoffs;
- confundir policy hash, input hash y output hash.

## Identidad
Toda entidad debe identificarse como mínimo mediante:
- CIK (normalizado a 10 dígitos);
- ticker canónico;
- legal entity name.

Cuando sea relevante, añadir:
- security type;
- share class;
- exchange;
- cutoff date.

El CIK identifica al emisor, no necesariamente a una security elegible.

## Semántica temporal
Toda comparación entre ejecuciones debe declarar:
- data cutoff;
- policy version;
- policy hash;
- input bundle hash;
- output payload hash.

Si cambia el cutoff o el input bundle, no describir los outputs como directamente reproducidos desde inputs idénticos.

## Estados y métricas
No confundir:
- missing con zero;
- blocked con failed;
- provisional con validated;
- diagnostic con actionable;
- selection order con score rank;
- availability con activation-eligible coverage;
- test-harness latency con production SLA.

## Tablas y resúmenes
Antes de publicar una tabla:
1. verificar que cada fila existe en el artefacto fuente;
2. reconciliar CIK y ticker;
3. comprobar sumas, denominadores y porcentajes;
4. explicar exclusiones;
5. etiquetar la fecha o cutoff;
6. identificar el archivo fuente.

Los totales deben reconciliar con el detalle.

## Errores narrativos
Si el dato persistido es correcto y el informe es incorrecto:
`REPORTING_ERROR_ONLY` -> Corregir el informe sin reejecutar el pipeline ni abrir auditorías.

Si el dato persistido también es incorrecto:
`DATA_OR_EXECUTION_ERROR` -> Aplicar la regla de gobernanza e investigar el alcance real.

## Redacción del cierre
Separar siempre:
- hechos verificados;
- interpretación;
- limitaciones;
- estado normativo;
- acciones autorizadas;
- acciones expresamente no autorizadas.

No usar expresiones como “certificado para producción” cuando solo se haya validado una capa o consumidor concreto.
