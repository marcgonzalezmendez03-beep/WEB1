import json
import sys
import urllib.request

paths = ("/api/health", "/api/competitions", "/api/sync/status", "/api/matches/import/status")
def fetch(base, path):
    with urllib.request.urlopen(base.rstrip("/") + path, timeout=90) as response:
        return json.load(response)
def check(base):
    results = {}
    for path in paths:
        try:
            data = fetch(base, path)
            assert isinstance(data, dict)
            if path == "/api/health":
                assert data.get("status") == "ok"
            if path == "/api/competitions":
                assert isinstance(data.get("competitions"), list)
                assert {c["id"] for c in data["competitions"]} >= {"afj", "vpg", "bronze"}
                print([(c["id"], len(c["matches"]), len(c["standings"]), c["status"]) for c in data["competitions"]])
            results[path] = data
            print(base, path, "OK")
        except Exception as exc:
            print(base, path, "FAIL", exc)
    return results
if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python verify_northflank.py https://YOUR-NORTHFLANK-HOST")
    old = check("https://los-intocables.onrender.com")
    new = check(sys.argv[1])
    if len(old) != len(paths) or len(new) != len(paths):
        sys.exit(1)
    previous = {c["id"]: c for c in old["/api/competitions"]["competitions"]}
    for c in new["/api/competitions"]["competitions"]:
        if c["id"] in previous:
            for field in ("matches", "standings"):
                if c[field] != previous[c["id"]][field]:
                    print("DIFFERENCE", c["id"], field, "review before cutover")
                    sys.exit(2)
    print("Competition snapshots match; verify admin, roster and Twitch separately.")
