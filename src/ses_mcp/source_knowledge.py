"""Deterministic, read-only indexing of configured FORTRAN and SES documentation."""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .config import Settings

INDEX_FORMAT_VERSION = "1.0"
SOURCE_EXTENSIONS = (".f", ".for", ".ftn", ".f77", ".f90", ".f95", ".f03", ".f08")
DOCUMENT_EXTENSIONS = (".txt", ".md", ".rst")
SAFETY_NOTE = "Static source analysis is not proof of runtime behaviour or engineering validity."
_IGNORED_DIRS = {".git", ".hg", ".svn", "__pycache__", "node_modules", "build", "dist", "runs"}
_IDENT = re.compile(r"[A-Za-z][A-Za-z0-9_$]*")
_UNIT = re.compile(r"^\s*(?:(?:\d+)\s+)?(?:(?:INTEGER|REAL|DOUBLE\s+PRECISION|LOGICAL|CHARACTER(?:\s*\*\s*\d+)?|COMPLEX)\s+)?(PROGRAM|SUBROUTINE|FUNCTION|BLOCK\s+DATA)\s*([A-Z][A-Z0-9_$]*)?\s*(?:\(([^)]*)\))?", re.I)
_DECL = re.compile(r"^\s*(INTEGER|REAL|DOUBLE\s+PRECISION|LOGICAL|CHARACTER(?:\s*\*\s*\d+)?|COMPLEX|DIMENSION|EXTERNAL|SAVE|PARAMETER)\b(.*)$", re.I)
_CALL = re.compile(r"\bCALL\s+([A-Z][A-Z0-9_$]*)\s*(?:\((.*?)\))?", re.I)
_INCLUDE = re.compile(r"\bINCLUDE\s*['\"]([^'\"]+)['\"]", re.I)
_COMMON = re.compile(r"\bCOMMON\s*(?:/\s*([^/]*)\s*/)?\s*(.*)$", re.I)
_ASSIGN = re.compile(r"(?<![<>=/])\b([A-Z][A-Z0-9_$]*)\s*(?:\([^=]*\))?\s*=(?!=)", re.I)
_KEYWORDS = {word.casefold() for word in "program subroutine function block data end integer real double precision logical character complex dimension external save parameter common include call if then else elseif endif do continue stop return write read print format goto go to implicit none equivalence data open close rewind backspace entry pause assign and or not eq ne lt le gt ge true false".split()}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _inside(path: Path, roots: Iterable[Path], *, strict: bool = True) -> Path:
    resolved = path.expanduser().resolve(strict=strict)
    allowed = tuple(root.expanduser().resolve(strict=False) for root in roots)
    if not any(resolved == root or root in resolved.parents for root in allowed):
        raise ValueError("path is outside configured allowed roots")
    return resolved


def _display(path: Path, roots: Iterable[Path]) -> str:
    resolved = path.resolve(strict=False)
    for number, root in enumerate(roots, 1):
        try:
            return f"root-{number}/{resolved.relative_to(root.resolve(strict=False)).as_posix()}"
        except ValueError:
            pass
    return path.name


def _index_path(settings: Settings) -> Path:
    root = settings.managed_source_index_root.resolve(strict=False)
    run_root = settings.run_root.resolve(strict=False)
    configured = settings.source_index_root is not None
    if not configured and not (root == run_root or run_root in root.parents):
        raise ValueError("managed source index root must be beneath run_root")
    return root / "fortran-index-v1.json"


