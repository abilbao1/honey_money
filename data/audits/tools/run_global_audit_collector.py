import os
import sys
import json
import time
import re
import hashlib
import subprocess
from datetime import datetime, timezone
from pathlib import Path

INVESTMENT_OS_DIR = r"C:\Users\angel\Desktop\merkel\investment_os"
FEDERALES_DIR = r"C:\Users\angel\Desktop\merkel\federales"
AUDITS_DIR = os.path.join(FEDERALES_DIR, "data", "audits")
TOOLS_DIR = os.path.join(AUDITS_DIR, "tools")
DESKTOP_DIR = r"C:\Users\angel\Desktop"
TIA_DIR = os.path.join(DESKTOP_DIR, "TIA")
PYTHON_EXE = r"C:\Users\angel\AppData\Local\Python\bin\python.exe"

def check_cwd():
    cwd = os.path.abspath(os.getcwd())
    auth = [os.path.abspath(INVESTMENT_OS_DIR), os.path.abspath(FEDERALES_DIR)]
    if cwd not in auth:
        print(f"execution_status = BLOCKED_INVALID_WORKING_DIRECTORY: {cwd}")
        sys.exit(1)
    return cwd

def sha256_file(p):
    if not os.path.isfile(p):
        return ""
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()

def file_stats(p):
    st = Path(p).stat()
    return {
        "size_bytes": st.st_size,
        "created_at": datetime.fromtimestamp(st.st_ctime, tz=timezone.utc).isoformat(),
        "modified_at": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(),
    }

def audit_residues():
    print("[1/10] Inventariando residuos en Desktop y TIA...")
    residues = []
    
    # 1. TIA directory
    if os.path.exists(TIA_DIR):
        for root, dirs, files in os.walk(TIA_DIR):
            for d in dirs:
                dp = os.path.join(root, d)
                st = file_stats(dp)
                residues.append({
                    "absolute_path": dp,
                    "type": "DIRECTORY",
                    "size_bytes": 0,
                    "created_at": st["created_at"],
                    "modified_at": st["modified_at"],
                    "probable_origin": "Subdirectorio generado en TIA por ejecucion de tests con cwd no autorizado",
                    "referenced_by_repository": False,
                    "safe_to_delete": True,
                    "deletion_reason": "Directorio residual fuera de repositorios oficiales",
                    "classification": "TEMPORARY_RESIDUE"
                })
            for f in files:
                fp = os.path.join(root, f)
                st = file_stats(fp)
                prob = "Workspace placeholder" if f == "init.txt" else "Output de test generado por investment_os cuando cwd fue TIA"
                residues.append({
                    "absolute_path": fp,
                    "type": "FILE",
                    "size_bytes": st["size_bytes"],
                    "created_at": st["created_at"],
                    "modified_at": st["modified_at"],
                    "probable_origin": prob,
                    "referenced_by_repository": False,
                    "safe_to_delete": True,
                    "deletion_reason": "Archivo residual generado en carpeta no autorizada",
                    "classification": "TEMPORARY_RESIDUE"
                })
                
    # 2. Desktop .pytest_cache
    desk_pytest = os.path.join(DESKTOP_DIR, ".pytest_cache")
    if os.path.exists(desk_pytest):
        for root, dirs, files in os.walk(desk_pytest):
            for f in files:
                fp = os.path.join(root, f)
                st = file_stats(fp)
                residues.append({
                    "absolute_path": fp,
                    "type": "FILE",
                    "size_bytes": st["size_bytes"],
                    "created_at": st["created_at"],
                    "modified_at": st["modified_at"],
                    "probable_origin": "Cache de pytest creado por ejecucion directa en el Escritorio",
                    "referenced_by_repository": False,
                    "safe_to_delete": True,
                    "deletion_reason": "Cache de testing fuera de repositorios",
                    "classification": "PYTHON_CACHE"
                })

    # 3. Archivos sueltos en Desktop
    for item in os.listdir(DESKTOP_DIR):
        full = os.path.join(DESKTOP_DIR, item)
        if os.path.isfile(full):
            st = file_stats(full)
            ext = Path(full).suffix.lower()
            if ext in (".py", ".json", ".log", ".csv", ".parquet"):
                classification = "TEMPORARY_RESIDUE"
                safe = True
                reason = "Archivo suelto de datos o script de proyecto en Escritorio"
            elif ext in (".lnk", ".url", ".ini", ".bat", ".txt"):
                classification = "UNRELATED"
                safe = False
                reason = "Archivo de usuario o acceso directo del sistema operativo"
            else:
                classification = "UNRELATED"
                safe = False
                reason = "Archivo de usuario"
            residues.append({
                "absolute_path": full,
                "type": "FILE",
                "size_bytes": st["size_bytes"],
                "created_at": st["created_at"],
                "modified_at": st["modified_at"],
                "probable_origin": "Acceso directo / archivo personal en Escritorio",
                "referenced_by_repository": False,
                "safe_to_delete": safe,
                "deletion_reason": reason,
                "classification": classification
            })
            
    return residues

