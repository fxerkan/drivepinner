"""report.py -> markdown comparison of results/*.json"""
import json, os, sys
B = os.path.dirname(os.path.abspath(__file__))
NAMES = {"A2": "2) FUSE-T SMB, aynı portta sunucu değişimi", "A1": "1) rclone NFS sunucusu + çekirdek NFS mount", "A3": "3) FUSE-T SMB + kısa zaman aşımı + HangGuard"}
RS = {k: json.load(open(f"{B}/results/{k}.json")) for k in ("A2", "A1", "A3") if os.path.exists(f"{B}/results/{k}.json")}
lin = lambda v, good, bad: 0.0 if v is None else max(0.0, min(10.0, 10 * (bad - v) / (bad - good)))
def t(x): return "TAKILDI" if x[0] is None else ("HATA" if not x[0] else f"{x[1]:.2f} sn")
out = ["### Dosya bazında (açma = tüm dosyayı okuyup doğrulama, kaydetme = uygulamanın kayıt yöntemiyle)\n",
       "| Dosya | Durum | " + " | ".join(f"{k} açma | {k} kaydetme" for k in RS) + " |", "|---|---|" + "---|---|" * len(RS)]
for i, f in enumerate(next(iter(RS.values()))["files"]):
    out.append(f"| {f['file']} | {'online-only' if f['state']=='online' else 'offline'} | " +
               " | ".join(f"{t(r['files'][i]['open'])} | {t(r['files'][i]['save'])}{'' if r['files'][i]['check'] else ' ✗'}" for r in RS.values()) + " |")
out += ["\n### Klasör kopyalama (Mac → mount yazma, Drive'a yükleme, mount → Mac okuma; hiç indirilmemiş)\n",
        "| Klasör | " + " | ".join(RS) + " |", "|---|" + "---|" * len(RS)]
for j, name in enumerate(("big", "small")):
    cells = []
    for r in RS.values():
        c = r["copies"][j]
        cells.append(f"yaz {t(c['write'])}, yükle {c['upload'] if c['upload'] is not None else '?'} sn, oku {t(c['read'])}, {'birebir' if c['identical'] else 'FARKLI'}")
    out.append(f"| {'1 × 200 MB' if name=='big' else '400 küçük dosya'} | " + " | ".join(cells) + " |")
out += ["\n### Puanlar (0–10)\n", "| Ölçüt | " + " | ".join(NAMES[k] for k in RS) + " |", "|---|" + "---|" * len(RS)]
rows = {}
for k, r in RS.items():
    fl = r["files"]
    def avg(state, key):
        v = [f[key][1] if f[key][0] else None for f in fl if f["state"] == state]
        return None if None in v else sum(v) / len(v)
    def fails(state): return sum(1 for f in fl if f["state"] == state and not (f["open"][0] and f["save"][0] and f["check"]))
    s = {}
    s["Açma, online-only"] = lin(avg("online", "open"), 1, 10) * (1 - fails("online") / 4)
    s["Açma, offline"] = lin(avg("offline", "open"), 0.1, 3) * (1 - fails("offline") / 4)
    sv = [f["save"][1] for f in fl if f["save"][0]]
    s["Kaydetme (Office/Preview/PDF)"] = lin(sum(sv) / len(sv), 0.2, 8) * (len(sv) / len(fl))
    cp = r["copies"]
    s["Büyük klasör kopyalama"] = 10 if all(c["identical"] and c["write"][0] for c in cp[:1]) else 0
    sm = cp[1]
    s["Çok küçük dosya kopyalama"] = 0 if not (sm["identical"] and sm["write"][0]) else lin(sm["write"][1], 10, 120)
    st = r.get("stall", {})
    s["Ağ donunca mount yanıt veriyor mu"] = 10 * (st.get("ls_ok", 0) + st.get("read_ok", 0)) / (2 * max(1, st.get("probes", 1)))
    rs = r.get("restart", {})
    same = r.get("identity", {}).get("mount_before") and r["identity"].get("mount_before") == r["identity"].get("mount_after")
    s["Sunucu çökünce kurtarma"] = (3 if rs.get("save_after", [0])[0] else 0) if not rs.get("back_after") else (10 if same and r.get("monitor", {}).get("unmounted", 1) == 0 else 5)
    for n, v in s.items(): rows.setdefault(n, {})[k] = v
for n, d in rows.items(): out.append(f"| {n} | " + " | ".join(f"{d[k]:.1f}" for k in RS) + " |")
out.append("| **Toplam (ortalama)** | " + " | ".join(f"**{sum(rows[n][k] for n in rows) / len(rows):.1f}**" for k in RS) + " |")
out += ["\n### Kopma ve kurtarma ayrıntısı\n"]
for k, r in RS.items():
    st, rs, idn, mon = r.get("stall", {}), r.get("restart", {}), r.get("identity", {}), r.get("monitor", {})
    out.append(f"- **{NAMES[k]}**: ağ donukken `ls` {st.get('ls_ok')}/{st.get('probes')}, indirilmiş dosya okuma {st.get('read_ok')}/{st.get('probes')} "
               f"(en uzun {st.get('max_ls')} / {st.get('max_read')} sn); sunucu çökünce geri gelme: {str(rs.get('back_after')) + ' sn' if rs.get('back_after') else ('180+ sn, mount söküp yeniden bağlayarak' if rs.get('save_after', [0])[0] else 'GELMEDİ')}"
               f"{'' if not rs.get('identity_skip') and not idn.get('mount_before') else ', mount kimliği ' + ('AYNI' if idn.get('mount_before') == idn.get('mount_after') else 'DEĞİŞTİ (' + str(idn.get('mount_before')) + ' → ' + str(idn.get('mount_after')) + ')')}; "
               f"izleme: {mon.get('samples', '?')} örnek, >2 sn {mon.get('slow2', '?')}, >10 sn takılma {mon.get('hang10', '?')}, mount düştü {mon.get('unmounted', '?')}")
print("\n".join(out))
