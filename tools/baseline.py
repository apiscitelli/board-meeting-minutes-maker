# SPDX-License-Identifier: AGPL-3.0-or-later
"""Baseline test: run the minutes program on a folder of transcripts and report how it did.

For each transcript in the folder:
  - an agenda is used if there is a file named '<transcript name>.agenda.<txt|docx|pdf>';
  - with --both, it also runs WITHOUT the agenda, to compare;
  - if there is an answer key '<transcript name>.key.json' (the made-up test meetings have
    one), the minutes are scored against it. Test versions of a made-up meeting
    ('<name>.unlabelled.txt', '.speakers.txt', '.timestamped.txt', from
    tools/make_transcript_variants.py) use the original meeting's key;
  - '<name>.attendees.txt' sets that meeting's Who attended (one name per line, or commas);
    --no-attendees ignores these files. They are not meetings themselves.

Results go to the output folder:
  - the generated minutes (.docx) for each run,
  - report.md: timings, computer details and scores, with NO meeting content, so it is
    safe to share even when the transcripts are real,
  - details.md: what the model extracted, side by side with the answer key. This DOES
    contain meeting content: keep it private when the transcripts are real.

Examples:
  python tools/baseline.py baseline_input --both
  python tools/baseline.py tests/fixtures/synthetic --engine cpu
  python tools/baseline.py tests/fixtures/synthetic --server-url http://127.0.0.1:8080   (an engine you started)
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import docx  # noqa: E402

from minutes.engine import start_engine_for_tools  # noqa: E402
from minutes.llm_client import EngineError, LlamaServerClient  # noqa: E402
from minutes.pipeline import Minutes, Settings, generate_minutes  # noqa: E402
from minutes.readers import SUPPORTED_EXTENSIONS, read_document  # noqa: E402
from minutes.transcripts import normalize_transcript  # noqa: E402
from minutes.writer import in_camera_path, write_docx, write_in_camera_docx  # noqa: E402


# ----------------------------------------------------------------- the runs
TERMS_TEMPLATE = """\
# NAMES AND ACRONYMS (optional)
#
# Under NAMES:, type the names your transcripts tend to get wrong (people, organizations,
# places), spelled the way they should appear in the minutes. One per line.
# Under ACRONYMS:, type your acronyms, one per line, with their meaning after = if you like.
# For example:
#
#     NAMES:
#     Jennifer Adeyemi
#     Brightline Studio
#
#     ACRONYMS:
#     MLS = Maplewood Literacy Society
#     ED = Executive Director
#
# Lines starting with # are ignored. Save the file; every later run uses it.
# This file stays on your computer: it is never uploaded or added to GitHub.
# ------------------------------------------------------------------------------------------

NAMES:


ACRONYMS:

