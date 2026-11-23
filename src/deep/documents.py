"""Text of SEC filings: HTML to text, 10-K / 10-Q sections, paragraphs and what changed from last year.

Pure functions (no network, no database), so they can be tested with small texts.
"""
import difflib
import html
import re
from typing import Dict, List, Tuple

TENK_ITEMS = ("1A", "1B", "1C", "1", "2", "3", "4", "5", "6", "7A", "7", "8", "9A", "9B", "9C", "9", "10")
_ITEM_RE = re.compile(r"(?im)^\s*item\s+(" + "|".join(TENK_ITEMS) + r")\b\s*[.:\-—–]?")


def html_to_text(doc: str) -> str:
    """Readable text with one block (paragraph, table row, list item) per line."""
    s = re.sub(r"(?is)<(script|style)\b[^>]*>.*?</\1>", " ", doc)
    s = re.sub(r"(?is)<ix:header>.*?</ix:header>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d|table)>", "\n", s)
    s = re.sub(r"(?i)</t[dh]>", " ", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s).replace("\xa0", " ").replace("​", " ")
    lines = (re.sub(r"[ \t\r\f\v]+", " ", line).strip() for line in s.splitlines())
    return "\n".join(line for line in lines if line)


def _spans(text: str, pattern: re.Pattern, keys) -> Dict[str, str]:
    """For each key, the longest span from one of its headings to the next heading of any key
    (the table of contents gives short spans; the body, the long one)."""
    hits = [(m.start(), m.group(1).upper()) for m in pattern.finditer(text)]
    best: Dict[str, str] = {}
    for i, (pos, key) in enumerate(hits):
        end = hits[i + 1][0] if i + 1 < len(hits) else len(text)
        if key in keys and end - pos > len(best.get(key, "")):
            best[key] = text[pos:end].strip()
    return best


def tenk_sections(text: str, wanted=("1", "1A", "7")) -> Dict[str, str]:
    return _spans(text, _ITEM_RE, set(wanted))


_NOTE_RE = re.compile(r"(?im)^\s*(?:note\s+)?(\d{1,2})\.?\s*[-—–:.]?\s*(commitments and contingencies|contingencies|legal proceedings|litigation)\b.*$")
_ANY_NOTE_RE = re.compile(r"(?m)^[ \t]*(?:NOTE|Note)[ \t]+\d{1,2}\.?[ \t]*[-—–:.]?[ \t]*[A-Z][A-Za-z ,&'’-]{3,80}$")


def contingencies_note(text: str, max_chars: int = 20000) -> str:
    """The note on commitments and contingencies (or legal proceedings) of the financial statements:
    the longest span from its heading to the next note heading."""
    best = ""
    for m in _NOTE_RE.finditer(text):
        nxt = next((n.start() for n in _ANY_NOTE_RE.finditer(text, m.end()) if n.group(0).strip() != m.group(0).strip()), len(text))
        if nxt - m.start() > len(best):
            best = text[m.start():nxt].strip()
    return best[:max_chars]


_GUIDE = re.compile(r"(?i)\b(outlook|guidance|targets?|expects?|forecast|anticipates?)\b")


def guidance_excerpt(text: str, before: int = 2, after: int = 25) -> str:
    """Only the lines around the outlook of an earnings release (an older one is read for its guidance)."""
    lines = text.split("\n")
    keep = set()
    for i, line in enumerate(lines):
        if _GUIDE.search(line):
            keep.update(range(max(0, i - before), min(len(lines), i + after + 1)))
    return "\n".join(lines[i] for i in sorted(keep))


_TENQ_RE = re.compile(r"(?im)^\s*item\s+(1A|1|2|3|4|5|6)\b\s*[.:\-—–]?")


def tenq_mdna(text: str) -> str:
    """Part I, Item 2 (Management's Discussion and Analysis): the longest 'Item 2' span."""
    return _spans(text, _TENQ_RE, {"2"}).get("2", "")


_END = (".", "!", "?", ":", ";", '"', "”", ")")
_PAGE = re.compile(r"(?i)table of contents|page \d{1,3}|\d{1,3}")