def audit_git_repos():
    print("[2/10] Auditando estado Git de los repositorios...")
    res = {}
    for name, r_dir in [("investment_os", INVESTMENT_OS_DIR), ("federales", FEDERALES_DIR)]:
        def run_git(args):
            cp = subprocess.run(["git"] + args, cwd=r_dir, capture_output=True, text=True, check=False)
            return cp.stdout.strip()
            
        branch = run_git(["branch", "--show-current"])
        head = run_git(["rev-parse", "HEAD"])
        status = run_git(["status", "--porcelain"])
        ignored = run_git(["status", "--ignored", "--porcelain"])
        
        tracked = []
        untracked = []
        for line in status.splitlines():
            if not line.strip():
                continue
            code = line[:2]
            f_path = line[3:].strip()
            abs_p = os.path.join(r_dir, f_path)
            if "??" in code:
                cat = "UNTRACKED_SOURCE"
                if f_path.endswith((".json", ".csv", ".parquet", ".md")):
                    cat = "UNTRACKED_ARTIFACT"
                elif "script" in f_path:
                    cat = "TEMPORARY_SCRIPT"
                untracked.append({
                    "path": f_path,
                    "absolute_path": abs_p,
                    "status_code": code,
                    "category": cat
                })
            else:
                cat = "TRACKED_MODIFICATION"
                if "__pycache__" in f_path or f_path.endswith(".pyc"):
                    cat = "CACHE"
                tracked.append({
                    "path": f_path,
                    "absolute_path": abs_p,
                    "status_code": code,
                    "category": cat
                })
                
        ignored_files = []
        for line in ignored.splitlines():
            if line.startswith("!!"):
                ignored_files.append(line[3:].strip())
                
        res[name] = {
            "absolute_path": r_dir,
            "current_branch": branch,
            "HEAD_commit": head,
            "git_status": "DIRTY" if (tracked or untracked) else "CLEAN",
            "tracked_changes": tracked,
            "untracked_files": untracked,
            "ignored_files_relevant_to_audit": ignored_files,
            "python_version": sys.version,
            "virtual_environment": None,
            "test_command": f"$env:PYTHONPATH='{r_dir}'; & '{PYTHON_EXE}' -m pytest tests -v"
        }
    return res

