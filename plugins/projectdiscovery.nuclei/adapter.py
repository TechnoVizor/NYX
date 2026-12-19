"""Nuclei -> NYX events: every template hit becomes a finding.

Templates are baked into the image at a pinned version; nothing is downloaded at run time.
Checks that could not run are reported as log events marked coverage=incomplete: a run that skipped templates
must not look like a clean pass. Other warnings are kept as plain log events.
OAST ({{interactsh-url}}) goes to the stack's own interactsh server when the runner names one (NYX_OAST_SERVER):
templates run and match on what the target answers, but callbacks from targets outside the stack cannot arrive.
"""

import os
import re
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

from nyx_plugin import CONFIG, INPUT, TARGETS, emit, log, progress, run_tool

# Never configurable: checks that can hurt a target, run code, or call out of scope.
HARD_TAGS = ("dos", "fuzz", "fuzzing", "intrusive", "brute-force", "bruteforce")
HARD_TYPES = ("headless", "code", "javascript")
SEVERITIES = ("info", "low", "medium", "high", "critical")


def command(config: dict, rate_limit: int, oast: str | None = None) -> list[str]:
    tags = dict.fromkeys([*HARD_TAGS, *config.get("exclude_tags", [])])
    severity = config.get("severity", ["low", "medium", "high", "critical"])
    interactsh = ["-iserver", oast] if oast else ["-no-interactsh"]
    # Not -silent: it also hides the warnings that say templates were skipped. The banner goes to stderr.
    return [
        "nuclei", "-jsonl", "-nc", "-duc", *interactsh, "-t", "/templates", "-ud", "/templates",
        "-rl", str(rate_limit), "-severity", ",".join(severity), "-etags", ",".join(tags),
        "-exclude-type", ",".join(HARD_TYPES),
    ]  # fmt: skip


def template_list(cmd: list[str]) -> list[str]:
    """The same filters, but list the templates nuclei would load instead of running them."""
    return [c for c in cmd if c != "-jsonl"] + ["-tl"]


# -tl lists these too, but a URL scan never runs them: DAST and file templates need their own flags, and -tl does
# not apply -exclude-type (code, javascript, headless). Measured on v3.11.1: what is left matches "Templates loaded".
NOT_RUN = ("dast/", "file/", "code/", "javascript/", "headless/")


def needs_oast(paths: list[str], root: Path = Path("/templates")) -> list[str]:
    """The templates that call {{interactsh-url}}: nuclei skips them whole when there is no OAST client."""
    out = []
    for p in paths:
        if p.startswith(NOT_RUN):
            continue
        try:
            if "{{interactsh-url}}" in (root / p).read_text(encoding="utf-8", errors="replace"):
                out.append(p)
        except OSError:
            continue
    return out


NOISE = ("nuclei-ignore",)  # the image has no ignore file and needs none
OAST_CAUSE = "interactsh client not initialized"
# A warning loses coverage only when it says checks or targets were dropped; the rest (unsigned or deprecated
# templates, cloud upload) are kept, but must not make every scan PARTIAL (A2). Errors and fatals always count.
LOSS = re.compile(
    r"interactsh|runtime error|syntax error|unresponsive|could not (load|parse|execute|run|create)|skipp|no templates",
    re.IGNORECASE,
)


# A host that keeps timing out is dropped from the scan: every template not yet run skips it. nuclei 3.11.1 says so
# at INF level (WRN in some versions) and still ends with "Scan completed", so this is read whatever the level.
# A closed port is not that: some templates try their own port (4040, 9091...), and where nothing listens there is
# nothing to check (seen on the lab testbed and target.example).
UNRESPONSIVE = re.compile(r'Skipped (\S+) from target list as found unresponsive(?:.*?cause="([^"]+)")?')
CLOSED = "port closed or filtered"


