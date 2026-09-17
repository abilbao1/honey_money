# Instrucciones para la Configuración de Protección Remota en GitHub

**Estado Actual de Infraestructura**:  
- `LOCAL_AND_GIT_SEAL_INFRASTRUCTURE = VERIFIED`  
- `PROTECTED_REMOTE_CONFIGURATION = EXTERNAL_CAPABILITY_PENDING`  
- `REMOTE_PROTECTION_CONFIGURATION = USER_ADMIN_ACTION_REQUIRED`  
- `CONFIRMATORY_EXECUTION = BLOCKED`  

---

## 1. Justificación Normativa

El motor de validación y la cadena de sellado criptográfico determinista se encuentran plenamente verificados localmente mediante hashing SHA-256 de artefactos, encadenamiento `parent_event_hash` e inmutabilidad de commits Git ($A \rightarrow B \rightarrow C$).

No obstante, el wire protocol estándar de Git (`git ls-remote`) no expone el estado de las reglas de branch protection ni de tag protection sin autenticación administrativa a través de la GitHub REST/GraphQL API. Antigravity no dispone de credenciales administrativas para modificar o auditar directamente los ajustes del repositorio remoto. Esta ausencia de privilegios externos no constituye un defecto del modelo de scoring, pero exige una intervención administrativa por parte del usuario antes de abrir una validación confirmatoria.

---

## 2. Acciones Requeridas en la Interfaz de GitHub

Para desbloquear la ruta confirmatoria (`CONFIRMATORY_EXECUTION`), el administrador del repositorio debe configurar las siguientes reglas en `Settings -> Branches` y `Settings -> Tags`:

### 2.1 Branch Protection Rule para `main`
1. Navegar a **Settings** $\rightarrow$ **Branches** $\rightarrow$ **Add branch protection rule**.
2. **Branch name pattern**: `main`.
3. Activar las siguientes casillas:
   - [x] **Require a pull request before merging**.
   - [x] **Require status checks to pass before merging**.
   - [x] **Require signed commits** (`requireSignedCommits = true`).
   - [x] **Require linear history** (`requireLinearHistory = true`).
   - [x] **Do not allow bypassing the above settings**.
4. Desactivar estrictamente:
   - [ ] **Allow force pushes** (debe quedar desmarcado: `allowForcePushes = false`).
   - [ ] **Allow deletions** (debe quedar desmarcado: `allowDeletions = false`).

### 2.2 Tag Protection Rule para `refs/tags/seal/*`
1. Navegar a **Settings** $\rightarrow$ **Tags** (o **Repository Rules** $\rightarrow$ **New ruleset** con target **Tags**).
2. **Tag pattern**: `refs/tags/seal/*` (o `seal/*`).
3. Seleccionar: **Prevent tag deletion and update** (inmutabilidad estricta de tags sellados).

### 2.3 Provisión de Firma Criptográfica (GPG / SSH)
1. Generar o vincular una clave de firma GPG/SSH en el entorno de ejecución:
   ```bash
   git config --global user.signingkey <GPG_KEY_ID>
   git config --global commit.gpgsign true
   git config --global tag.gpgsign true
   ```
2. Añadir la clave pública correspondiente en **GitHub Settings** $\rightarrow$ **SSH and GPG keys**.

---

## 3. Criterio de Verificación para la Validación Confirmatoria

Antes de ejecutar la futura Cohorte 4, se requerirá al menos uno de los siguientes tres mecanismos probatorios:
1. **GitHub API Verification**: Token con alcance `repo` que verifique `branches/main/protection` vía llamada REST/GraphQL.
2. **Signed Immutable Tags Pushed**: Push remoto de tags firmados criptográficamente bajo `seal/*` verificables mediante `git tag -v`.
3. **Immutable CI Artifact**: Registro de build y commit en un pipeline de GitHub Actions / Cloud Build con firma OIDC.