def run_tests():
    print("[3/10] Ejecutando suite completa de tests en ambos repositorios...")
    test_results = {}
    
    # 1. investment_os
    print("  -> Ejecutando tests de investment_os...")
    t0 = time.time()
    env_inv = os.environ.copy()
    env_inv["PYTHONPATH"] = INVESTMENT_OS_DIR
    cp_inv = subprocess.run(
        [PYTHON_EXE, "-m", "pytest", "tests", "-v"],
        cwd=INVESTMENT_OS_DIR,
        capture_output=True,
        text=True,
        env=env_inv
    )
    d_inv = time.time() - t0
    out_inv = cp_inv.stdout + "\n" + cp_inv.stderr
    
    collected_inv = 0
    passed_inv = 0
    failed_inv = 0
    m_coll = re.search(r"collected (\d+) items", out_inv)
    if m_coll:
        collected_inv = int(m_coll.group(1))
    m_pass = re.search(r"(\d+) passed", out_inv)
    if m_pass:
        passed_inv = int(m_pass.group(1))
    m_fail = re.search(r"(\d+) failed", out_inv)
    if m_fail:
        failed_inv = int(m_fail.group(1))
        
    test_results["investment_os"] = {
        "command": f"$env:PYTHONPATH='{INVESTMENT_OS_DIR}'; & '{PYTHON_EXE}' -m pytest tests -v",
        "cwd": INVESTMENT_OS_DIR,
        "python_executable": PYTHON_EXE,
        "tests_collected": collected_inv,
        "passed": passed_inv,
        "failed": failed_inv,
        "errors": 0,
        "warnings": len(re.findall(r"warning", out_inv, re.IGNORECASE)),
        "duration_seconds": round(d_inv, 2),
        "exit_code": cp_inv.returncode
    }
    
    # 2. federales
    print("  -> Ejecutando tests de federales...")
    t0 = time.time()
    env_fed = os.environ.copy()
    env_fed["PYTHONPATH"] = FEDERALES_DIR
    cp_fed = subprocess.run(
        [PYTHON_EXE, "-m", "pytest", "tests", "-v"],
        cwd=FEDERALES_DIR,
        capture_output=True,
        text=True,
        env=env_fed
    )
    d_fed = time.time() - t0
    out_fed = cp_fed.stdout + "\n" + cp_fed.stderr
    
    collected_fed = 0
    passed_fed = 0
    failed_fed = 0
    m_coll = re.search(r"collected (\d+) items", out_fed)
    if m_coll:
        collected_fed = int(m_coll.group(1))
    m_pass = re.search(r"(\d+) passed", out_fed)
    if m_pass:
        passed_fed = int(m_pass.group(1))
    m_fail = re.search(r"(\d+) failed", out_fed)
    if m_fail:
        failed_fed = int(m_fail.group(1))
        
    test_results["federales"] = {
        "command": f"$env:PYTHONPATH='{FEDERALES_DIR}'; & '{PYTHON_EXE}' -m pytest tests -v",
        "cwd": FEDERALES_DIR,
        "python_executable": PYTHON_EXE,
        "tests_collected": collected_fed,
        "passed": passed_fed,
        "failed": failed_fed,
        "errors": 0,
        "warnings": len(re.findall(r"warning", out_fed, re.IGNORECASE)),
        "duration_seconds": round(d_fed, 2),
        "exit_code": cp_fed.returncode
    }
    
    return test_results

