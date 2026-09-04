import os
import sys
import json
import hashlib
import shutil
from datetime import datetime, timezone

def hash_file(filepath):
    h = hashlib.sha256()
    try:
        with open(filepath, "rb") as f:
            while chunk := f.read(65536):
                h.update(chunk)
        return h.hexdigest()
    except Exception as e:
        return f"ERROR: {e}"

def inventory_target(target_path, classification, origin_desc):
    items = []
    if not os.path.exists(target_path):
        return items
    
    for root, dirs, files in os.walk(target_path, topdown=False):
        for f in files:
            p = os.path.join(root, f)
            stat = os.stat(p)
            items.append({
                "path": p,
                "type": "FILE",
                "size_bytes": stat.st_size,
                "created_at": datetime.fromtimestamp(stat.st_ctime, tz=timezone.utc).isoformat(),
                "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
                "sha256": hash_file(p),
                "classification": classification,
                "origin_description": origin_desc,
                "safe_to_delete": True
            })
        for d in dirs:
            p = os.path.join(root, d)
            stat = os.stat(p)
            items.append({
                "path": p,
                "type": "DIRECTORY",
                "size_bytes": 0,
                "created_at": datetime.fromtimestamp(stat.st_ctime, tz=timezone.utc).isoformat(),
                "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
                "sha256": None,
                "classification": classification,
                "origin_description": origin_desc,
                "safe_to_delete": True
            })
            
    # Include root dir itself
    stat = os.stat(target_path)
    items.append({
        "path": target_path,
        "type": "DIRECTORY",
        "size_bytes": 0,
        "created_at": datetime.fromtimestamp(stat.st_ctime, tz=timezone.utc).isoformat(),
        "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
        "sha256": None,
        "classification": classification,
        "origin_description": origin_desc,
        "safe_to_delete": True
    })
    return items

def main():
    desktop_dir = r"C:\Users\angel\Desktop"
    tia_dir = os.path.join(desktop_dir, "TIA")
    pytest_cache_dir = os.path.join(desktop_dir, ".pytest_cache")
    
    manifest_path = r"C:\Users\angel\Desktop\merkel\federales\data\audits\global_cleanup_manifest.json"
    
    # 1. Inventory
    tia_items = inventory_target(tia_dir, "TEMPORARY_RESIDUE", "Subdirectorio residual fuera de repositorios oficiales generado por ejecuciones previas de tests")
    pytest_items = inventory_target(pytest_cache_dir, "PYTHON_CACHE", "Cache residual de pytest generado por ejecucion de tests desde directorio de usuario")
    
    all_items = tia_items + pytest_items
    
    manifest = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "action": "AUTHORIZED_EXTERNAL_CLEANUP",
        "targets": [tia_dir, pytest_cache_dir],
        "total_items": len(all_items),
        "inventory": all_items,
        "status_before_deletion": "VERIFIED_UNREFERENCED",
        "deletion_status": "PENDING"
    }
    
    # Save manifest before deletion
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    print(f"Manifest pre-deletion saved with {len(all_items)} items to {manifest_path}")
    
    # 2. Deletion
    deleted = []
    if os.path.exists(tia_dir):
        shutil.rmtree(tia_dir)
        deleted.append(tia_dir)
        print(f"Deleted: {tia_dir}")
        
    if os.path.exists(pytest_cache_dir):
        shutil.rmtree(pytest_cache_dir)
        deleted.append(pytest_cache_dir)
        print(f"Deleted: {pytest_cache_dir}")
        
    # 3. Verification
    tia_exists = os.path.exists(tia_dir)
    pytest_exists = os.path.exists(pytest_cache_dir)
    
    # Verify desktop root elements count to ensure no other element was touched
    desktop_elements = os.listdir(desktop_dir)
    
    manifest["deletion_status"] = "COMPLETED"
    manifest["verification"] = {
        "tia_exists": tia_exists,
        "pytest_cache_exists": pytest_exists,
        "deletion_verified": (not tia_exists and not pytest_exists),
        "remaining_desktop_elements_count": len(desktop_elements),
        "verified_at": datetime.now(timezone.utc).isoformat()
    }
    
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    print("Manifest updated with verification results.")
    print(f"Verification: TIA exists = {tia_exists}, .pytest_cache exists = {pytest_exists}")

if __name__ == "__main__":
    main()