def _logical_statements(lines: list[str], fixed: bool) -> tuple[list[dict], list[dict]]:
    statements: list[dict] = []
    comments: list[dict] = []
    current: dict | None = None
    for number, raw in enumerate(lines, 1):
        text = raw.rstrip("\r\n")
        if fixed:
            if text and text[0] in "Cc*!":
                comments.append({"line_start": number, "line_end": number, "text": text[1:].strip()})
                continue
            if not text.strip():
                continue
            continuation = len(text) >= 6 and text[5] not in " 0"
            body = text[6:72] if len(text) > 6 else ""
        else:
            stripped = text.lstrip()
            if stripped.startswith("!"):
                comments.append({"line_start": number, "line_end": number, "text": stripped[1:].strip()})
                continue
            code = text.split("!", 1)[0]
            continuation = bool(current and (current["text"].rstrip().endswith("&") or code.lstrip().startswith("&")))
            body = code.lstrip().lstrip("&").rstrip("&")
        if continuation and current:
            current["text"] += " " + body.strip()
            current["line_end"] = number
            current["physical_lines"].append(number)
        else:
            if current:
                statements.append(current)
            current = {"text": body.strip(), "line_start": number, "line_end": number, "physical_lines": [number]}
    if current:
        statements.append(current)
    return statements, comments


def _names(fragment: str) -> list[str]:
    fragment = fragment.split("!", 1)[0]
    fragment = re.sub(r"\([^)]*\)", "", fragment)
    result = []
    for piece in fragment.replace("::", " ").split(","):
        found = _IDENT.search(piece.strip())
        if found:
            result.append(found.group(0).casefold())
    return result


def _location(file_id: str, stmt: dict, routine: str | None = None) -> dict:
    return {"file": file_id, "line_start": stmt["line_start"], "line_end": stmt["line_end"], "routine": routine}


def _parse_source(path: Path, file_id: str, max_bytes: int) -> dict:
    size = path.stat().st_size
    if size > max_bytes:
        raise ValueError(f"file exceeds source_max_file_bytes ({size} > {max_bytes})")
    raw = path.read_bytes()
    encoding = "utf-8"
    try:
        text = raw.decode(encoding)
    except UnicodeDecodeError:
        encoding = "cp1252"
        text = raw.decode(encoding, errors="replace")
    lines = text.splitlines()
    fixed = path.suffix.casefold() in {".f", ".for", ".ftn", ".f77"}
    statements, comments = _logical_statements(lines, fixed)
    routines: list[dict] = []
    current: dict | None = None
    warnings: list[dict] = []
    all_refs: list[dict] = []
    for stmt in statements:
        code = stmt["text"]
        upper = code.upper()
        unit = _UNIT.match(code)
        if unit:
            if current:
                current["line_end"] = stmt["line_start"] - 1
                warnings.append({"code": "implicit_unit_end", "line": stmt["line_start"], "message": f"{current['name']} ended at next unit"})
            kind = re.sub(r"\s+", "_", unit.group(1).casefold())
            name = (unit.group(2) or "block_data").casefold()
            current = {"name": name, "kind": kind, "arguments": _names(unit.group(3) or ""), "file": file_id,
                       "line_start": stmt["line_start"], "line_end": len(lines), "declarations": [], "symbols": [],
                       "common_blocks": [], "includes": [], "calls": [], "assignments": [], "references": [],
                       "comments": [], "warnings": []}
            nearby = [c for c in comments if c["line_end"] < stmt["line_start"] and stmt["line_start"] - c["line_end"] <= 3]
            current["comments"] = nearby[-3:]
            routines.append(current)
        routine_name = current["name"] if current else None
        if re.match(r"^\s*END(?:\s+(?:PROGRAM|SUBROUTINE|FUNCTION|BLOCK\s+DATA))?\s*$", code, re.I) and current:
            current["line_end"] = stmt["line_end"]
            current = None
            continue
        decl = _DECL.match(code)
        if decl and current:
            names = _names(decl.group(2))
            item = {"type": decl.group(1).lower(), "symbols": names, **_location(file_id, stmt, current["name"])}
            current["declarations"].append(item)
            current["symbols"].extend(name for name in names if name not in current["symbols"])
        inc = _INCLUDE.search(code)
        if inc:
            target = inc.group(1)
            item = {"target": target, **_location(file_id, stmt, routine_name)}
            if current: current["includes"].append(item)
        common = _COMMON.search(code)
        if common and current:
            item = {"name": (common.group(1) or "blank").strip().casefold(), "members": _names(common.group(2)), **_location(file_id, stmt, routine_name)}
            current["common_blocks"].append(item)
        for call in _CALL.finditer(code):
            if current:
                current["calls"].append({"name": call.group(1).casefold(), **_location(file_id, stmt, routine_name)})
        assignment_names = {match.group(1).casefold() for match in _ASSIGN.finditer(code)}
        if current:
            for name in sorted(assignment_names):
                current["assignments"].append({"symbol": name, **_location(file_id, stmt, routine_name)})
        identifiers = [m.group(0).casefold() for m in _IDENT.finditer(code)]
        for name in identifiers:
            if name in _KEYWORDS or name == routine_name:
                continue
            ref = {"symbol": name, "access": "write" if name in assignment_names else "read", **_location(file_id, stmt, routine_name)}
            all_refs.append(ref)
            if current: current["references"].append(ref)
    return {"id": file_id, "sha256": hashlib.sha256(raw).hexdigest(), "size": size, "encoding": encoding,
            "line_count": len(lines), "fixed_form": fixed, "routines": routines, "comments": comments, "statements": statements,
            "references": all_refs, "warnings": warnings}


