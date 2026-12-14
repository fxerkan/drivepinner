# Sorun giderme

## Sorunlar sayfası {#issues-page}

**Sorunlar**, rclone ve DrivePinner hatalarını sade bir dille toplar; tekrarlanan bir hata, sayısıyla birlikte tek
satırda gruplanır. rclone mesajlarındaki uzun web adresleri sunucuya ve yolun başına kısaltılır. Bir hatadaki dosya
yolları, dosyaya Gezgin'de giden bağlantılardır (dosya artık yoksa bir aramaya).

Menü çubuğu simgesini yalnızca **Dikkat gerektirenler** altındaki sorunlar kırmızı yapar ve bildirim gönderir: süresi
dolan oturum, dolu depolama ya da bir saattir buluta ulaşamayan bir değişiklik. Diğerleri **DrivePinner ilgileniyor**
altında listelenir ve otomatik yeniden denenir. Dosyası sonradan aktarılan ya da bir gündür yinelenmeyen sorun
*Kendiliğinden çözülenler*e geçer. Her hatada uyarılmak için **Ayarlar › Beni ne zaman uyar** seçeneğini değiştirin.

Her sorunda **Yok say** (yeniden olana kadar gizlenir), **Benzerlerini yok say** (bu tür mesajlar hep bir kenara
konur; **Yok saymayı bırak** bunu geri alır), **Dosyayı aç** (Gezgin) ve **Finder'da göster** bulunur. Sorun olmayan
mesajlar — örneğin *source file is being updated*: dosya yüklenirken değişti ve DrivePinner, değişmesi durunca onu
yeniden yükler — ve yok saydıklarınız, daraltılmış *Kendiliğinden çözülenler* altında toplanır.

![Sorunlar](img/issues.png)

**Listeyi temizle** mevcut hataları gizler; yenileri yine görünür.

## Bir sürücü çevrimdışı ya da hata gösteriyor {#a-drive-is-offline-or-shows-an-error}

**Sürücüler**'i açın. Sorunlu her sürücünün durumunu, nedenini ve kayıtlardaki son hataları gösteren bir **sağlık**
bölümü ve sürücüyü yeniden bağlayan bir **Tekrar dene** düğmesi vardır.

![Sürücüler](img/drives.png)

| Gördüğünüz | Genellikle anlamı | Ne yapmalı |
|---|---|---|
| *Çevrimdışı — indirilmiş dosyalar gösteriliyor* | Sağlayıcıyla bağlantı yok | Bekleyin: bağlantı geri gelince bulut klasörü kendiliğinden döner. |
| *Bağlanıyor — … istekleri sınırlıyor. … sn sonra tekrar denenecek* | Sağlayıcı bir süreliğine istekleri sınırlıyor (Google: rclone'un ortak istemci kimliği, `403 rateLimitExceeded`) | Hiçbir şey: DrivePinner giderek uzayan aralarla (en fazla 5 dakika) tekrar dener ve sürücü kendiliğinden çevrimiçi olur. Google Drive'da **Sürücüler › Kendi istemci kimliğimi kullan** ortak sınırı ortadan kaldırır ([nasıl](add-drive.md#3-check-what-access-is-requested)). |
| *… depolama alanınız dolu* | Sağlayıcının kotası doldu | Yer açın ya da planı yükseltin, sonra **Tekrar dene**. |
| *token expired*, *invalid_grant* | Oturum iptal edildi ya da süresi doldu | Sürücüyü kaldırıp **Sürücü ekle** ile yeniden ekleyin (dosyalarınıza dokunulmaz). |
| *FUSE-T unavailable, using rclone NFS* | FUSE-T kurulu değil ya da yüklenmedi | FUSE-T'yi fuse-t.org'dan kurun ve DrivePinner'ı yeniden başlatın. |
| *file name is disallowed* | Sağlayıcı `desktop.ini` ya da `.DS_Store` gibi adları reddediyor | Dosyayı yeniden adlandırın ya da silin; o zamana kadar bu Mac'te kalır. |
| Finder bir sürücü için genel bir sunucu simgesi gösteriyor | macOS'te ağ birimleri için özel simge yok | Beklenen durum: DrivePinner bunun yerine sürücü klasörlerini sağlayıcı rozetiyle işaretler (bkz. [Offline dosyalar › Finder'daki rozetler](offline.md#badges-in-finder)). |

## Sürümler ve kayıtlar {#versions-and-logs}

> [!TIP]
> **Ayarlar › Hakkında**, DrivePinner, rclone, FUSE-T, macOS ve Python sürümlerini gösterir; **Ayarlar › Sistem**
> kayıtların nerede olduğunu (`~/Library/Logs/DrivePinner`) gösterir. Bir sorun bildirirken ikisini de ekleyin.

![Ayarlar](img/settings.png)