"""


def read_terms_file(text: str) -> tuple[str, str]:
    """(names, acronyms) from terms.txt: lines under 'ACRONYMS:' are acronyms, the rest are names."""
    names: list[str] = []
    acronyms: list[str] = []
    target = names
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        heading = line.rstrip(":").strip().lower()
        if line.endswith(":") and heading in ("names", "acronyms"):
            target = acronyms if heading == "acronyms" else names
            continue
        target.append(line)
    return ", ".join(names), ", ".join(acronyms)


# Test versions of a made-up meeting (tools/make_transcript_variants.py), scored against the
# original meeting's answer key: "garden_board.unlabelled.txt" uses "garden_board.key.json".
VARIANT_TAGS = ("unlabelled", "speakers", "timestamped")


def _key_path(folder: Path, stem: str) -> Path | None:
    """The answer key for a transcript: its own, or for a variant, the original meeting's.

    Variants usually sit in their own folder, so the original's key is also looked for in
    tests/fixtures/synthetic."""
    candidates = [folder / f"{stem}.key.json"]
    base, _, tag = stem.rpartition(".")
    if base and tag.lower() in VARIANT_TAGS:
        candidates += [folder / f"{base}.key.json", ROOT / "tests" / "fixtures" / "synthetic" / f"{base}.key.json"]
    return next((p for p in candidates if p.exists()), None)


def find_meetings(folder: Path) -> list[dict]:
    meetings = []
    for path in sorted(folder.iterdir()):
        lower = path.name.lower()
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS or ".agenda." in lower or ".attendees." in lower:
            continue
        if path.name.lower().startswith(("minutes - ", "~$")):
            continue
        if path.name.lower() in ("terms.txt", "readme.txt"):
            continue
        stem = path.stem
        agenda = next((p for p in folder.iterdir()
                       if p.name.lower().startswith(stem.lower() + ".agenda.")
                       and p.suffix.lower() in SUPPORTED_EXTENSIONS), None)
        key_path = _key_path(folder, stem)
        key = json.loads(key_path.read_text(encoding="utf-8")) if key_path else None
        attendees_path = folder / f"{stem}.attendees.txt"
        attendees = ([n.strip() for n in re.split(r"[,;\n]", attendees_path.read_text(encoding="utf-8")) if n.strip()]
                     if attendees_path.exists() else [])
        meetings.append({"name": stem, "transcript": path, "agenda": agenda, "key": key, "attendees": attendees})
    return meetings


class TimedClient:
    """Wraps a client to count model calls and time them."""

    def __init__(self, client):
        self.client = client
        self.model = client.model
        self.calls = 0
        self.seconds = 0.0
        self.tokens = 0

    def chat_json(self, system, user, schema):
        start = time.monotonic()
        try:
            return self.client.chat_json(system, user, schema)
        finally:
            self.calls += 1
            self.seconds += time.monotonic() - start
            self.tokens += self.client.activity().tokens


def run_one(client, meeting: dict, use_agenda: bool, out_dir: Path, settings: Settings) -> dict:
    transcript = normalize_transcript(read_document(meeting["transcript"]))
    agenda = read_document(meeting["agenda"]) if (use_agenda and meeting["agenda"]) else None
    key = meeting["key"] or {}
    settings = Settings(**{**settings.__dict__, "meeting_type": key.get("meeting_type", settings.meeting_type),
                           **key.get("settings", {}),
                           "attendees": meeting.get("attendees") or []})
    timed = TimedClient(client)
    label = f"{meeting['name']} ({'with agenda' if agenda else 'no agenda'})"
    print(f"\n=== {label}: {len(transcript.split()):,} words ===", flush=True)
    start = time.monotonic()
    minutes = generate_minutes(timed, transcript, agenda, settings,
                               progress=lambda f, m: print(f"  [{f:4.0%}] {m}", flush=True))
    seconds = time.monotonic() - start
    out_path = out_dir / f"Minutes - {meeting['name']} - {'agenda' if agenda else 'no agenda'}.docx"
    write_docx(minutes, out_path)
    ic_path = write_in_camera_docx(minutes, in_camera_path(out_path)) if settings.in_camera_separate else None
    doc_text = docx_text(out_path)
    ic_text = docx_text(ic_path) if ic_path else ""
    result = {
        "label": label,
        "name": meeting["name"],
        "with_agenda": bool(agenda),
        "words": len(transcript.split()),
        "seconds": round(seconds, 1),
        "model_calls": timed.calls,
        "pieces_written": timed.tokens,
        "sections": len(minutes.sections),
        "motions": sum(len(s.motions) for s in minutes.sections),
        "actions": len(minutes.all_action_items()),
        "present": len(minutes.info.present),
        "to_be_confirmed": doc_text.count("[to be confirmed]") + doc_text.count("[Result to be confirmed]"),
        "check_figure": doc_text.count("[check figure]"),
        "output": out_path.name,
    }
    result["extracted"] = describe(minutes)
    if meeting["key"]:
        result["score"] = score(result["extracted"], meeting["key"], doc_text, bool(agenda), ic_text)
    print(f"  done in {fmt_time(seconds)}", flush=True)
    return result


def docx_text(path: Path) -> str:
    document = docx.Document(str(path))
    parts = [p.text for p in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts.extend(cell.text for cell in row.cells)
    return "\n".join(parts)


# ------------------------------------------------------------------ scoring
def _matches(text: str, groups: list[list[str]], exclude: list[str] | None = None) -> bool:
    text = text.lower()
    if any(word.lower() in text for word in exclude or []):
        return False
    return all(any(word.lower() in text for word in group) for group in groups)


def _has_name(field: str, names) -> bool:
    if isinstance(names, str):
        names = [names]
    field = field.lower()
    return any(name and name.lower() in field for name in names)


def _under_item(heading: str, item: str) -> bool:
    """Is a motion's heading the expected agenda item ('5.1 Office Lease', '2. Approval...', 'Other Business')?"""
    heading = heading.strip().lower()
    if item.lower() == "other":
        return heading.startswith("other")
    return heading.startswith(item.lower() + " ") or heading.startswith(item.lower() + ". ")


