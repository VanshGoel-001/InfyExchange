"""Offered-vs-consumed API diff (repo-root-relative; run from anywhere).

Surfaces routes the backend OFFERS but the SPA never CONSUMES (dead backend
features) and calls the SPA makes that the backend does not OFFER (broken
calls). A call is a method plus a path: `DELETE /users/me` is broken even when
`GET /users/me` exists.

    python scripts/security/openapi_diff.py            # report; prefers a server on :8000, else imports the app
    python scripts/security/openapi_diff.py --strict   # CI: this commit's backend (never a server); exit 1 on a broken call
    python scripts/security/openapi_diff.py --live https://<api-host>
                                                       # probe a deployed API for every call; exit 1 if any is missing

`--live` exists because production serves no /openapi.json: the frontend and the
API deploy separately, so a release can be live on one and not the other. Each
call is sent once without a token and, for writes, with an empty JSON body, so
it is refused by authentication or validation before any handler runs; only
public reads run. A route is missing when the answer is FastAPI's bare
`{"detail":"Not Found"}` 404, a 405, or a 422 about a path parameter (the
request fell through to a neighbouring route such as `/listings/{listing_id}`).

An 'offer-without-consumer' row is exactly the class of bug prose docs miss
(e.g. the contact-reveal endpoint).
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BACKEND = os.path.join(ROOT, "backend")
API_BASE = "http://127.0.0.1:8000"
API_JS = os.path.join(ROOT, "src", "services", "api.js")

# Ops/health endpoints the SPA is not expected to call.
EXPECTED_OPS = {"/", "/health"}

# A path as written in api.js: literal segments and simple ${id} parameters. Anything after it
# (a ?query, or a ${query ? ...} expression that builds one) is not part of the route.
PROBE_ID = "2147483647"

PATH_LITERAL = re.compile(r"\s*[`'\"](/(?:[A-Za-z0-9_\-/]|\$\{[A-Za-z_.]+\})*)")


def load_spec(offline):
    if not offline:
        try:
            with urllib.request.urlopen(f"{API_BASE}/openapi.json", timeout=3) as r:
                return json.load(r)
        except Exception:
            pass
    # config.py reads env_file=".env" relative to CWD, so import from backend/.
    os.chdir(BACKEND)
    sys.path.insert(0, BACKEND)  # engine creation is lazy; no DB connection needed
    from app.main import app  # noqa: E402
    return app.openapi()


def sig(path):
    path = path.split("?")[0]
    if path.startswith("/api"):
        path = path[len("/api"):]
    # JS template params ${id} and OpenAPI params {id} both become wildcard *.
    path = re.sub(r"\$\{[^}]*\}", "*", path)
    path = re.sub(r"\{[^}]*\}", "*", path)
    return "/" + path.strip("/")


def frontend_calls():
    """Every (METHOD, path signature) the `api` object in api.js sends, from each call's own arguments."""
    with open(API_JS, encoding="utf-8") as handle:
        text = handle.read()
    body = text[text.index("export const api = {"):]
    calls = set()
    for match in re.finditer(r"\b(requestAll|request)\(", body):
        depth, end = 0, None
        for i in range(match.end() - 1, len(body)):
            if body[i] == "(":
                depth += 1
            elif body[i] == ")":
                depth -= 1
                if depth == 0:
                    end = i
                    break
        args = body[match.end():end]
        literal = PATH_LITERAL.match(args)
        if not literal:
            # A call this parser cannot read would silently escape the check: refuse instead.
            sys.exit(f"openapi_diff: cannot read the path of a call in api.js: {match.group(0)}{args[:80]}")
        method = re.search(r"\bmethod:\s*['\"]([A-Z]+)['\"]", args)
        calls.add(("GET" if match.group(1) == "requestAll" or not method else method.group(1), sig(literal.group(1))))
    return calls


def offered_ops(spec):
    return {(m.upper(), sig(p)) for p, item in spec.get("paths", {}).items() for m in item if m != "parameters"}


def probe(base, method, path):
    # The largest id a route accepts (backend/app/utils/ids.py): 0 would now be refused as a path value, which reads
    # as "fell through" below, and a real record is very unlikely to have it.
    url = base.rstrip("/") + "/api" + path.replace("*", PROBE_ID)
    data = b"{}" if method in ("POST", "PUT", "PATCH") else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    # Cloud Run occasionally drops a connection (seen while traffic moved revisions): retry once, then report status 0.
    reason = None
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:  # nosec B310 - URL is the API base given on the command line
                return r.status, r.read(300).decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read(300).decode("utf-8", "replace")
        except OSError as e:  # URLError, RemoteDisconnected, resets and timeouts are all OSError; HTTPError is caught above
            reason = getattr(e, "reason", e)
            if attempt == 1:
                time.sleep(2)
    return 0, f"unreachable: {reason}"


def check_live(base, calls, send=probe):
    """`send(base, method, path) -> (status, body)`; the tests pass one that talks to the app in-process."""
    missing = []
    for method, path in sorted(calls, key=lambda c: (c[1], c[0])):
        status, body = send(base, method, path)
        # A 422 about a path parameter means the request fell through to another route that has one
        # (e.g. /listings/facets answered by /listings/{listing_id}), so this route itself is missing.
        fell_through = status == 422 and ("path ->" in body or '"loc":["path"' in body.replace(" ", ""))
        absent = status == 405 or fell_through or (status == 404 and body.replace(" ", "") == '{"detail":"NotFound"}')
        # Status 0: still unreachable after the retry. Not verified, so it fails the check rather than passing it.
        absent = absent or status == 0
        print(f"  {'UNREACHABLE' if status == 0 else 'MISSING' if absent else 'ok':11} {status} {method} {path}")
        if absent:
            missing.append(f"{method} {path}")
    print(f"\n{len(missing)} of {len(calls)} frontend calls are not served by {base}.")
    return missing


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--strict", action="store_true", help="use this commit's backend and exit 1 on a broken call")
    parser.add_argument("--live", metavar="URL", help="probe a deployed API (origin, without /api) and exit 1 on a missing route")
    args = parser.parse_args()

    calls = frontend_calls()
    if args.live:
        sys.exit(1 if check_live(args.live, calls) else 0)

    spec = load_spec(offline=args.strict)
    offered = offered_ops(spec)
    unconsumed = sorted(f"{m} {p}" for m, p in offered - calls if p not in EXPECTED_OPS)
    unoffered = sorted(f"{m} {p}" for m, p in calls - offered)

    print(f"Backend offers {len(offered)} operations; SPA makes {len(calls)} distinct calls.\n")
    print("OFFERED but never consumed (dead backend features):")
    print("\n".join(f"  - {u}" for u in unconsumed) or "  (none)")
    print("\nCONSUMED but not offered (broken frontend calls):")
    print("\n".join(f"  - {u}" for u in unoffered) or "  (none)")
    if args.strict and unoffered:
        sys.exit(1)


if __name__ == "__main__":
    main()