def _iter_allowed_files(roots: tuple[Path, ...], extensions: tuple[str, ...], max_files: int) -> tuple[list[tuple[Path, str]], list[dict]]:
    found: list[tuple[Path, str]] = []
    warnings: list[dict] = []
    for root_number, configured_root in enumerate(roots, 1):
        root = configured_root.resolve(strict=False)
        if not root.is_dir():
            warnings.append({"code": "missing_root", "root": f"root-{root_number}"})
            continue
        for directory, dirs, filenames in os.walk(root, followlinks=False):
            directory_path = Path(directory)
            dirs[:] = sorted([d for d in dirs if d.casefold() not in _IGNORED_DIRS and not (directory_path / d).is_symlink()], key=str.casefold)
            for filename in sorted(filenames, key=str.casefold):
                candidate = directory_path / filename
                if candidate.suffix.casefold() not in extensions or candidate.is_symlink():
                    continue
                try:
                    resolved = _inside(candidate, (root,))
                except (OSError, ValueError) as exc:
                    warnings.append({"code": "path_escape", "file": filename, "message": str(exc)})
                    continue
                found.append((resolved, f"root-{root_number}/{resolved.relative_to(root).as_posix()}"))
                if len(found) >= max_files:
                    warnings.append({"code": "file_limit_reached", "limit": max_files})
                    return found, warnings
    return found, warnings


def _root_identity(roots: tuple[Path, ...]) -> list[dict]:
    return [{"id": f"root-{number}", "path_hash": hashlib.sha256(str(root.resolve(strict=False)).encode()).hexdigest(), "exists": root.is_dir()}
            for number, root in enumerate(roots, 1)]


