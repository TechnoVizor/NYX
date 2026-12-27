"""Ground-truth check: a Balanced scan of the lab testbed must find everything in lab/ground-truth.json.

Runs against a live stack (stdlib only, no repo imports):
    docker compose --profile lab up -d testbed        # plus the stack itself, with its oast service
    python lab/ground_truth.py --api http://127.0.0.1:8000
Exit 0: the scan is COMPLETED and every expected finding is there. Exit 1: something is missing, or the scan was
not a clean pass (PARTIAL: coverage lost, e.g. no OAST server). The first account on an empty stack becomes admin.
"""

import argparse
import http.cookiejar
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

TRUTH = Path(__file__).with_name("ground-truth.json")
TERMINAL = ("COMPLETED", "PARTIAL", "FAILED", "CANCELLED")


class Api:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self.http = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def __call__(self, method: str, path: str, body=None):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        with self.http.open(req, timeout=30) as r:
            return json.loads(r.read() or b"null")

    def ok(self, method: str, path: str, body=None) -> bool:
        try:
            self(method, path, body)
            return True
        except urllib.error.HTTPError:
            return False


def missing(expected: list[dict], findings: list[dict]) -> list[dict]:
    """Expected entries no finding matches: same plugin and template, matched_at ending with the expected path."""
    return [
        e
        for e in expected
        if not any(
            f["plugin_id"] == e["plugin_id"]
            and f["template_id"] == e["template_id"]
            and (f["matched_at"] or "").endswith(e["matched_at"])
            for f in findings
        )
    ]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--email", default="ground-truth@nyx-lab.test")
    ap.add_argument("--password", default="ground-truth-lab-only")
    ap.add_argument("--timeout", type=int, default=3600, help="seconds to wait for the scan")
    ap.add_argument("--truth", type=Path, default=TRUTH, help="another target's ground truth, same format")
    args = ap.parse_args()
    truth = json.loads(args.truth.read_text(encoding="utf-8"))
    api = Api(args.api)

    who = {"email": args.email, "password": args.password}
    if not api.ok("POST", "/api/v1/auth/login", who) and not api.ok("POST", "/api/v1/auth/signup", who):
        sys.exit("Cannot sign in: on a stack that already has accounts, pass an admin's --email and --password.")
    scope = truth["scope"]
    if not any(s["value"] == scope for s in api("GET", "/api/v1/scope")):
        note = truth.get("authorization", "NYX lab testbed, local only")
        api("POST", "/api/v1/scope", {"kind": "domain", "value": scope, "active_allowed": True, "authorization": note})
    profile = next(p for p in api("GET", "/api/v1/profiles") if p["name"] == truth["profile"])
    if not profile["available"]:
        sys.exit(f"{truth['profile']} cannot run, plugins without an image: {profile['unavailable']}")

    started = time.monotonic()
    scan = api("POST", "/api/v1/scans", {"target": truth["target"], "profile_id": profile["id"]})
    print(f"scan {scan['id']} started", flush=True)
    while scan["status"] not in TERMINAL:
        if time.monotonic() - started > args.timeout:
            sys.exit(f"scan {scan['id']} still {scan['status']} after {args.timeout} s")
        time.sleep(10)
        scan = api("GET", f"/api/v1/scans/{scan['id']}")
    took = time.monotonic() - started

    findings, after = [], 0
    while True:
        page = api("GET", f"/api/v1/findings?scan_id={scan['id']}&severity=info,low,medium,high,critical&after={after}")
        findings += page["items"]
        after += len(page["items"])
        if not page["items"] or after >= page["total"]:
            break

    lost = missing(truth["expect"], findings)
    print(f"status {scan['status']} in {took:.0f} s; {len(findings)} findings")
    if scan["error"]:
        print(f"  {scan['error']}")
    for e in truth["expect"]:
        print(f"  {'MISSED' if e in lost else 'found '}  {e['id']:<22} {e['template_id']} at {e['matched_at']}")
    if scan["status"] != "COMPLETED":
        runs = api("GET", f"/api/v1/scans/{scan['id']}/runs")
        said = (f"{r['plugin_id']}: {w}" for r in runs if r["coverage_incomplete"] for w in r["warnings"])
        for line in dict.fromkeys(said):
            print(f"  lost: {line}")
    found = len(truth["expect"]) - len(lost)
    clean = scan["status"] == "COMPLETED"
    print(f"ground truth: {found}/{len(truth['expect'])}" + ("" if clean else ", not COMPLETED"))
    return 0 if not lost and clean else 1


if __name__ == "__main__":
    sys.exit(main())
