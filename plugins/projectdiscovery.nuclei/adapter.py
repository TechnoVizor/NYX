"""Nuclei -> NYX events: every template hit becomes a finding.

Templates are baked into the image at a pinned version; nothing is downloaded at run time.
Checks that could not run are reported as log events marked coverage=incomplete: a run that skipped templates
must not look like a clean pass. Other warnings are kept as plain log events.
OAST ({{interactsh-url}}) goes to the stack's own interactsh server when the runner names one (NYX_OAST_SERVER):
templates run and match on what the target answers, but callbacks from targets outside the stack cannot arrive.
"""

import os
import re
import socket
import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit

from nyx_plugin import CONFIG, INPUT, TARGETS, emit, log, progress, run_tool

# Never configurable: checks that can hurt a target, run code, or call out of scope.
HARD_TAGS = ("dos", "fuzz", "fuzzing", "intrusive", "brute-force", "bruteforce")
HARD_TYPES = ("headless", "code", "javascript")
SEVERITIES = ("info", "low", "medium", "high", "critical")


# One batch runs as len(SHARDS) parallel runs (plugin.yaml limits.shards), each with a slice of the templates: one
# nuclei process spends most of its time waiting on answers, not on CPU or its rate limit. The last shard runs
# everything the others do not, so a template directory added upstream is never left out. Sizes in v10.5.0
# (templates): cves 4354; panels 1581 + technologies 1157 + osint 1078; misconfiguration 986 + vulnerabilities 962
# + exposures 711; the rest (default-logins, takeovers, ssl, network, dns, cloud...) ~2300.
SHARDS = (
    ("http/cves/",),
    ("http/exposed-panels/", "http/technologies/", "http/osint/"),
    ("http/misconfiguration/", "http/vulnerabilities/", "http/exposures/"),
    (),  # the rest
)


# Errors on one host:port before nuclei gives up on it. Its default, 30, is a total that never resets: a live server
# that times out on 0.2% of a long run's ~14k requests got dropped with every check not yet run, even at 18 req/s.
# A dead host still reaches 150 within a couple of minutes (25 requests in flight, 10 s timeout).
MAX_HOST_ERRORS = 150


def templates(shard: dict | None) -> list[str]:
    if not shard:
        return ["-t", "/templates"]
    if shard.get("of") != len(SHARDS) or not 0 <= shard.get("index", -1) < len(SHARDS):
        raise SystemExit(f"Shard {shard} does not match this adapter's {len(SHARDS)} shards (plugin.yaml).")
    if mine := SHARDS[shard["index"]]:
        return [a for d in mine for a in ("-t", f"/templates/{d}")]
    return ["-t", "/templates", *(a for s in SHARDS for d in s for a in ("-et", f"/templates/{d}"))]


