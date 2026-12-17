"""report_real.py result.json [remote.txt] -> markdown tables"""
import json, sys
R = json.load(open(sys.argv[1])); P = R["phases"]
def avg(rows, k): v = [r[k] for r in rows if r.get("ok") and r.get(k) is not None]; return round(sum(v) / len(v), 2) if v else "-"
def okc(rows, k="ok"): return f"{sum(1 for r in rows if r.get(k))}/{len(rows)}"
print("| Aşama | Bağlantı türü | st_dev (kimlik) | Kısayol + yer imi | Önbellekli: açılan / ort. s / inen MB | Önbelleksiz: açılan / ort. s / inen MB | Kaydetme (çevrim içi/dışı) |")
print("|---|---|---|---|---|---|---|")
for name, p in P.items():
    a = p.get("aliases", {}); al = f"{sum(1 for v in a.values() if v == 'OK')}/{len(a)}"
    c, u, e = p.get("cached", []), p.get("uncached", []), p.get("edits", [])
    cs = f"{okc(c)} / {avg(c, 's')} / {round(sum(r['downMB'] for r in c), 2)}" if c else "-"
    us = f"{okc(u)} / {avg(u, 's')} / {round(sum(r['downMB'] for r in u), 2)}" if u else "-"
    es = (f"{okc([r for r in e if 'online' in r['file']], 'check')} ({avg([dict(r, ok=r['save_ok']) for r in e if 'online' in r['file']], 'save_s')} s) / "
          f"{okc([r for r in e if 'offline' in r['file']], 'check')} ({avg([dict(r, ok=r['save_ok']) for r in e if 'offline' in r['file']], 'save_s')} s)") if e else "-"
    print(f"| {name} | {p['after']['type']} · {p['after']['mount'].split(' on ')[0]} | {p['after']['dev'].split()[0]} | {al} | {cs} | {us} | {es} |")
print()
print("Before:", P["1 main start"].get("before"))
for name, p in P.items():
    print(f"- **{name}**:", {k: v for k, v in p.items() if k not in ("cached", "uncached", "edits", "aliases", "after", "before")})
print("\nGuard:"); [print(" ", g) for g in R.get("guard", [])]
print("\nDownloaded through the proxy in total:", R.get("down_total_MB"), "MB; run", R.get("total_s"), "s")
print("\nPer file:")
for name, p in P.items():
    for r in p.get("uncached", []) + p.get("cached", []):
        print(f"  {name[:1]} {'U' if r in p.get('uncached', []) else 'C'} {r['file'].rsplit('.', 1)[1]:4} {r['MB']} MB  open {r['s']} s  down {r['downMB']} MB  {r['err'][:60]}")
    for r in p.get("edits", []):
        print(f"  {name[:1]} E {r['file']:12} save {r['save_s']} s  ok {r['check']}  {str(r['err'])[:80]}")
