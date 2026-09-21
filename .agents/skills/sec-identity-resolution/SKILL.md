---
name: sec-identity-resolution
description: >-
  Resolves deterministic mapping between SEC CIK, legal entity name, and supported canonical common equity security.
  Use when tasks involve ticker, CIK, legal entity, security class, common equity, warrant, share class, Security Master, or entity eligibility.
---

# SEC Identity Resolution

## Responsabilidad
Resolver de forma determinista y reproducible la jerarquía de identidad legal y financiera:
$$\text{CIK} \longrightarrow \text{Legal Issuer (SEC)} \longrightarrow \text{All Issued Securities} \longrightarrow \text{Canonical Supported Security}$$

## Procedimiento Obligatorio
1. **Normalizar CIK**: Convertir el identificador a cadena de 10 dígitos completando ceros a la izquierda (`str(cik).zfill(10)`).
2. **Recuperar todas las securities**: Consultar el Security Master para obtener todos los instrumentos emitidos bajo dicho CIK.
3. **Identificar la entidad legal SEC**: Verificar la razón social jurídica en los registros oficiales EDGAR / 10-K.
4. **Clasificar cada security**: Evaluar cada instrumento contra la taxonomía de clases en [security_class_taxonomy.json](./resources/security_class_taxonomy.json).
5. **Excluir clases no soportadas**: Descartar estrictamente derivados, warrants, unidades y deuda.
6. **Resolver la common equity canónica**: Aplicar las reglas de precedencia de [canonical_resolution_precedence.json](./resources/canonical_resolution_precedence.json) si existen múltiples clases ordinarias.
7. **Verificar actividad en el cutoff**: Confirmar ticker activo, cotización en mercado reconocido (NYSE, Nasdaq) y fecha de actividad previa al punto de corte temporal.
8. **Devolver resultado con linaje**: Generar la estructura de salida estándar auditada.

## Clases Estrictamente Excluidas
- `EQUITY_WARRANT` (los warrants nunca pueden sustituir ni representar la common equity)
- `UNIT`
- `RIGHT`
- `PREFERRED_STOCK`
- `CONVERTIBLE_SECURITY`
- `DEBT_SECURITY`
- `OPTION`
- `DERIVATIVE`
- `FUND_SHARE`
- `HISTORICAL_INACTIVE_SECURITY`
- `UNRESOLVED_SHARE_CLASS`

## Salida Estándar
```json
{
  "CIK": "0000000000",
  "legal_entity_name": "Company Legal Name Inc.",
  "all_securities": [
    {
      "ticker": "TICK",
      "security_class": "COMMON_EQUITY",
      "is_supported": true
    }
  ],
  "canonical_security": {
    "ticker": "TICK",
    "security_class": "COMMON_EQUITY",
    "exchange": "NASDAQ",
    "is_active_at_cutoff": true
  },
  "issuer_identity_status": "VALID_VERIFIED",
  "security_identity_status": "CANONICAL_RESOLVED",
  "eligibility_status": "ELIGIBLE",
  "resolution_rule": "PRIMARY_COMMON_CLASS_A_PRECEDENCE",
  "cutoff": "2026-09-18T00:00:00Z",
  "source_lineage": [
    "SEC_EDGAR_COMPANY_SUBMISSION",
    "SECURITY_MASTER_INDEX_V1"
  ],
  "blocking_reason": null
}
```

## Recursos
- [security_class_taxonomy.json](./resources/security_class_taxonomy.json) — Taxonomía formal de clases soportadas y excluidas.
- [canonical_resolution_precedence.json](./resources/canonical_resolution_precedence.json) — Reglas deterministas de desempate y precedencia.
- [known_regression_cases.json](./resources/known_regression_cases.json) — Casos históricos de prueba de regresión (VRM vs VRMWW, ATRO vs ATROB, BRK.B).
