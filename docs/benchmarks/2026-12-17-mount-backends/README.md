# Mount backend comparison (2026-12-17)

Three ways to keep `~/GoogleDrive` alive without the 2026-12-16 eight-hour hang, measured against a real Google Drive
test folder (since deleted). Each run started from an empty rclone cache, used the service's own rclone flags, and ran
outside the live DrivePinner mounts.

- **A2**: FUSE-T SMB; when the server hangs, start a new one on the same port so the kernel's smbfs mount reconnects.
- **A1**: `rclone serve nfs` on a fixed port with a disk handle cache (`--nfs-cache-type disk`), mounted once by the
  kernel NFS client (`vers=3,tcp,locallocks,hard`); when it hangs, restart only the server process.
- **A3**: FUSE-T SMB as today + shorter rclone timeouts (`--timeout 10s --contimeout 5s --low-level-retries 1`)
  + HangGuard (kill server, force-unmount, mount again).

Method (`run.sh` → `bench.py`, scores by `report.py`): every touch of the mount runs in a child process with a timeout.
Files are synthetic but valid (docx/xlsx zips, png with CRCs, pdf). "Online-only" files were never read before.
"Offline" files were read fully first. Saves copy each app's write pattern: Office (`~$` lock file, temp file,
rename over the original), Preview (rewrite in place) and PDF (incremental append). A save counts only when the
change is read back and later found on Drive. The network stall is a CONNECT proxy (`proxy_stall.py`) that stops moving
bytes for 60 s while an uncached 200 MB file is read, as on 2026-12-16. "Recovery" kills the server process.

Caveats: a synthetic workload, not Word/Excel/Preview themselves. One run per approach. A2's stall run read a file
that was missing (the mount still hung while listing). A1/A3 stall and recovery come from a second run
(`results/*s.json`) after the first one turned out not to stall (the proxy watched the wrong file and the cache was
warm).

### Dosya bazında (açma = tüm dosyayı okuyup doğrulama, kaydetme = uygulamanın kayıt yöntemiyle)

| Dosya | Durum | A2 açma | A2 kaydetme | A1 açma | A1 kaydetme | A3 açma | A3 kaydetme |
|---|---|---|---|---|---|---|---|
| belge.pdf | online-only | 2.37 sn | 0.04 sn | 1.41 sn | 0.09 sn | 2.88 sn | 0.09 sn |
| rapor.docx | online-only | 1.65 sn | 3.78 sn | 1.05 sn | 0.08 sn | 1.78 sn | 1.90 sn |
| resim.png | online-only | 1.65 sn | 0.07 sn | 1.10 sn | 0.09 sn | 2.07 sn | 0.09 sn |
| tablo.xlsx | online-only | 1.01 sn | 6.60 sn | 1.45 sn | 0.08 sn | 0.98 sn | 1.29 sn |
| belge.pdf | offline | 0.06 sn | 0.04 sn | 0.04 sn | 0.04 sn | 0.05 sn | 0.04 sn |
| rapor.docx | offline | 0.04 sn | 3.65 sn | 0.04 sn | 0.09 sn | 0.05 sn | 2.04 sn |
| resim.png | offline | 0.05 sn | 0.05 sn | 0.04 sn | 0.11 sn | 0.06 sn | 0.07 sn |
| tablo.xlsx | offline | 0.04 sn | 6.71 sn | 0.04 sn | 0.08 sn | 0.05 sn | 1.21 sn |

### Klasör kopyalama (Mac → mount yazma, Drive'a yükleme, mount → Mac okuma; hiç indirilmemiş)

| Klasör | A2 | A1 | A3 |
|---|---|---|---|
| 1 × 200 MB | yaz 3.90 sn, yükle 42.6 sn, oku 5.57 sn, birebir | yaz 5.09 sn, yükle 47.0 sn, oku 3.80 sn, birebir | yaz 3.59 sn, yükle 40.7 sn, oku 4.76 sn, birebir |
| 400 küçük dosya | yaz 46.57 sn, yükle 430.5 sn, oku 277.29 sn, birebir | yaz 15.49 sn, yükle 321.9 sn, oku 268.34 sn, birebir | yaz 18.61 sn, yükle 152.3 sn, oku 265.38 sn, birebir |

### Puanlar (0–10)

| Ölçüt | 2) FUSE-T SMB, aynı portta sunucu değişimi | 1) rclone NFS sunucusu + çekirdek NFS mount | 3) FUSE-T SMB + kısa zaman aşımı + HangGuard |
|---|---|---|---|
| Açma, online-only | 9.3 | 9.7 | 9.0 |
| Açma, offline | 10.0 | 10.0 | 10.0 |
| Kaydetme (Office/Preview/PDF) | 6.9 | 10.0 | 9.2 |
| Büyük klasör kopyalama | 10.0 | 10.0 | 10.0 |
| Çok küçük dosya kopyalama | 6.7 | 9.5 | 9.2 |
| Ağ donunca mount yanıt veriyor mu | 0.0 | 0.0 | 0.0 |
| Sunucu çökünce kurtarma | 0.0 | 10.0 | 3.0 |
| **Toplam (ortalama)** | **6.1** | **8.5** | **7.2** |

### Kopma ve kurtarma ayrıntısı

- **2) FUSE-T SMB, aynı portta sunucu değişimi**: ağ donukken `ls` 0/12, indirilmiş dosya okuma 0/12 (en uzun 15.01 / 15.01 sn); sunucu çökünce geri gelme: GELMEDİ; izleme: ? örnek, >2 sn ?, >10 sn takılma ?, mount düştü ?
- **1) rclone NFS sunucusu + çekirdek NFS mount**: ağ donukken `ls` 0/12, indirilmiş dosya okuma 0/12 (en uzun 15.02 / 15.02 sn); sunucu çökünce geri gelme: 9.6 sn, mount kimliği AYNI; izleme: 76 örnek, >2 sn 1, >10 sn takılma 69, mount düştü 0
- **3) FUSE-T SMB + kısa zaman aşımı + HangGuard**: ağ donukken `ls` 0/12, indirilmiş dosya okuma 0/12 (en uzun 15.01 / 15.02 sn); sunucu çökünce geri gelme: 180+ sn, mount söküp yeniden bağlayarak, mount kimliği DEĞİŞTİ (905970041 2 → 905970042 2); izleme: 15 örnek, >2 sn 0, >10 sn takılma 3, mount düştü 3