def paragraphs(text: str, min_chars: int) -> List[str]:
    """Paragraphs of at least min_chars. Some filings put every printed line in its own block; a line
    that does not end a sentence is joined to the next one when that one starts in lower case or the
    line itself is long (a wrapped line, not a heading). Page headers and numbers are skipped, so a
    paragraph cut by a page break is whole again."""
    out: List[str] = []
    cur, last = "", ""
    for line in (x.strip() for x in text.split("\n")):
        if not line or _PAGE.fullmatch(line):
            continue
        if cur and not last.endswith(_END) and (line[0].islower() or len(last) >= 60):
            cur += " " + line
        else:
            if cur:
                out.append(cur)
            cur = line
        last = line
    if cur:
        out.append(cur)
    return [p for p in out if len(p) >= min_chars]


def _norm(p: str) -> str:
    return re.sub(r"\d[\d,.]*", "#", p.lower())


def _shingles(p: str) -> set:
    w = p.split()
    return {" ".join(w[i:i + 3]) for i in range(max(1, len(w) - 2))}


def compare(current: str, prior: str, min_chars: int, minor_ratio: float, candidates: int = 3) -> List[Tuple[str, str]]:
    """Each paragraph of `current` with its status against `prior`: same (identical but for numbers),
    minor (only small edits), changed or new. A paragraph is compared character by character only with
    the `candidates` old paragraphs that share most word triples with it (a paragraph sharing none
    cannot be 50 % similar), which keeps a whole 10-K under a few seconds."""
    cur, old = paragraphs(current, min_chars), paragraphs(prior, min_chars)
    old_norm = [_norm(q) for q in old]
    old_set = set(old_norm)
    index: dict = {}
    for i, q in enumerate(old_norm):
        for s in _shingles(q):
            index.setdefault(s, []).append(i)
    out = []
    for p in cur:
        n = _norm(p)
        if n in old_set:
            out.append((p, "same"))
            continue
        hits: dict = {}
        for s in _shingles(n):
            for i in index.get(s, ()):
                hits[i] = hits.get(i, 0) + 1
        best = 0.0
        for i in sorted(hits, key=hits.get, reverse=True)[:candidates]:
            sm = difflib.SequenceMatcher(None, n, old_norm[i], autojunk=False)
            if sm.real_quick_ratio() <= best or sm.quick_ratio() <= best:
                continue
            best = max(best, sm.ratio())
            if best >= minor_ratio:
                break
        out.append((p, "minor" if best >= minor_ratio else "changed" if best >= 0.5 else "new"))
    return out


def changed_share(statuses: List[Tuple[str, str]]) -> float:
    """Share of the text (by characters) that is new or changed."""
    total = sum(len(p) for p, _ in statuses)
    moved = sum(len(p) for p, s in statuses if s in ("changed", "new"))
    return moved / total if total else 0.0


def chunks(paras: List[str], max_chars: int) -> List[str]:
    """Consecutive paragraphs grouped up to max_chars (a longer paragraph goes alone)."""
    out, cur, size = [], [], 0
    for p in paras:
        if cur and size + len(p) > max_chars:
            out.append("\n".join(cur))
            cur, size = [], 0
        cur.append(p)
        size += len(p) + 1
    if cur:
        out.append("\n".join(cur))
    return out


def normalize_quote(s: str) -> str:
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("—", "-").replace("–", "-").replace("•", " ")
    s = re.sub(r"[^\w%$.,;:'\"()\-/ ]", " ", s)
    return re.sub(r"\s+", " ", s).strip().lower()


def quote_in(quote: str, text: str) -> bool:
    """The quote appears literally in the text (ignoring case, spacing, typographic quotes and dashes);
    an ellipsis splits it into parts that must all appear, in order."""
    t = normalize_quote(text)
    parts = [normalize_quote(x) for x in re.split(r"\.\.\.|…", quote) if x.strip()]
    if not parts or sum(len(p) for p in parts) < 15:
        return False
    pos = 0
    for part in parts:
        i = t.find(part, pos)
        if i < 0:
            return False
        pos = i + len(part)
    return True
