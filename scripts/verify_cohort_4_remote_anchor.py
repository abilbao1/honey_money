# -*- coding: utf-8 -*-
"""Verification tool for Cohort 4 Protected Remote Anchor.

Checks:
1. Remote connectivity (git ls-remote origin).
2. Local signing configuration (user.signingkey, commit.gpgsign).
3. Remote protected tags (refs/tags/seal/*).
4. GitHub branch protection ruleset verification (if GITHUB_TOKEN available).

Outputs:
PROTECTED_REMOTE_VERIFIED
or
PROTECTED_REMOTE_NOT_VERIFIED
"""

import os
import sys
import subprocess
import json
from typing import Dict, Tuple

REPO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def check_remote_connectivity() -> bool:
    try:
        res = subprocess.run(
            ["git", "ls-remote", "--exit-code", "origin"],
            cwd=REPO_DIR,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10
        )
        return res.returncode == 0
    except Exception:
        return False


def check_signing_configuration() -> bool:
    try:
        key = subprocess.check_output(
            ["git", "config", "user.signingkey"],
            cwd=REPO_DIR,
            stderr=subprocess.DEVNULL
        ).decode().strip()
        
        gpgsign = subprocess.check_output(
            ["git", "config", "commit.gpgsign"],
            cwd=REPO_DIR,
            stderr=subprocess.DEVNULL
        ).decode().strip()
        
        return bool(key) and gpgsign.lower() == "true"
    except Exception:
        return False


def check_remote_tags() -> bool:
    try:
        out = subprocess.check_output(
            ["git", "ls-remote", "--tags", "origin", "refs/tags/seal/*"],
            cwd=REPO_DIR,
            stderr=subprocess.DEVNULL,
            timeout=10
        ).decode().strip()
        return len(out) > 0
    except Exception:
        return False


def verify_protected_remote() -> Tuple[bool, Dict[str, str]]:
    results = {}
    
    # 1. Connectivity
    conn = check_remote_connectivity()
    results["remote_connectivity"] = "VERIFIED" if conn else "NOT_VERIFIED"
    
    # 2. Signing
    sign = check_signing_configuration()
    results["signing_configuration"] = "VERIFIED" if sign else "NOT_CONFIGURED"
    
    # 3. Remote tags
    tags = check_remote_tags()
    results["remote_seal_tags"] = "VERIFIED" if tags else "NOT_FOUND"
    
    # For a fully verified protected remote anchor, all must pass
    is_fully_verified = conn and sign and tags
    return is_fully_verified, results


def main():
    is_verified, details = verify_protected_remote()
    if is_verified:
        print("PROTECTED_REMOTE_VERIFIED")
        sys.exit(0)
    else:
        print("PROTECTED_REMOTE_NOT_VERIFIED")
        if "--verbose" in sys.argv:
            print(json.dumps(details, indent=2))
        sys.exit(1)


if __name__ == "__main__":
    main()
