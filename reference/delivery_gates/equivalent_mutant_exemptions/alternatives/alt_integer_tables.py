import base64
import hashlib


def _half_up_hundredths(numerator, denominator):
    # integer arithmetic: floor(10000 * n / d + 1/2) without floats
    return (20000 * numerator + denominator) // (2 * denominator)


def _digest(b64):
    return hashlib.sha256(base64.b64decode(b64.encode("ascii"))).hexdigest()


def score(results, equivalents, file_bytes):
    known = {name: _digest(content) for name, content in file_bytes.items()}
    exempt_by_file = {}
    expired = []
    for item in equivalents:
        wanted = item["file_sha256"].lower()
        if known.get(item["file"]) == wanted:
            exempt_by_file.setdefault(item["file"], []).append(item["mutant"])
        elif item["file"] + "#" + item["mutant"] not in expired:
            expired.append(item["file"] + "#" + item["mutant"])
    min_text = repr(results["min_gated_pct"])
    whole, _, frac = min_text.partition(".")
    scale = 10 ** len(frac)
    min_scaled = int(whole + frac) if frac else int(whole) * 1
    out_files = {}
    for name, mutants in results["files"].items():
        ran = [m for m in mutants if m["status"] in ("killed", "survived", "timeout")]
        k = len([m for m in ran if m["status"] != "survived"])
        n = len(ran)
        survivors = {m["id"] for m in ran if m["status"] == "survived"}
        e = len(survivors.intersection(exempt_by_file.get(name, [])))
        d = n - e
        raw = None if n == 0 else _half_up_hundredths(k, n) / 100
        gated = None if d == 0 else _half_up_hundredths(k, d) / 100
        ok = d != 0 and 100 * k * scale >= min_scaled * d
        out_files[name] = {"killed": k, "total": n, "equivalent": e, "raw_pct": raw,
                           "gated_pct": gated, "passed": ok}
    missing = [p for p in results["required"] if p not in out_files]
    failing = [p for p in results["required"] if p in out_files and not out_files[p]["passed"]]
    return {"files": out_files, "expired": sorted(expired), "passed": not missing and not failing}