def _result_kind(result: str) -> str:
    result = result.lower()
    for kind, words in (("defeated", ("defeat", "lost", "fail")), ("tabled", ("tabl", "defer", "postpon")),
                        ("withdrawn", ("withdr",)), ("carried", ("carried", "pass", "approved", "adopted", "acclaim", "elected"))):
        if any(w in result for w in words):
            return kind
    return "unclear"


def _assign(keys: list[dict], items: list[str]) -> dict[int, int]:
    """Pair answer-key entries with extracted items (best overall pairing, not first-come)."""
    candidates = [[j for j, text in enumerate(items) if _matches(text, k["keywords"], k.get("exclude"))]
                  for k in keys]
    owner_of: dict[int, int] = {}  # item index -> key index

    def place(k: int, seen: set[int]) -> bool:
        for j in candidates[k]:
            if j in seen:
                continue
            seen.add(j)
            if j not in owner_of or place(owner_of[j], seen):
                owner_of[j] = k
                return True
        return False

    for k in range(len(keys)):
        place(k, set())
    return {k: j for j, k in owner_of.items()}


def score(data, key: dict, doc_text: str, used_agenda: bool | None = None, ic_text: str = "") -> dict:
    """Score extracted minutes (a Minutes object, or the dict saved in results.json) against a key."""
    if isinstance(data, Minutes):
        used_agenda = data.used_agenda
        data = describe(data)
    motions, actions = data["motions"], data["actions"]
    info = _Info(data)
    checks: list[tuple[str, bool, str]] = []  # (check, passed, note)

    key_motions = key.get("motions", [])
    paired = _assign(key_motions, [m["text"] for m in motions])
    motion_rows = []
    for k, km in enumerate(key_motions):
        found = paired.get(k)
        row = {"name": km["name"], "optional": km.get("optional", False), "found": found is not None}
        if found is not None:
            m = motions[found]
            row["moved_ok"] = _has_name(m["moved_by"], km["moved_by"]) if km.get("moved_by") else None
            row["seconded_ok"] = _has_name(m["seconded_by"], km["seconded_by"]) if km.get("seconded_by") else None
            row["result_ok"] = _result_kind(m["result"]) == km["result"]
            if used_agenda and km.get("agenda_item"):
                row["heading_ok"] = any(_under_item(m.get("section", ""), item) for item in km["agenda_item"])
            if km.get("vote_contains"):
                row["vote_ok"] = any(v in (m["vote"] + " " + m["result"]).lower() for v in km["vote_contains"])
        motion_rows.append(row)
        if not row["optional"] or row["found"]:
            checks.append((f"Motion found: {km['name']}", row["found"], ""))
            for field, label in (("moved_ok", "mover"), ("seconded_ok", "seconder"), ("result_ok", "result"),
                                 ("vote_ok", "vote count"), ("heading_ok", "agenda heading")):
                if row.get(field) is not None:
                    checks.append((f"Motion {label}: {km['name']}", row[field], ""))
    used = set(paired.values())
    extra_motions = [m["text"] for i, m in enumerate(motions) if i not in used]

    key_actions = key.get("actions", [])
    action_pairs = _assign(key_actions, [a["task"] for a in actions])
    action_rows = []
    for k, ka in enumerate(key_actions):
        found = action_pairs.get(k)
        row = {"name": ka["name"], "found": found is not None}
        checks.append((f"Action found: {ka['name']}", row["found"], ""))
        if found is not None:
            row["owner_ok"] = _has_name(actions[found]["owner"], ka["owner"])
            checks.append((f"Action owner: {ka['name']}", row["owner_ok"], ""))
            if "confirm" in ka:
                row["confirm_ok"] = bool(actions[found].get("confirm")) == ka["confirm"]
                checks.append((f"Action marked to confirm: {ka['name']}" if ka["confirm"]
                               else f"Action not marked to confirm: {ka['name']}", row["confirm_ok"], ""))
        action_rows.append(row)
    used_actions = set(action_pairs.values())
    extra_actions = [a["task"] + (" [confirm action item]" if a.get("confirm") else "")
                     for i, a in enumerate(actions) if i not in used_actions]
    for idea in key.get("not_actions", []):
        # Ideas that were discussed but that nobody took on must not become action items.
        # Listed but marked [confirm action item] is acceptable: the secretary is asked to check it.
        listed = any(_matches(a["task"], idea["keywords"]) and not a.get("confirm") for a in actions)
        checks.append((f"Not an action item: {idea['name']}", not listed, ""))

    people = " | ".join(info.present + info.guests).lower()
    for name in key.get("present", []):
        checks.append((f"Present: {name}", name.lower() in " | ".join(info.present).lower(), ""))
    for name in key.get("present_or_guest", []):
        checks.append((f"Present or guest: {name}", name.lower() in people, ""))
    for name in key.get("regrets", []):
        checks.append((f"Regrets: {name}", name.lower() in " | ".join(info.regrets).lower(), ""))
    wrong_regrets = [r for r in info.regrets if not any(n.lower() in r.lower() for n in key.get("regrets", []))]
    checks.append(("No one wrongly listed in regrets", not wrong_regrets, ""))
    for field, label in (("chair", "Chair"), ("recorder", "Recording secretary")):
        if key.get(field):
            checks.append((label, key[field].lower() in getattr(info, field).lower(), ""))
    for field, label in (("called_to_order", "Call to order time"), ("adjourned", "Adjournment time")):
        if key.get(field):
            value = getattr(info, "called_to_order_time" if field == "called_to_order" else "adjourned_time")
            checks.append((label, key[field] in value.replace(".", ":"), ""))
    if key.get("date") and used_agenda:
        checks.append(("Meeting date", key["date"].lower() in info.date.lower(), ""))
    if key.get("quorum_contains"):
        checks.append(("Quorum recorded", any(q in info.quorum.lower() for q in key["quorum_contains"]), ""))
    for name in key.get("elected", []):
        checks.append((f"Election recorded: {name}", name.lower() in doc_text.lower(), ""))
    for label, words in key.get("doc_includes", []):
        # e.g. ["Conflict declared", ["Osei", "declared a conflict", "lease"]]: all words in one paragraph
        checks.append((label, any(all(w.lower() in para.lower() for w in words)
                                  for para in doc_text.split("\n")), ""))
    if key.get("in_camera_includes"):
        checks.append(("Separate in-camera document made", bool(ic_text), ""))
    for label, words in key.get("in_camera_includes", []):
        checks.append((label, any(all(w.lower() in para.lower() for w in words)
                                  for para in ic_text.split("\n")), ""))
    flagged = [h.lower() for h in data.get("sensitive_flagged", [])]
    for label, words in key.get("sensitive_expected", []):
        checks.append((label, any(w.lower() in h for h in flagged for w in words), ""))
    for word in key.get("sensitive_not_expected", []):
        checks.append((f"Not flagged as sensitive: {word}", not any(word.lower() in h for h in flagged), ""))
    if "max_motions" in key:
        checks.append((f"No more than {key['max_motions']} motions (no duplicates)",
                       len(motions) <= key["max_motions"], f"{len(motions)} found"))
    if "max_actions" in key:
        checks.append((f"No more than {key['max_actions']} action items (no invented ones)",
                       len(actions) <= key["max_actions"], f"{len(actions)} found"))
    headings = [h.lower() for h in data.get("sections", [])]
    for words in key.get("headings_include", []):
        checks.append((f"Heading for: {words[0]}", any(w in h for h in headings for w in words), ""))
    for word in key.get("headings_exclude", []):
        checks.append((f"No heading: {word}", not any(word in h for h in headings), ""))
    people_listed = [p.lower() for p in info.present]
    repeats = sorted({p for p in people_listed
                      if sum(1 for q in people_listed if p.split()[-1:] == q.split()[-1:]) > 1})
    if key.get("present"):
        checks.append(("No one listed twice in attendance", not repeats, ", ".join(repeats)))
    leaks = [s for s in key.get("must_not_appear", []) if s.lower() in doc_text.lower()]
    checks.append(("Nothing in the minutes that must not be there", not leaks, ", ".join(leaks)))

    passed = sum(1 for _, ok, _ in checks if ok)
    return {
        "passed": passed,
        "total": len(checks),
        "percent": round(100 * passed / max(1, len(checks))),
        "failed": [name + (f" ({note})" if note else "") for name, ok, note in checks if not ok],
        "motions": motion_rows,
        "actions": action_rows,
        "extra_motions": extra_motions,
        "extra_actions": extra_actions,
        "wrong_regrets": wrong_regrets,
    }