def build_source_index(settings: Settings) -> dict:
    if not settings.fortran_source_roots:
        return _not_configured()
    files, warnings = _iter_allowed_files(settings.fortran_source_roots, SOURCE_EXTENSIONS, settings.source_max_files)
    parsed: list[dict] = []
    failures: list[dict] = []
    for path, file_id in files:
        try:
            parsed.append(_parse_source(path, file_id, settings.source_max_file_bytes))
        except (OSError, ValueError) as exc:
            failures.append({"file": file_id, "message": str(exc)})
    documents = []
    doc_files, doc_warnings = _iter_allowed_files(settings.ses_documentation_roots, DOCUMENT_EXTENSIONS, settings.source_max_files)
    warnings.extend(doc_warnings)
    for path, file_id in doc_files:
        try:
            if path.stat().st_size > settings.source_max_file_bytes:
                raise ValueError("document exceeds source_max_file_bytes")
            raw = path.read_bytes(); encoding = "utf-8"
            try: text = raw.decode(encoding)
            except UnicodeDecodeError: encoding = "cp1252"; text = raw.decode(encoding, errors="replace")
            documents.append({"id": file_id, "sha256": hashlib.sha256(raw).hexdigest(), "encoding": encoding, "size": len(raw), "lines": text.splitlines()})
        except (OSError, ValueError) as exc:
            failures.append({"file": file_id, "message": str(exc)})
    built_at = datetime.now(timezone.utc).isoformat()
    manifest_seed = [(f["id"], f["sha256"]) for f in parsed] + [(d["id"], d["sha256"]) for d in documents]
    index_id = hashlib.sha256(json.dumps(manifest_seed, sort_keys=True).encode()).hexdigest()
    payload = {"format_version": INDEX_FORMAT_VERSION, "index_id": index_id, "built_at": built_at,
               "source_roots": _root_identity(settings.fortran_source_roots), "documentation_roots": _root_identity(settings.ses_documentation_roots),
               "configuration": {"source_extensions": list(SOURCE_EXTENSIONS), "max_file_bytes": settings.source_max_file_bytes, "max_files": settings.source_max_files},
               "files": parsed, "documents": documents, "warnings": warnings, "parse_failures": failures,
               "parser_coverage": {"fixed_form": True, "continuations": True, "program_units": True, "calls": True, "declarations": "heuristic", "function_references": "limited", "data_flow": "static lexical references only"}}
    destination = _index_path(settings)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=".fortran-index-", suffix=".json", dir=destination.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(payload, stream, indent=2, sort_keys=True)
            stream.flush(); os.fsync(stream.fileno())
        os.replace(temp_name, destination)
    finally:
        if os.path.exists(temp_name): os.unlink(temp_name)
    return {"configured": True, "index_id": index_id, "index_version": INDEX_FORMAT_VERSION, "built_at": built_at,
            "indexed_file_count": len(parsed), "indexed_routine_count": sum(len(f["routines"]) for f in parsed),
            "indexed_document_count": len(documents), "warnings": warnings, "parse_failures": failures, "current": True,
            "safety_note": SAFETY_NOTE}


def _not_configured() -> dict:
    return {"configured": False, "status": "not_configured", "index_version": INDEX_FORMAT_VERSION,
            "message": "No authorized FORTRAN source roots are configured.", "safety_note": SAFETY_NOTE}


def _load(settings: Settings) -> dict:
    if not settings.fortran_source_roots: raise RuntimeError("source analysis is not configured")
    path = _index_path(settings)
    if not path.is_file(): raise RuntimeError("source index has not been built")
    return json.loads(path.read_text(encoding="utf-8"))


def _current_state(settings: Settings, index: dict) -> tuple[bool, list[dict]]:
    changes = []
    indexed = {item["id"]: item["sha256"] for item in index["files"]}
    files, warnings = _iter_allowed_files(settings.fortran_source_roots, SOURCE_EXTENSIONS, settings.source_max_files)
    current = {}
    for path, file_id in files:
        try: current[file_id] = _sha256(path)
        except OSError as exc: warnings.append({"code": "hash_failure", "file": file_id, "message": str(exc)})
    for file_id in sorted(indexed.keys() | current.keys()):
        if indexed.get(file_id) != current.get(file_id):
            changes.append({"file": file_id, "change": "added" if file_id not in indexed else "removed" if file_id not in current else "modified"})
    return not changes and not warnings, changes + warnings


def get_source_index_status(settings: Settings) -> dict:
    if not settings.fortran_source_roots: return _not_configured()
    path = _index_path(settings)
    if not path.is_file():
        return {"configured": True, "status": "not_built", "index_version": INDEX_FORMAT_VERSION,
                "source_roots": _root_identity(settings.fortran_source_roots), "current": False, "safety_note": SAFETY_NOTE}
    index = _load(settings); current, stale_reasons = _current_state(settings, index)
    return {"configured": True, "status": "current" if current else "stale", "index_id": index["index_id"],
            "index_version": index["format_version"], "built_at": index["built_at"], "current": current,
            "indexed_file_count": len(index["files"]), "indexed_routine_count": sum(len(f["routines"]) for f in index["files"]),
            "indexed_document_count": len(index.get("documents", [])), "source_extensions": list(SOURCE_EXTENSIONS),
            "source_roots": index["source_roots"], "warnings": index["warnings"], "parse_failures": index["parse_failures"],
            "stale_reasons": stale_reasons, "parser_coverage": index["parser_coverage"], "safety_note": SAFETY_NOTE}