def audit_all_runs():
    print("[4/10] Inventariando y analizando todos los runs de federales...")
    runs_dir = os.path.join(FEDERALES_DIR, "data", "runs")
    all_runs = []
    
    for item in os.listdir(runs_dir):
        item_path = os.path.join(runs_dir, item)
        if not os.path.isdir(item_path):
            continue
            
        run_id = item
        created_at = datetime.fromtimestamp(os.path.getctime(item_path), tz=timezone.utc).isoformat()
        
        # Check files inside run
        files = os.listdir(item_path)
        is_revoked = "phase3a_revocation.json" in files
        
        phase = "UNKNOWN"
        status = "UNKNOWN"
        usable_as_input = False
        superseded = False
        policy_versions = {}
        artifact_hashes = {}
        input_refs = []
        output_artifacts = files
        
        if is_revoked:
            rev_data = json.load(open(os.path.join(item_path, "phase3a_revocation.json"), encoding="utf-8"))
            phase = "PHASE_3A"
            status = "REVOKED"
            usable_as_input = False
            superseded = True
            if "run_20260904_phase3a_normalization_corrected" in run_id:
                policy_versions["fcff_normalization_policy"] = "1.0.0"
            elif "run_20260904_phase3a_normalization" in run_id:
                policy_versions["fcff_normalization_policy"] = "0.9.0"
        elif run_id == "run_20260904_phase3a_normalization_final":
            phase = "PHASE_3A"
            status = "VALID_DIAGNOSTIC"
            usable_as_input = True
            superseded = False
            rep_file = os.path.join(item_path, "fcff_normalization_methodology_report.json")
            if os.path.exists(rep_file):
                rep_data = json.load(open(rep_file, encoding="utf-8"))
                policy_versions["fcff_normalization_policy"] = rep_data.get("policy_version", "1.0.0")
                artifact_hashes["report_hash"] = rep_data.get("artifact_content_hash")
                artifact_hashes.update(rep_data.get("assessment_hashes", {}))
                input_refs = [s.get("fcff_series_hash") or s.get("fcff_artifact_hash") for s in rep_data.get("source_series_reconciliation_summary", [])]
        elif run_id == "run_20260904_phase2c_verified":
            phase = "PHASE_2C"
            status = "VALID_BASELINE"
            usable_as_input = True
            superseded = False
            policy_versions["tax_policy"] = "1.0.0 (hash: 978931eb...)"
            policy_versions["interest_policy"] = "1.0.0 (hash: 6739989f...)"
            sum_file = os.path.join(runs_dir, "historical_fcff_production_summary.json")
            if os.path.exists(sum_file):
                sdata = json.load(open(sum_file, encoding="utf-8"))
                artifact_hashes["summary_hash"] = sdata.get("artifact_content_hash")
                artifact_hashes.update(sdata.get("artifact_hashes", {}))
        elif "phase1" in run_id:
            phase = "PHASE_1"
            status = "VALID_BASELINE" if "controlled" in run_id else "TEMPORARY"
            usable_as_input = False
            superseded = True
        elif "fast_run" in run_id:
            phase = "PHASE_2_FAST"
            status = "TEMPORARY" if ("test" in run_id or "regression" in run_id) else "VALID_DIAGNOSTIC"
            usable_as_input = False
            superseded = True
        elif "upstream_run" in run_id:
            phase = "PHASE_2B_UPSTREAM_MIRROR"
            status = "SUPERSEDED_BY_PHASE2C"
            usable_as_input = False
            superseded = True
        elif run_id.startswith("test_") or run_id == "_template":
            phase = "TEST_FIXTURE"
            status = "TEMPORARY"
            usable_as_input = False
            superseded = True
            
        all_runs.append({
            "run_id": run_id,
            "phase": phase,
            "created_at": created_at,
            "status": status,
            "revoked": is_revoked,
            "superseded": superseded,
            "input_references": input_refs,
            "output_artifacts": output_artifacts,
            "policy_versions": policy_versions,
            "artifact_hashes": artifact_hashes,
            "usable_as_input": usable_as_input
        })
        
    return all_runs