class _Info:
    """Lets score() read the saved dict with the same names as MeetingInfo."""

    def __init__(self, data: dict):
        self.chair, self.recorder, self.date = data["chair"], data["recorder"], data["date"]
        self.called_to_order_time, self.adjourned_time = data["called_to_order"], data["adjourned"]
        self.quorum = data["quorum"]
        self.present, self.regrets, self.guests = data["present"], data["regrets"], data["guests"]


def describe(minutes: Minutes) -> dict:
    """What the model extracted, for details.md (contains meeting content)."""
    info = minutes.info
    return {
        "chair": info.chair, "recorder": info.recorder, "date": info.date,
        "called_to_order": info.called_to_order_time, "adjourned": info.adjourned_time, "quorum": info.quorum,
        "present": info.present, "regrets": info.regrets, "guests": info.guests,
        "sections": [s.heading for s in minutes.sections],
        "sensitive_flagged": [s.heading for s in minutes.sections if s.check_sensitive],
        "motions": [{"section": s.heading, "text": m.text, "moved_by": m.moved_by, "seconded_by": m.seconded_by,
                     "result": m.result, "vote": m.vote_details} for s in minutes.sections for m in s.motions],
        "actions": [{"task": a.task, "owner": a.owner, "due": a.due, "confirm": a.confirm}
                    for a in minutes.all_action_items()],
    }