def _envelope(index: dict, items: list, limit: int, key: str = "results") -> dict:
    return {"index_id": index["index_id"], "index_version": index["format_version"], "total": len(items), "returned": min(limit, len(items)),
            "limit": limit, "truncated": len(items) > limit, key: items[:limit], "warnings": index.get("warnings", []),
            "parser_coverage": index["parser_coverage"], "safety_note": SAFETY_NOTE}


def _limit(settings: Settings, limit: int) -> int:
    if not 1 <= limit <= settings.source_result_limit: raise ValueError(f"limit must be between 1 and {settings.source_result_limit}")
    return limit


def _routines(index: dict) -> list[dict]:
    return [routine for file in index["files"] for routine in file["routines"]]


def search_fortran_source(settings: Settings, query: str, search_type: str = "exact", file_filter: str | None = None, routine_filter: str | None = None, limit: int = 50) -> dict:
    index = _load(settings); _limit(settings, limit)
    allowed = {"exact", "symbol", "routine", "comment", "declaration", "reference"}
    if search_type not in allowed: raise ValueError(f"search_type must be one of {sorted(allowed)}")
    needle = query.casefold(); matches = []
    for file in index["files"]:
        if file_filter and file_filter.casefold() not in file["id"].casefold(): continue
        for routine in file["routines"]:
            if routine_filter and routine_filter.casefold() != routine["name"]: continue
            candidates = []
            if search_type == "routine": candidates = [(routine["name"], routine["line_start"], routine["line_start"], "routine")]
            elif search_type == "declaration": candidates = [(" ".join(d["symbols"]), d["line_start"], d["line_end"], "declaration") for d in routine["declarations"]]
            elif search_type in {"symbol", "reference"}: candidates = [(r["symbol"], r["line_start"], r["line_end"], "reference") for r in routine["references"]]
            else: candidates = [(c["text"], c["line_start"], c["line_end"], "comment") for c in routine["comments"]]
            for text, start, end, kind in candidates:
                matched = text.casefold() == needle if search_type in {"symbol", "routine"} else needle in text.casefold()
                if matched: matches.append({"matched_text": text[:300], "file": file["id"], "line_start": start, "line_end": end, "routine": routine["name"], "match_type": kind, "sha256": file["sha256"]})
        if search_type in {"exact", "comment"}:
            for comment in file["comments"]:
                if needle in comment["text"].casefold(): matches.append({"matched_text": comment["text"][:300], "file": file["id"], **comment, "routine": None, "match_type": "comment", "sha256": file["sha256"]})
        if search_type == "exact":
            for statement in file.get("statements", []):
                if needle in statement["text"].casefold():
                    enclosing = next((r["name"] for r in file["routines"] if r["line_start"] <= statement["line_start"] <= r["line_end"]), None)
                    matches.append({"matched_text": statement["text"][:300], "file": file["id"], "line_start": statement["line_start"], "line_end": statement["line_end"], "routine": enclosing, "match_type": "exact_text", "sha256": file["sha256"]})
    return _envelope(index, matches, limit)


def inspect_fortran_routine(settings: Settings, name: str, excerpt_lines: int = 20) -> dict:
    index = _load(settings); matches = [r for r in _routines(index) if r["name"] == name.casefold()]
    if not matches: return _envelope(index, [], 1, "definitions") | {"routine": name, "ambiguous": False}
    definitions = []
    for routine in matches:
        file = next(f for f in index["files"] if f["id"] == routine["file"])
        callers = _caller_edges(index, routine["name"])
        definitions.append(routine | {"sha256": file["sha256"], "callers": callers,
                                     "source_excerpt": get_fortran_source_excerpt(settings, file["id"], routine["line_start"], min(routine["line_end"], routine["line_start"] + excerpt_lines - 1), excerpt_lines)["lines"]})
    return _envelope(index, definitions, len(definitions), "definitions") | {"routine": name, "ambiguous": len(definitions) > 1}


