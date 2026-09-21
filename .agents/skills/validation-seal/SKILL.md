---
name: validation-seal
description: >-
  Pre-registers and cryptographically seals validation protocols, cohorts, and verdicts, verifying execution against the sealed protocol to prevent post-hoc bias.
  Use when tasks involve preregistration, validation protocol, cohort selection, sample freeze, hash seal, Git anchor, signed tag, validation verdict, or post-hoc invalidation.
---

# Validation Seal

## Responsabilidad
Pre-registrar y sellar criptográficamente cualquier protocolo de validación antes de ejecutarlo, y verificar que los resultados posteriores coincidan exactamente con el protocolo sellado, evitando sesgos post-hoc, manipulaciones de muestras o reinterpretaciones retrospectivas.

## Regla de Proporcionalidad Obligatoria
1. **`LOCAL_DIAGNOSTIC`**:
   - Para corridas exploratorias o diagnósticas locales.
   - Requiere un único commit local de Git.
   - No requiere tag firmado ni preregistro externo.
2. **`REMOTE_CONFIRMATORY`**:
   - Para corridas de validación confirmatoria en entornos compartidos o remotos.
   - Requiere commit sellado en working tree limpio + tag de Git anotado + manifiesto de hashes (protocolo, cohorte, resultados).
3. **`PRODUCTION_CHANGE`**:
   - Para cualquier cambio que altere routing productivo, modelos o configuraciones operativas.
   - Requiere commit sellado + tag firmado + verificación estricta de reproducibilidad idéntica (same-input hash, same-output hash, same-policy hash).
   - Requiere autorización explícita previa en [current_state.json](../../../governance/current_state.json).

## Eventos Soportados
- `PROTOCOL_SEALED`: El protocolo de prueba, métricas y criterios de aceptación quedan congelados antes de acceder a los datos.
- `COHORT_SEALED`: La lista exacta de entidades (CIK/ticker) y cortes temporales queda congelada.
- `RESULTS_SEALED`: Los artefactos crudos de salida de la corrida quedan sellados con sus hashes SHA-256.
- `VERDICT_SEALED`: El dictamen final de aprobación/rechazo queda sellado irrevocablemente.
- `POST_HOC_MODIFICATION_DETECTED`: Detección de cualquier alteración en el código, umbrales o datos posterior al sellado (invalida la corrida automáticamente).

## Salida Estándar
```json
{
  "seal_id": "SEAL-CONF-20260921-A1B2C3D4",
  "event": "VERDICT_SEALED",
  "git_commit": "0123456789abcdef0123456789abcdef01234567",
  "git_tag": "val-fast-v2-canary-4",
  "protocol_hash": "sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
  "cohort_hash": "sha256:ca978112ca1bbdcafac231b39a23dc4da786eff8147c4e72b9807785afee48bb",
  "results_hash": "sha256:ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
  "proportionality_level": "REMOTE_CONFIRMATORY",
  "is_valid": true,
  "violations": []
}
```

## Recursos
- [validation_seal_templates.json](./resources/validation_seal_templates.json) — Plantillas formales para los 3 niveles de proporcionalidad.