# ------------------------------------------------------------------ computer
def computer_info(engine: str, model: str) -> dict:
    return {"os": f"{platform.system()} {platform.release()}", "cpu": cpu_name(),
            "cores": os.cpu_count(), "ram_gb": ram_gb(), "engine": engine, "model": model}


def cpu_name() -> str:
    try:
        if platform.system() == "Windows":
            out = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  "(Get-CimInstance Win32_Processor).Name"],
                                 capture_output=True, text=True, timeout=15).stdout.strip()
            return out or platform.processor()
        if Path("/proc/cpuinfo").exists():
            for line in Path("/proc/cpuinfo").read_text().splitlines():
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
        if platform.system() == "Darwin":
            return subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"],
                                  capture_output=True, text=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return platform.processor() or "unknown"


def ram_gb() -> float | None:
    try:
        import psutil  # optional
        return round(psutil.virtual_memory().total / 2**30, 1)
    except ImportError:
        pass
    try:
        if platform.system() == "Windows":
            import ctypes

            class MemoryStatus(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
            status = MemoryStatus()
            status.dwLength = ctypes.sizeof(MemoryStatus)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
            return round(status.ullTotalPhys / 2**30, 1)
        if Path("/proc/meminfo").exists():
            kb = int(re.search(r"MemTotal:\s+(\d+)", Path("/proc/meminfo").read_text()).group(1))
            return round(kb / 2**20, 1)
    except (OSError, AttributeError, ValueError):
        pass
    return None


# ------------------------------------------------------------------- report
def fmt_time(seconds: float) -> str:
    seconds = int(seconds)
    return f"{seconds // 60}:{seconds % 60:02d}"


def write_reports(results: list[dict], computer: dict, out_dir: Path) -> None:
    lines = [f"# Baseline report: {computer['model']}", "",
             f"Run on {datetime.now():%Y-%m-%d %H:%M}. This report contains no meeting content.", "",
             "## Computer", ""]
    for k in ("os", "cpu", "cores", "ram_gb", "gpu_share", "engine", "model"):
        if computer.get(k) is not None:
            lines.append(f"- **{k}**: {computer[k]}")
    lines += ["", "## Runs", "",
              "| Meeting | Words | Time | Min per 1,000 words | Motions | Actions | Present | [to be confirmed] "
              "| [check figure] | Score |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        if "error" in r:
            lines.append(f"| {r['label']} | | | | | | | | | error: {r['error']} |")
            continue
        per_k = r["seconds"] / 60 / max(1, r["words"]) * 1000
        sc = f"{r['score']['passed']}/{r['score']['total']} ({r['score']['percent']}%)" if "score" in r else "no key"
        lines.append(f"| {r['label']} | {r['words']:,} | {fmt_time(r['seconds'])} | {per_k:.1f} | {r['motions']} | "
                     f"{r['actions']} | {r['present']} | {r['to_be_confirmed']} | {r.get('check_figure', '')} | {sc} |")
    keyed = [r for r in results if "score" in r]
    if keyed:
        lines += ["", "## What went wrong (made-up meetings with answer keys)", ""]
        for r in keyed:
            lines.append(f"### {r['label']}: {r['score']['percent']}%")
            failed = r["score"]["failed"]
            lines += [f"- {f}" for f in failed] or ["- Nothing: every check passed."]
            if r["score"]["extra_motions"]:
                lines.append(f"- {len(r['score']['extra_motions'])} motion(s) not in the answer key "
                             "(duplicates or possible inventions; see details.md)")
            if r["score"].get("extra_actions"):
                lines.append(f"- {len(r['score']['extra_actions'])} action item(s) not in the answer key "
                             "(extras, split-up or duplicate items; see details.md)")
            lines.append("")
    unkeyed = [r for r in results if "score" not in r]
    if unkeyed:
        lines += ["", "## Please check these by hand (meetings without answer keys)", "",
                  "Compare each generated minutes file with what really happened (or the approved minutes) and note:",
                  "", "- Attendance: anyone missing, or listed wrongly?",
                  "- Motions: any missed or invented? Movers, seconders and results right? Vote counts?",
                  "- Action items: missed, wrong person, wrong date?",
                  "- Anything stated that did not happen (invented)?",
                  "- Anything confidential (in camera) that should not be there?",
                  "- Were the headings sensible? Was anything filed under the wrong agenda item?", ""]
    (out_dir / "report.md").write_text("\n".join(lines), encoding="utf-8")

    detail = ["# Baseline details", "",
              "**This file contains meeting content. Keep it private if the transcripts are real.**", ""]
    for r in results:
        if "extracted" not in r:
            continue
        e = r["extracted"]
        detail += [f"## {r['label']}", "",
                   f"- Chair: {e['chair']} | Secretary: {e['recorder']} | Date: {e['date']}",
                   f"- Called to order: {e['called_to_order']} | Adjourned: {e['adjourned']} | Quorum: {e['quorum']}",
                   f"- Present: {', '.join(e['present'])}",
                   f"- Regrets: {', '.join(e['regrets'])} | Guests: {', '.join(e['guests'])}",
                   f"- Headings: {' / '.join(e['sections'])}", "", "Motions:"]
        for m in e["motions"]:
            detail.append(f"- [{m['section']}] {m['text']} | moved: {m['moved_by'] or '?'} | "
                          f"seconded: {m['seconded_by'] or '?'} | {m['result']} {m['vote']}")
        detail.append("\nActions:")
        detail += [f"- {a['task']} | {a['owner'] or '?'} | {a['due'] or ''}" for a in e["actions"]]
        if "score" in r:
            detail.append("\nAnswer key comparison:")
            for row in r["score"]["motions"]:
                marks = " ".join(f"{k.replace('_ok', '')}={'ok' if v else 'WRONG'}" for k, v in row.items()
                                 if k.endswith("_ok") and v is not None)
                detail.append(f"- Motion '{row['name']}': {'found' if row['found'] else 'MISSING'} {marks}"
                              + (" (optional)" if row["optional"] else ""))
            for row in r["score"]["actions"]:
                owner = "" if not row["found"] else (" owner=ok" if row.get("owner_ok") else " owner=WRONG")
                detail.append(f"- Action '{row['name']}': {'found' if row['found'] else 'MISSING'}{owner}")
            for text in r["score"]["extra_motions"]:
                detail.append(f"- Extra motion not in key: {text}")
            for text in r["score"].get("extra_actions", []):
                detail.append(f"- Extra action item not in key: {text}")
        detail.append("")
    (out_dir / "details.md").write_text("\n".join(detail), encoding="utf-8")
    (out_dir / "results.json").write_text(json.dumps({"computer": computer, "results": results}, indent=2),
                                          encoding="utf-8")


def rescore(folder: Path, results_dir: Path) -> int:
    saved = json.loads((results_dir / "results.json").read_text(encoding="utf-8"))
    keys = {m["name"]: m["key"] for m in find_meetings(folder) if m["key"]}
    for r in saved["results"]:
        if "extracted" in r and r["name"] in keys:
            doc_text = docx_text(results_dir / r["output"])
            r["score"] = score(r["extracted"], keys[r["name"]], doc_text, r["with_agenda"])
    write_reports(saved["results"], saved["computer"], results_dir)
    print(f"Re-scored. See {results_dir / 'report.md'}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", help="Folder of transcripts (with optional .agenda and .key.json files)")
    parser.add_argument("-o", "--output", help="Results folder (default: baseline_results/<date-time>)")
    parser.add_argument("--both", action="store_true", help="Also run each agenda meeting without its agenda")
    parser.add_argument("--engine", choices=("auto", "vulkan", "cpu"), default="auto",
                        help="Graphics card (vulkan), processor (cpu), or test both and use the faster (auto)")
    parser.add_argument("--model-file", help="The model file (default: the one the app downloaded)")
    parser.add_argument("--server-url", help="Use a llama-server you already started, instead of the built-in engine")
    parser.add_argument("--chunk-words", type=int, default=1800)
    parser.add_argument("--in-camera", choices=("normal", "brief", "motions"), default="brief")
    parser.add_argument("--in-camera-separate", action="store_true")
    parser.add_argument("--terms", default=None,
                        help="Names the transcript may misspell, separated by commas "
                             "(default: the NAMES section of terms.txt in the folder)")
    parser.add_argument("--no-attendees", action="store_true",
                        help="Ignore '<name>.attendees.txt' files (by default each sets that meeting's Who attended)")
    parser.add_argument("--rescore", metavar="RESULTS_FOLDER",
                        help="Re-score an earlier run against the answer keys in FOLDER, without running the model")
    args = parser.parse_args(argv)

    if args.rescore:
        return rescore(Path(args.folder), Path(args.rescore))

    folder = Path(args.folder)
    meetings = find_meetings(folder)
    if args.no_attendees:
        for meeting in meetings:
            meeting["attendees"] = []
    if not meetings:
        print(f"No transcripts found in {folder}. Supported: {', '.join(SUPPORTED_EXTENSIONS)}")
        return 1
    engine = None
    try:
        if args.server_url:
            client = LlamaServerClient(args.server_url)
            print(client.check())
            engine_label = "llama-server (started separately)"
        else:
            engine = start_engine_for_tools(args.engine, args.model_file)
            client = engine.client()
            engine_label = f"built-in engine ({engine.backend})"
    except EngineError as exc:
        print(f"Error: {exc}")
        return 1
    try:
        return _run_all(args, meetings, client, engine_label)
    finally:
        if engine is not None:
            engine.stop()


def _run_all(args, meetings, client, engine_label) -> int:
    out_dir = Path(args.output) if args.output else ROOT / "baseline_results" / f"{datetime.now():%Y-%m-%d_%H%M}"
    out_dir.mkdir(parents=True, exist_ok=True)
    terms = args.terms
    terms_file = Path(args.folder) / "terms.txt"
    if not terms_file.exists():
        terms_file.write_text(TERMS_TEMPLATE, encoding="utf-8")
        print(f"Created {terms_file}: open it to add names and acronyms the transcripts get wrong.")
    names, acronyms = read_terms_file(terms_file.read_text(encoding="utf-8"))
    if terms is None:
        terms = names
    settings = Settings(org_name="", chunk_words=args.chunk_words, terms=terms or "", acronyms=acronyms,
                        in_camera=args.in_camera, in_camera_separate=args.in_camera_separate)

    results = []
    for meeting in meetings:
        modes = [True, False] if (meeting["agenda"] and args.both) else [bool(meeting["agenda"])]
        for use_agenda in modes:
            try:
                results.append(run_one(client, meeting, use_agenda, out_dir, settings))
            except (EngineError, ValueError) as exc:
                results.append({"label": f"{meeting['name']} ({'agenda' if use_agenda else 'no agenda'})",
                                "error": str(exc)})
                print(f"  ERROR: {exc}")
            write_reports(results, computer_info(engine_label, f"file {Path(args.model_file).name}" if args.model_file
                                                  else "Qwen3 4B (Q4_K_M)"), out_dir)
    print(f"\nFinished. Results are in: {out_dir}")
    print("report.md has no meeting content and is safe to share; details.md does contain meeting content.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
