# Checklist de Activación del Anclaje Remoto Protegido para Cohorte 4

**Estado del Proyecto**:
- `COHORT_4_PROTOCOL = READY_FOR_FINAL_SEAL`
- `COHORT_4_SELECTION = BLOCKED_ONLY_BY_EXTERNAL_ANCHOR`
- `EXTERNAL_ANCHOR_ADMIN_ACTION = PENDING_USER`

Este documento contiene la lista breve y ejecutable para que el Administrador de GitHub active la protección remota requerida sin bloquear el avance analítico ni auditar el entorno sin credenciales.

---

### 1. Credencial o Token Requerido
- **Tipo**: GitHub Personal Access Token (Fine-grained o Classic) o credenciales de Administrador de Repositorio.
- **Permisos requeridos**:
  - `Administration: Read and Write` (para configurar Branch Protection Rules / Repository Rulesets).
  - `Contents: Read and Write` (para push de commits y tags sellados).

---

### 2. Regla de Protección que debe Activarse
- Navegar a: `Settings -> Branches` o `Settings -> Rules -> Rulesets` en el repositorio remoto `origin`.
- Crear una regla de protección con los siguientes controles obligatorios:
  - **Require a pull request before merging**: Activado.
  - **Require status checks to pass before merging**: Activado.
  - **Do not allow bypassing the above settings**: Activado para todos los usuarios (incluidos administradores).
  - **Block force pushes (`Allow force pushes` desmarcado)**: Estrictamente desmarcado.
  - **Block deletions (`Allow deletions` desmarcado)**: Estrictamente desmarcado.

---

### 3. Patrón de Rama
- **Branch name pattern**: `main`

---

### 4. Patrón de Tags
- Navegar a: `Settings -> Rules -> Rulesets -> New ruleset (Tag ruleset)`.
- **Target tags**: `Include default branch` y patrón `refs/tags/seal/*`.
- **Protecciones aplicadas**:
  - `Restrict deletions`: Activado.
  - `Restrict updates (no retagging/moving)`: Activado.
  - `Block force pushes`: Activado.

---

### 5. Método de Firma
- **Método**: Clave criptográfica GPG o SSH configurada localmente y registrada en GitHub (`Settings -> SSH and GPG keys`).
- **Configuración Git local**:
  ```bash
  git config --global user.signingkey <YOUR_GPG_OR_SSH_KEY_ID>
  git config --global commit.gpgsign true
  git config --global tag.gpgSign true
  ```
- **Control remoto**: Activar `Require signed commits` en el Ruleset de GitHub para la rama `main`.

---

### 6. Comprobación Automática Posterior
Una vez configurado en GitHub, ejecutar la verificación criptográfica local y remota:
```bash
python scripts/verify_remote_anchor.py
```
El script confirmará:
1. Conectividad y visibilidad del remoto: `REMOTE_CONNECTIVITY = VERIFIED`
2. Rechazo de force push en `main`: `FORCE_PUSH_REJECTED = VERIFIED`
3. Inmutabilidad de tags bajo `refs/tags/seal/*`: `TAG_MUTATION_REJECTED = VERIFIED`
4. Firma válida en el último commit sellado: `COMMIT_SIGNATURE = VALID_AND_TRUSTED`
5. Autorización formal de muestreo: `COHORT_4_SELECTION = UNBLOCKED`
