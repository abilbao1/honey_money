"""Lightweight background job manager for launching federales engines from the UI.

Jobs run as isolated subprocesses invoking `src.cli.main` (exact same behavior as CLI,
safe SQLite access, live stdout/stderr streaming without blocking FastAPI).
"""
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
import os
from pathlib import Path
import subprocess
import sys
import threading
from typing import Deque, Dict, List, Optional
import uuid


REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass
class Job:
    id: str
    action: str
    label: str
    command_preview: str
    status: str = "running"  # running | done | error | cancelled
    started_at: str = ""
    finished_at: Optional[str] = None
    return_code: Optional[int] = None
    logs: Deque[str] = field(default_factory=lambda: deque(maxlen=400))
    _proc: Optional[subprocess.Popen] = field(default=None, repr=False)

    def to_dict(self) -> Dict[str, object]:
        return {
            "id": self.id,
            "action": self.action,
            "label": self.label,
            "command_preview": self.command_preview,
            "status": self.status,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "return_code": self.return_code,
            "logs": list(self.logs),
        }


class JobManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: Dict[str, Job] = {}
        self._order: List[str] = []

    def start(self, action: str, label: str, cli_args: List[str]) -> Job:
        job_id = uuid.uuid4().hex[:8]
        preview = "federales " + " ".join(cli_args)
        job = Job(
            id=job_id,
            action=action,
            label=label,
            command_preview=preview,
            status="running",
            started_at=datetime.now().strftime("%H:%M:%S"),
        )
        with self._lock:
            self._jobs[job_id] = job
            self._order.insert(0, job_id)
            if len(self._order) > 25:
                old_id = self._order.pop()
                self._jobs.pop(old_id, None)

        thread = threading.Thread(target=self._run_worker, args=(job, cli_args), daemon=True)
        thread.start()
        return job

    def _run_worker(self, job: Job, cli_args: List[str]) -> None:
        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        code = "import sys; from src.cli import main; raise SystemExit(main(sys.argv[1:]))"
        cmd = [sys.executable, "-c", code, *cli_args]
        try:
            proc = subprocess.Popen(
                cmd,
                cwd=str(REPO_ROOT),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
            )
            with self._lock:
                job._proc = proc
            assert proc.stdout is not None
            for line in proc.stdout:
                with self._lock:
                    job.logs.append(line.rstrip("\r\n"))
            rc = proc.wait()
            with self._lock:
                job.return_code = rc
                if job.status == "running":
                    job.status = "done" if rc == 0 else "error"
                job.finished_at = datetime.now().strftime("%H:%M:%S")
                job._proc = None
        except Exception as exc:
            with self._lock:
                job.logs.append(f"ERROR al lanzar proceso: {exc}")
                job.status = "error"
                job.return_code = -1
                job.finished_at = datetime.now().strftime("%H:%M:%S")
                job._proc = None

    def cancel(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or not job._proc or job.status != "running":
                return False
            try:
                job._proc.terminate()
                job.status = "cancelled"
                job.logs.append("--- Tarea cancelada por el usuario ---")
                job.finished_at = datetime.now().strftime("%H:%M:%S")
                return True
            except Exception:
                return False

    def list_jobs(self) -> List[Dict[str, object]]:
        with self._lock:
            return [self._jobs[jid].to_dict() for jid in self._order if jid in self._jobs]

    def get_job(self, job_id: str) -> Optional[Dict[str, object]]:
        with self._lock:
            job = self._jobs.get(job_id)
            return job.to_dict() if job else None

    def running_count(self) -> int:
        with self._lock:
            return sum(1 for j in self._jobs.values() if j.status == "running")


job_manager = JobManager()