def command(
    config: dict, rate_limit: int, oast: str | None = None, shard: dict | None = None, keep_hosts: bool = False
) -> list[str]:
    tags = dict.fromkeys([*HARD_TAGS, *config.get("exclude_tags", [])])
    severity = config.get("severity", ["low", "medium", "high", "critical"])
    interactsh = ["-iserver", oast] if oast else ["-no-interactsh"]
    errors = ["-nmhe"] if keep_hosts else ["-mhe", str(MAX_HOST_ERRORS)]
    # Not -silent: it also hides the warnings that say templates were skipped. The banner goes to stderr.
    return [
        "nuclei", "-jsonl", "-nc", "-duc", *interactsh, *templates(shard), "-ud", "/templates",
        "-rl", str(rate_limit), "-severity", ",".join(severity), "-etags", ",".join(tags),
        "-exclude-type", ",".join(HARD_TYPES), *errors,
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
# nothing to check (seen on the lab testbed and a real VPS).
UNRESPONSIVE = re.compile(r'Skipped (\S+) from target list as found unresponsive(?:.*?cause="([^"]+)")?')
CLOSED = "port closed or filtered"


def problems(stderr: str, ours: set[str] | None = None) -> tuple[list[str], list[str]]:
    """(lost coverage, other warnings) from nuclei's stderr, once each; per-template OAST failures as one count.

    ours: the run's own host:ports. Another port is one a template tries itself (5814...): where it times out
    rather than refusing, nuclei names no "port closed" cause, and still nothing the scan was asked to check is lost.
    """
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
        if cause == CLOSED or (ours is not None and host not in ours):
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


def scan(cmd: list[str], urls: list[str], services: list[str]) -> str:
    """Run nuclei on urls, emit its findings, return its stderr."""
    said: list[str] = []
    for rec in run_tool(cmd, stdin="\n".join(urls) + "\n", on_stderr=lambda text: said.append(text)):
        source = rec.get("url") or rec.get("host") or urls[0]
        # A hit belongs to its web service, the asset the finding is linked to: the url target it falls under (httpx
        # names a service with its path, https://h/app), else, for an endpoint directory alone in its batch, the origin.
        target = max((u for u in services if source.startswith(u)), key=len, default=None) or origin(source)
        emit("finding", finding(rec), target={"type": "url", "value": target})
    return "\n".join(said)


def host_port(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.hostname}:{parts.port or {'http': 80, 'https': 443}.get(parts.scheme, 443)}"


def dropped(stderr: str) -> set[str]:
    """host:port nuclei gave up on because it stopped answering (a closed template port is not that)."""
    return {m[1] for line in stderr.splitlines() if (m := UNRESPONSIVE.search(line)) and m[2] != CLOSED}


# A dropped host usually answers again a moment later: a small VPS under ~600 req/s, or, more often, a live one
# nuclei 3.11.1 dropped "permanently" after a burst of timeouts from one template (CVE-2021-43798 sends 50 raw
# requests at once) at 46 errors, long before -mhe. Its targets get one more pass at half the rate, with no host
# dropping (-nmhe), if the host takes a connection; only a host that does not is lost.
# ponytail: a host that dies during the retry waits out every template, up to the run's timeout (TIMED_OUT).
RETRY_PAUSE = 15
SLOWER = 2


def answers(host_port: str) -> bool:
    host, _, port = host_port.rpartition(":")
    try:
        socket.create_connection((host, int(port)), timeout=10).close()
        return True
    except OSError:
        return False


def main() -> None:
    urls = [t["value"] for t in TARGETS]
    services = [t["value"] for t in TARGETS if t["type"] != "endpoint"]
    oast = os.environ.get("NYX_OAST_SERVER")
    rate, shard = INPUT.get("rate_limit", 10), INPUT.get("shard")
    cmd = command(CONFIG, rate, oast, shard)
    progress(0)
    if oast:  # a known limit of this setup, recorded with the run; not lost coverage
        emit("log", {"level": "info", "message": OAST_INTERNAL, "oast_external_callbacks": False})
    stderr = scan(cmd, urls, services)
    ours = {host_port(u) for u in urls}
    if (gone := dropped(stderr) & ours) and not os.environ.get("NYX_FIXTURE"):
        time.sleep(RETRY_PAUSE)
    alive = {h for h in gone if answers(h)}
    if again := [u for u in urls if host_port(u) in alive]:
        retried = {host_port(u) for u in again}
        slow = max(1, rate // SLOWER)
        log(f"{', '.join(sorted(retried))} stopped answering: checking again at {slow} requests/s", "warning")
        # The second pass's word on those hosts replaces the first's: only a host dropped again is lost.
        kept = [x for x in stderr.splitlines() if not ((m := UNRESPONSIVE.search(x)) and m[1] in retried)]
        stderr = "\n".join(kept) + "\n" + scan(command(CONFIG, slow, oast, shard, keep_hosts=True), again, services)
    if oast_unavailable(cmd, stderr) and (skipped := oast_skipped(cmd)):
        why = "the OAST server could not be reached" if oast else "no OAST server is configured"
        lost(f"{len(skipped)} templates need OAST (interactsh) and were skipped: {why}, e.g. {', '.join(skipped[:3])}")
    lost_lines, other = problems(stderr, ours)
    for message in lost_lines:
        lost(message)
    for message in other:
        log(message, "warning")
    progress(100)


if __name__ == "__main__":
    main()