def problems(stderr: str) -> tuple[list[str], list[str]]:
    """(lost coverage, other warnings) from nuclei's stderr, once each; per-template OAST failures as one count."""
    out, oast, gone = {}, 0, {}
    for line in stderr.splitlines():
        line = line.strip()
        if m := UNRESPONSIVE.search(line):
            host = m[1]
            gone[host] = gone.get(host) or m[2]
            out.setdefault(f"unresponsive {host}")
            continue
        if not re.match(r"\[(WRN|ERR|FTL)\]", line) or any(n in line for n in NOISE):
            continue
        if OAST_CAUSE in line:
            oast += 1
            line = OAST_CAUSE  # one entry in order of first appearance, its count filled in below
        out.setdefault(line[:500])
    for host, cause in gone.items():
        if cause == CLOSED:
            del out[f"unresponsive {host}"]
            continue
        why = f" ({cause})" if cause else ""
        out[f"unresponsive {host}"] = f"{host} stopped answering{why}: nuclei skipped the rest of its checks there"
    oast_line = f"{oast} template requests did not run: {OAST_CAUSE}"
    said = [oast_line if k == OAST_CAUSE else v or k for k, v in out.items()]
    lost = [k for k in said if not k.startswith("[WRN]") or LOSS.search(k)]
    return lost[:50], [k for k in said if k not in lost][:50]


OAST_UP = "Using Interactsh Server"


def oast_unavailable(cmd: list[str], stderr: str) -> bool:
    """No OAST server, or one nuclei could not register to: then it skips OAST templates without a word (v3.11.1)."""
    return "-no-interactsh" in cmd or OAST_UP not in stderr


def oast_skipped(cmd: list[str]) -> list[str]:
    if os.environ.get("NYX_FIXTURE"):
        return []
    listed = subprocess.run(template_list(cmd), capture_output=True, text=True, timeout=300).stdout
    return needs_oast([line.strip() for line in listed.splitlines() if line.strip().endswith(".yaml")])


def lost(message: str) -> None:
    emit("log", {"level": "warning", "message": message, "coverage": "incomplete"})


OAST_INTERNAL = (
    "OAST runs on this stack's own interactsh server: templates with {{interactsh-url}} run and match on the "
    "target's answer, but out-of-band callbacks from targets outside this stack cannot arrive."
)


def strings(value) -> list[str]:
    return [str(v) for v in (value if isinstance(value, list) else [value] if value else [])]


def finding(rec: dict) -> dict:
    info = rec.get("info") or {}
    cls = info.get("classification") or {}
    severity = str(info.get("severity", "")).lower()
    data = {
        "template_id": rec.get("template-id"),
        "title": info.get("name") or rec.get("template-id") or "Nuclei finding",
        "severity": severity if severity in SEVERITIES else "info",
        "matched_at": rec.get("matched-at") or rec.get("host"),
        "description": info.get("description"),
        "references": strings(info.get("reference")),
        "cve": strings(cls.get("cve-id")),
        "cwe": strings(cls.get("cwe-id")),
        "extracted": strings(rec.get("extracted-results")),
        "curl": rec.get("curl-command"),
        "matcher": rec.get("matcher-name"),
    }
    return {k: v if isinstance(v, list) else str(v) for k, v in data.items() if v}


def origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def main() -> None:
    urls = [t["value"] for t in TARGETS]
    services = [t["value"] for t in TARGETS if t["type"] != "endpoint"]
    oast = os.environ.get("NYX_OAST_SERVER")
    cmd = command(CONFIG, INPUT.get("rate_limit", 10), oast)
    progress(0)
    if oast:  # a known limit of this setup, recorded with the run; not lost coverage
        emit("log", {"level": "info", "message": OAST_INTERNAL, "oast_external_callbacks": False})
    said: list[str] = []
    for rec in run_tool(cmd, stdin="\n".join(urls) + "\n", on_stderr=lambda text: said.append(text)):
        source = rec.get("url") or rec.get("host") or urls[0]
        # A hit belongs to its web service, the asset the finding is linked to: the url target it falls under (httpx
        # names a service with its path, https://h/app), else, for an endpoint directory alone in its batch, the origin.
        target = max((u for u in services if source.startswith(u)), key=len, default=None) or origin(source)
        emit("finding", finding(rec), target={"type": "url", "value": target})
    stderr = "\n".join(said)
    if oast_unavailable(cmd, stderr) and (skipped := oast_skipped(cmd)):
        why = "the OAST server could not be reached" if oast else "no OAST server is configured"
        lost(f"{len(skipped)} templates need OAST (interactsh) and were skipped: {why}, e.g. {', '.join(skipped[:3])}")
    lost_lines, other = problems(stderr)
    for message in lost_lines:
        lost(message)
    for message in other:
        log(message, "warning")
    progress(100)


if __name__ == "__main__":
    main()
