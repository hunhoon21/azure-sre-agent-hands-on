#!/usr/bin/env python3
"""
Deterministic Stop Validation Hook for Azure SRE Agent.

Reads candidate assistant response text from stdin (either raw markdown or JSON
with {"final_output": "..."} / {"response": "..."}), verifies mandatory report elements:
  1) Quantitative evidence (numbers/units/metrics)
  2) Distinction between live observed data and estimates (실측 vs 추정)
  3) Actionable CLI or SQL command (az / CREATE INDEX / SELECT)

Outputs JSON to stdout:
  {"ok": true}
  or
  {"ok": false, "reason": "..."}
"""

from __future__ import annotations

import json
import re
import sys

if hasattr(sys.stdin, "reconfigure"):
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EVIDENCE_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|초|s|ms|건|행|vCPU|vCore|GiB|USD|\$)", re.IGNORECASE)
DATA_SPLIT_RE = re.compile(r"(실측|추정|관측|미조회|0건|권한 없음|G[1-5])")
ACTION_RE = re.compile(r"(az\s+(?:vm|mysql|monitor|bicep)|CREATE\s+INDEX|SHOW\s+INDEX|EXPLAIN\s+SELECT)", re.IGNORECASE)


def validate_response(text: str) -> dict[str, object]:
    missing: list[str] = []
    if not EVIDENCE_RE.search(text):
        missing.append("근거 수치(CPU %, 지연 시간, 건수 등)")
    if not DATA_SPLIT_RE.search(text):
        missing.append("실측/추정/미조회(또는 G1~G5) 구분 표기")
    if not ACTION_RE.search(text):
        missing.append("실행 가능한 CLI(az ...) 또는 SQL(CREATE INDEX 등) 명령")

    if missing:
        return {
            "ok": False,
            "reason": "필수 보고 항목 누락: " + ", ".join(missing),
        }
    return {"ok": True}


def extract_text(raw: str) -> str:
    stripped = raw.strip()
    if stripped.startswith("{"):
        try:
            obj = json.loads(stripped)
            if isinstance(obj, dict):
                for key in ("final_output", "response", "text", "output", "content"):
                    val = obj.get(key)
                    if isinstance(val, str):
                        return val
        except json.JSONDecodeError:
            pass
    return raw


def main() -> None:
    raw = sys.stdin.read()
    result = validate_response(extract_text(raw))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