def _caller_edges(index: dict, name: str) -> list[dict]:
    definitions = [r for r in _routines(index) if r["name"] == name]
    edges = []
    for routine in _routines(index):
        for call in routine["calls"]:
            if call["name"] == name:
                edges.append(call | {"caller": routine["name"], "resolution": "ambiguous" if len(definitions) > 1 else "resolved" if definitions else "unresolved"})
    return edges


def find_fortran_callers(settings: Settings, routine: str, limit: int = 50) -> dict:
    index = _load(settings); _limit(settings, limit)
    return _envelope(index, _caller_edges(index, routine.casefold()), limit, "callers") | {"routine": routine}


def find_fortran_callees(settings: Settings, routine: str, limit: int = 50) -> dict:
    index = _load(settings); _limit(settings, limit); matches = [r for r in _routines(index) if r["name"] == routine.casefold()]
    definitions = {}
    for r in _routines(index): definitions.setdefault(r["name"], []).append(r)
    edges = [call | {"caller": item["name"], "resolution": "ambiguous" if len(definitions.get(call["name"], [])) > 1 else "resolved" if call["name"] in definitions else "unresolved"}
             for item in matches for call in item["calls"]]
    return _envelope(index, edges, limit, "callees") | {"routine": routine, "ambiguous_definition": len(matches) > 1}


def trace_fortran_symbol(settings: Settings, symbol: str, routine: str | None = None, file: str | None = None, limit: int = 100) -> dict:
    index = _load(settings); _limit(settings, limit); needle = symbol.casefold(); declarations=[]; assignments=[]; references=[]; common=[]
    for item in _routines(index):
        if routine and item["name"] != routine.casefold(): continue
        if file and file.casefold() not in item["file"].casefold(): continue
        declarations.extend(d for d in item["declarations"] if needle in d["symbols"])
        assignments.extend(a for a in item["assignments"] if a["symbol"] == needle)
        references.extend(r for r in item["references"] if r["symbol"] == needle and r["access"] == "read")
        common.extend(c for c in item["common_blocks"] if needle in c["members"])
    combined = [{"kind": "declaration", **x} for x in declarations] + [{"kind": "assignment", **x} for x in assignments] + [{"kind": "reference", **x} for x in references] + [{"kind": "common", **x} for x in common]
    return _envelope(index, combined, limit, "occurrences") | {"symbol": symbol, "static_analysis_only": True}


def inspect_common_block(settings: Settings, name: str, limit: int = 100) -> dict:
    index = _load(settings); _limit(settings, limit); needle = name.strip("/").casefold() or "blank"; declarations=[]
    for routine in _routines(index): declarations.extend(c for c in routine["common_blocks"] if c["name"] == needle)
    layouts = {tuple(d["members"]) for d in declarations}
    return _envelope(index, declarations, limit, "declarations") | {"common_block": needle, "inconsistent_layout": len(layouts) > 1, "layouts": [list(x) for x in sorted(layouts)]}


def get_fortran_source_excerpt(settings: Settings, file_id: str, line_start: int, line_end: int, max_lines: int = 80) -> dict:
    index = _load(settings)
    if line_start < 1 or line_end < line_start or line_end - line_start + 1 > max_lines or max_lines > 200: raise ValueError("invalid or excessive line range")
    record = next((f for f in index["files"] if f["id"] == file_id), None)
    if not record: raise ValueError("file is not in the current source index")
    root_token, relative = file_id.split("/", 1); root_number = int(root_token.split("-")[1])
    if root_number < 1 or root_number > len(settings.fortran_source_roots): raise ValueError("invalid indexed source identity")
    path = _inside(settings.fortran_source_roots[root_number - 1] / Path(relative), (settings.fortran_source_roots[root_number - 1],))
    if _sha256(path) != record["sha256"]: raise RuntimeError("indexed source file has changed; rebuild the index")
    raw = path.read_bytes(); text = raw.decode(record["encoding"], errors="replace").splitlines(); selected = text[line_start-1:line_end]
    return {"index_id": index["index_id"], "file": file_id, "sha256": record["sha256"], "line_start": line_start, "line_end": min(line_end, len(text)),
            "lines": [{"line": line_start+i, "text": value[:500]} for i, value in enumerate(selected)], "truncated": line_end > len(text), "safety_note": SAFETY_NOTE}


