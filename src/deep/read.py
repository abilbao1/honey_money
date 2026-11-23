"""Reading: each document is read once, in chunks, with the fixed questionnaire of its type.

The LLM returns facts with a literal quote and a type (hecho / declaracion / inferencia). Python checks
that every quote is in the chunk it was given; facts whose quote is not found are kept as unverified
and can never be cited. When the same section of the previous year's filing was already read, only its
new or changed paragraphs are read.
"""
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

from src.db import upsert
from src.deep import documents as D
from src.deep import llm
from src.deep.collect import text_of
from src.deep.config import load, prompt


def questionnaire(doc: sqlite3.Row) -> str:
    q = load()["reading"]["questionnaire"]
    if doc["form"] == "8-K":
        return q["8-K:2.02"] if doc["section"] == "EX99" else q["8-K"]
    return q[doc["form"]]


def _prior_read(conn: sqlite3.Connection, doc: sqlite3.Row, version: str) -> bool:
    if not doc["prior_id"]:
        return False
    row = conn.execute("SELECT COUNT(*) n, SUM(status='done') d FROM reading WHERE document_id=? AND questionnaire_version=?",
                       (doc["prior_id"], version)).fetchone()
    return bool(row["n"]) and row["n"] == row["d"]


def plan(conn: sqlite3.Connection, doc: sqlite3.Row) -> Tuple[List[str], str]:
    """The chunks of text to read and a note for the reader on what they are."""
    cfg = load()
    version = cfg["reading"]["questionnaire_version"]
    text = text_of(conn, doc["id"])
    max_chars = cfg["reading"]["chunk_tokens"][llm.backend()] * cfg["reading"]["chars_per_token"]
    changes = Path(doc["text_path"]).with_suffix(".changes.json")
    if _prior_read(conn, doc, version) and changes.is_file():
        statuses = json.loads(changes.read_text(encoding="utf-8"))
        paras = D.paragraphs(text, cfg["documents"]["min_paragraph_chars"])
        keep = [p for p, s in zip(paras, statuses) if s in ("changed", "new")]
        return D.chunks(keep, max_chars), "Solo se te pasan los párrafos nuevos o cambiados respecto al documento del año anterior."
    return D.chunks(text.split("\n"), max_chars), ""


def read_document(conn: sqlite3.Connection, doc_id: str, company: str) -> Tuple[int, int]:
    """Reads what is missing of one document; returns (chunks done, chunks waiting for the LLM)."""
    cfg = load()["reading"]
    version = cfg["questionnaire_version"]
    doc = conn.execute("SELECT * FROM document WHERE id=?", (doc_id,)).fetchone()
    chunks, scope = plan(conn, doc)
    system = prompt("read_system.md")
    done = waiting = 0
    for i, chunk in enumerate(chunks):
        row = conn.execute("SELECT status FROM reading WHERE document_id=? AND questionnaire_version=? AND chunk=?",
                           (doc_id, version, i)).fetchone()
        if row and row["status"] == "done":
            done += 1
            continue
        note = f"Fragmento {i + 1} de {len(chunks)}. {scope}".strip()
        user = prompt(questionnaire(doc)).format(section=doc["section"], company=company, filed=doc["filed_at"],
                                                 period=doc["period_end"], items=doc["items"], scope=note, text=chunk)
        key, answer = llm.ask(conn, f"reading:{doc_id}:{i}", system, user)
        status = "waiting" if answer is None else "done"
        if answer is not None:
            _store_facts(conn, doc_id, version, i, chunk, answer)
            done += 1
        else:
            waiting += 1
        upsert(conn, "reading", {"document_id": doc_id, "questionnaire_version": version, "chunk": i, "llm_key": key,
                                 "status": status, "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
               ["document_id", "questionnaire_version", "chunk"])
    conn.commit()
    return done, waiting


def _store_facts(conn: sqlite3.Connection, doc_id: str, version: str, chunk_no: int, chunk: str, answer: Dict) -> None:
    cfg = load()["reading"]
    conn.execute("DELETE FROM fact WHERE document_id=? AND questionnaire_version=? AND chunk=?", (doc_id, version, chunk_no))
    for f in answer.get("facts", []):
        quote = str(f.get("quote", ""))
        ftype = f.get("type") if f.get("type") in cfg["fact_types"] else "inferencia"
        topic = f.get("topic") if f.get("topic") in cfg["topics"] else "otro"
        conn.execute("INSERT INTO fact (document_id, questionnaire_version, chunk, topic, type, statement, quote, verified) "
                     "VALUES (?,?,?,?,?,?,?,?)",
                     (doc_id, version, chunk_no, topic, ftype, str(f.get("statement", "")), quote, int(D.quote_in(quote, chunk))))