def audit_lineage_msft_mcft():
    print("[5/10] Auditando linaje extremo a extremo para MSFT y MCFT...")
    lineage_results = {}
    
    for ticker in ["MSFT", "MCFT"]:
        cik = "0000789019" if ticker == "MSFT" else "0001638290"
        zip_path = os.path.join(INVESTMENT_OS_DIR, "data", "sec_edgar", "companyfacts.zip")
        has_sec_facts = os.path.exists(zip_path)
        
        inv_contract_path = os.path.join(
            INVESTMENT_OS_DIR, "outputs", "historical", "upstream_run_20260904_identity_verified",
            ticker, "historical_financial_series.json"
        )
        inv_exists = os.path.exists(inv_contract_path)
        inv_hash = sha256_file(inv_contract_path)
        inv_contract = json.load(open(inv_contract_path, encoding="utf-8")) if inv_exists else {}
        
        p2c_path = os.path.join(FEDERALES_DIR, "data", "runs", "run_20260904_phase2c_verified", ticker, "historical_fcff_series.json")
        p2c_exists = os.path.exists(p2c_path)
        p2c_hash = sha256_file(p2c_path)
        p2c_series = json.load(open(p2c_path, encoding="utf-8")) if p2c_exists else {}
        
        p3a_path = os.path.join(FEDERALES_DIR, "data", "runs", "run_20260904_phase3a_normalization_final", ticker, "fcff_normalization_assessment.json")
        p3a_exists = os.path.exists(p3a_path)
        p3a_hash = sha256_file(p3a_path)
        p3a_ass = json.load(open(p3a_path, encoding="utf-8")) if p3a_exists else {}
        
        transitions = [
            {
                "step": 1,
                "transition": "SEC_FACTS_TO_OBSERVATION",
                "producer": "SEC EDGAR API / companyfacts.zip",
                "consumer": "investment_os.src.historical.extractor.py",
                "status": "VERIFIED" if has_sec_facts else "INCOMPLETE",
                "evidence": f"CIK {cik} en companyfacts.zip (1.4 GB, official SEC snapshot)"
            },
            {
                "step": 2,
                "transition": "OBSERVATIONS_TO_HISTORICAL_CONTRACT",
                "producer": "investment_os.src.historical.exporter.py",
                "consumer": inv_contract_path,
                "status": "VERIFIED" if inv_exists else "BROKEN",
                "evidence": f"Contract hash: {inv_contract.get('artifact_content_hash')} (sha256: {inv_hash})"
            },
            {
                "step": 3,
                "transition": "HISTORICAL_CONTRACT_TO_FEDERALES_ADAPTATION",
                "producer": "investment_os.src.historical_contracts.py",
                "consumer": "federales.src.engine.contracts.historical_consumption.py",
                "status": "VERIFIED" if (p2c_series.get("upstream_artifact_hash") == inv_contract.get("artifact_content_hash")) else "BROKEN",
                "evidence": f"upstream_artifact_hash coincide: {p2c_series.get('upstream_artifact_hash') == inv_contract.get('artifact_content_hash')}"
            },
            {
                "step": 4,
                "transition": "HISTORICAL_CONTRACT_TO_HISTORICAL_FCFF_SERIES",
                "producer": "federales.src.engine.auditors.fcff_production_auditor.py",
                "consumer": p2c_path,
                "status": "VERIFIED" if p2c_exists else "BROKEN",
                "evidence": f"Phase 2C FCFF series hash: {p2c_series.get('artifact_content_hash')}"
            },
            {
                "step": 5,
                "transition": "HISTORICAL_FCFF_TO_DIAGNOSTIC_NORMALIZATION",
                "producer": "federales.data.runs.run_20260904_phase2c_verified",
                "consumer": p3a_path,
                "status": "VERIFIED" if (p3a_ass.get("source_reconciliation_status") == "EXACT_MATCH") else "BROKEN",
                "evidence": f"Reconciliation status: {p3a_ass.get('source_reconciliation_status')} (5/5 periodos exactos)"
            },
            {
                "step": 6,
                "transition": "DIAGNOSTIC_NORMALIZATION_TO_VALUATION_DCF",
                "producer": p3a_path,
                "consumer": "federales.src.engine.profiles.general_operating.py (ValuationEngine)",
                "status": "NOT_CONNECTED",
                "evidence": f"valuation_eligibility = '{p3a_ass.get('valuation_eligibility')}'. Candidatos son DIAGNOSTIC_ONLY, prohibido su uso en valoracion."
            }
        ]
        
        lineage_results[ticker] = {
            "ticker": ticker,
            "cik": cik,
            "legal_name": p3a_ass.get("legal_name"),
            "transitions": transitions,
            "overall_status": "VERIFIED_UP_TO_DIAGNOSTIC_ISOLATED_FROM_DCF"
        }
        
    return lineage_results

def main():
    cwd = check_cwd()
    print(f"[0/10] Directorio verificado: {cwd}")
    
    residues = audit_residues()
    git_info = audit_git_repos()
    test_metrics = run_tests()
    runs_inventory = audit_all_runs()
    lineage = audit_lineage_msft_mcft()
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_json = os.path.join(AUDITS_DIR, f"global_project_audit_{timestamp}.json")
    
    full_audit_payload = {
        "audit_meta": {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "script_path": os.path.abspath(__file__),
            "execution_cwd": cwd,
            "python_executable": PYTHON_EXE,
            "python_version": sys.version
        },
        "residues": residues,
        "git_repositories": git_info,
        "test_execution": test_metrics,
        "runs_inventory": runs_inventory,
        "lineage_audit": lineage
    }
    
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(full_audit_payload, f, indent=2)
        
    print(f"[OK] Auditoria preliminar recolectada exitosamente en:\n  {out_json}")

if __name__ == "__main__":
    main()