def get_algorithm_evidence(settings: Settings, question: str, limit: int = 30) -> dict:
    index = _load(settings); _limit(settings, limit)
    terms = [term.casefold() for term in _IDENT.findall(question) if len(term) >= 3 and term.casefold() not in _KEYWORDS]
    evidence=[]
    for term in terms:
        result = search_fortran_source(settings, term, "exact", limit=limit)
        evidence.extend(result["results"])
    docs=[]
    for doc in index.get("documents", []):
        for number, line in enumerate(doc["lines"], 1):
            if any(term in line.casefold() for term in terms): docs.append({"file": doc["id"], "line_start": number, "line_end": number, "excerpt": line[:400], "sha256": doc["sha256"], "evidence_type": "documentation"})
    return {"index_id": index["index_id"], "question": question, "search_terms": terms, "source_evidence": evidence[:limit], "documentation_evidence": docs[:limit],
            "truncated": len(evidence) > limit or len(docs) > limit, "gaps": ["Deterministic lexical search may miss synonyms and indirect data flow."],
            "interpretation_performed": False, "parser_coverage": index["parser_coverage"], "safety_note": SAFETY_NOTE}


def _load_mappings(settings: Settings) -> list[dict]:
    if settings.source_mapping_file is None: return []
    path = _inside(settings.source_mapping_file, (settings.source_mapping_file.parent,))
    data = json.loads(path.read_text(encoding="utf-8"))
    records = data.get("mappings", data) if isinstance(data, dict) else data
    if not isinstance(records, list): raise ValueError("mapping file must contain a list or a mappings list")
    valid_status = {"verified", "inferred", "proposed", "unknown"}; valid_kind = {"input", "output"}
    for number, record in enumerate(records, 1):
        if not isinstance(record, dict) or record.get("kind") not in valid_kind or record.get("status") not in valid_status:
            raise ValueError(f"invalid mapping record {number}")
        if record["kind"] == "input" and not (record.get("form") and record.get("field")): raise ValueError(f"input mapping record {number} requires form and field")
        if record["kind"] == "output" and not record.get("quantity"): raise ValueError(f"output mapping record {number} requires quantity")
    return records


def map_ses_input_field(settings: Settings, form: str, field: str) -> dict:
    records = [r for r in _load_mappings(settings) if r["kind"] == "input" and str(r["form"]).casefold() == str(form).casefold() and str(r["field"]).casefold() == str(field).casefold()]
    status = get_source_index_status(settings)
    return {"form": form, "field": field, "matches": records, "mapping_status": records[0]["status"] if len(records) == 1 else "unknown", "ambiguous": len(records) > 1,
            "index_id": status.get("index_id"), "warnings": [] if records else ["No reviewed mapping exists; no mapping was inferred from variable names."], "safety_note": SAFETY_NOTE}


def map_ses_output_quantity(settings: Settings, quantity: str) -> dict:
    records = [r for r in _load_mappings(settings) if r["kind"] == "output" and str(r["quantity"]).casefold() == quantity.casefold()]
    status = get_source_index_status(settings)
    return {"quantity": quantity, "matches": records, "mapping_status": records[0]["status"] if len(records) == 1 else "unknown", "ambiguous": len(records) > 1,
            "index_id": status.get("index_id"), "warnings": [] if records else ["No reviewed mapping exists; no mapping was inferred from variable names."], "safety_note": SAFETY_NOTE}
