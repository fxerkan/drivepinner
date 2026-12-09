# Docker / Linux / CasaOS

DrivePinner Linux'ta bir konteyner içinde de çalışır: her sürücü tek bir ana makine dizini altında bir klasör olur
(CasaOS'ta `/DATA/DrivePinner/<sürücü>`); Mac'tekiyle aynı sabitleme, offline garantisi, web arayüzü, sürücü ekleme
sihirbazı ve eşitleme işleri sunulur. İmajlar: Docker Hub'da `fxerkan/drivepinner`, `linux/arm64` (Raspberry Pi 4/5,
Pi 5'in 16K sayfalı çekirdeğiyle de) ve `linux/amd64`.

## Hızlı başlangıç (Docker Compose) {#quick-start-docker-compose}

```yaml
services:
  drivepinner:
    image: fxerkan/drivepinner:latest
    container_name: drivepinner
    restart: unless-stopped
    stop_grace_period: 60s            # durdurulunca sürücüler ayrılır
    devices: [/dev/fuse]
    cap_add: [SYS_ADMIN]
    security_opt: [apparmor:unconfined]
    ports: ["5590:5590"]              # yalnızca web arayüzü
    environment:
      TZ: Europe/Istanbul
      # DRIVEPINNER_USER: admin           # isteğe bağlı: web arayüzü hesabını önceden oluşturur
      # DRIVEPINNER_PASSWORD: change-me   #   (yoksa ilk ziyarette oluşturmanız istenir)
    volumes:
      - ./config:/config              # rclone/rclone.conf + drivepinner/ (sürücüler, sabitlemeler, ayarlar, kayıtlar)
      - ./cache:/cache                # offline kopyalar (rclone VFS önbelleği)
      - type: bind
        source: /srv/drivepinner      # her sürücü bir klasör olarak, ana makinede görünür
        target: /drives
        bind: { propagation: rshared, create_host_path: true }
```

```sh
docker compose up -d
```

`http://<sunucu>:5590/` adresini açın. İlk ziyarette **DrivePinner hesabınızı oluşturun** ekranı görünür: bir
kullanıcı adı ve parola (en az 8 karakter) seçin. Bundan sonra her tarayıcı bununla oturum açar. Ardından **Sürücü
ekle**. CasaOS bilgilerini içeren tam dosya [`docker/compose.yaml`](../docker/compose.yaml)'dır.

<p><img src="img/docker-account-setup.png" width="300" alt="DrivePinner hesabınızı oluşturun"></p>

## CasaOS {#casaos}

`docker/compose.yaml` dosyasını `/var/lib/casaos/apps/drivepinner/docker-compose.yml` konumuna kopyalayıp başlatın:

```sh
sudo docker compose -p drivepinner -f /var/lib/casaos/apps/drivepinner/docker-compose.yml up -d
```

Uygulama ardından CasaOS panosunda görünür (başlık, simge ve port 5590 `x-casaos` bloğundan gelir). Dosya ayrıca
CasaOS › App Store › Custom Install › Import ekranına yapıştırılabilir. Veriler
`/DATA/AppData/drivepinner/{config,cache}` içinde, sürücüler `/DATA/DrivePinner` içinde durur.

## Başka bir cihazdan sağlayıcıda (Google Drive, OneDrive, Dropbox…) oturum açma {#signing-in-to-a-provider-google-drive-onedrive-dropbox-from-another-device}

Sürücü ekleme sihirbazı, telefon dahil her tarayıcıdan çalışır. DrivePinner oturum açtığınız cihazda olmadığı için
sağlayıcı sonunda tarayıcınızı `http://127.0.0.1:53682/?state=…&code=…` (Google) ya da `http://localhost:53682/?…`
(diğerlerinin çoğu) adresine geri gönderir ve bu sayfa **"Bu siteye ulaşılamıyor"** gösterir. Bu beklenen bir
durumdur; sihirbaz da başlamadan önce bunu söyler ve o sayfanın bir resmini gösterir:

<p><img src="img/docker-signin-steps.png" width="320" alt="Beklenen hata sayfasıyla oturum açma adımları"></p>

1. **… ile oturum aç**'a dokunun, oturum açın ve onaylayın. Sağlayıcı yeni bir sekmede açılır.
2. Hata sayfası görünür. Adresini kopyalayın:
   - iPhone / iPad (Safari): adres çubuğuna dokunun, adresin tamamı seçilsin diye bir kez daha dokunun, sonra
     **Kopyala**.
   - Android (Chrome): adres çubuğuna dokunun, sonra adresin yanındaki **Kopyala** simgesine.
   - Bilgisayar: adres çubuğuna tıklayın, Ctrl+C (Mac'te ⌘C).
3. DrivePinner sekmesine dönüp adresi kutuya yapıştırın (ya da tarayıcı sayfaların panoyu okumasına izin
   veriyorsa, yani HTTPS üzerinden, görünen **Adresi yapıştır**'a dokunun). Yapıştırmak oturum açmayı
   kendiliğinden tamamlar; sihirbaz ilerlemeyi gösterir ve sonraki adıma geçer.

> [!TIP]
> Adresin tamamı, `http://` olmadan adres, yalnızca `?` sonrasındaki kısım ya da yalnızca kod — hepsi çalışır.
> Daha eski bir denemenin adresini yapıştırırsanız sihirbaz bunu söyler ve **Oturum açmayı yeniden başlat**'ı
> önerir. Sunucu, konteynerin içindeki rclone'a yalnızca sorgu dizesini iletir (yapıştırılan ana makine ne olursa
> olsun her zaman `127.0.0.1:53682` adresine); 53682 portunu yayınlamanız gerekmez.

Neden kopyalamadan oturum açılmıyor? rclone'un yerleşik uygulama kayıtları yalnızca bu loopback adresine
yönlendirmeye izin verir (Google, kod kopyalamaya dayalı "out-of-band" akışını 2022'de kaldırdı ve rclone'da cihaz
kodu ile oturum açma yok); bu yüzden yapıştırma adımı, rclone'un varsayılan istemci kimlikleriyle çalışan yoldur.
Alternatifler: tarayıcısı olan bir bilgisayarda `rclone authorize "drive"` çalıştırıp token'ı konteynerdeki
`rclone config`'e yapıştırın ya da mevcut bir `rclone.conf` dosyasını `config/rclone/` içine koyup remote'larını
sihirbazla veya `docker exec drivepinner drivepinner add-drive <remote:> [name]` ile ekleyin.

Google Drive istemcisi: yeni Google sürücüleri, yapılandırılmışsa DrivePinner'ın yerleşik Google uygulamasını ya da
`DRIVEPINNER_GOOGLE_CLIENT_ID` ve `DRIVEPINNER_GOOGLE_CLIENT_SECRET` ortam değişkenleriyle ayarlanan istemciyi kullanır
(bkz. [DrivePinner'ın Google uygulaması](add-drive.md#drivepinners-google-app)).

## Mac sürümünden farkları {#what-is-different-from-the-mac-version}

| | Mac | Docker / Linux |
|---|---|---|
| Bağlama | FUSE-T (yedek olarak NFS) | çekirdek FUSE (`rclone mount`, `allow_other`, dosyalar 0644) |
| Sürücüler klasörü | `~/DrivePinner` | konteynerde `/drives`, ana makineye `:rshared` olarak bağlı |
| Web arayüzü | `127.0.0.1:5590`, isteğe bağlı yerel ağ erişimi (hesap ya da QR bağlantısı) | `0.0.0.0:5590`, her zaman hesap girişinin arkasında |
| RC parolası | Anahtar Zinciri | `/config/drivepinner/.rc-password` (0600), her başlatmada yenilenir |
| Arka plan işleri | launchd ajanları | `core/supervisor.py` (servis + web, kuyruk 2 sn'de bir, günlük iş, eşitleme işleri 5 dk'da bir) |
| Finder menüsü, rozetler, menü çubuğu, küçük resimler | var | yok ("Finder'da göster" ve küçük resimler gizlenir) |
| WebDAV paylaşım parolaları | Anahtar Zinciri | `/config/drivepinner/serve-passwords.json` (0600); paylaşım portlarını kendiniz yayınlayın |

## Hesap ve oturum açma {#account-and-sign-in}

- **İlk ziyaret**: "DrivePinner hesabınızı oluşturun" (kullanıcı adı, iki kez parola, en az 8 karakter). Ya da
  hesabı compose dosyasında `DRIVEPINNER_USER` + `DRIVEPINNER_PASSWORD` ile önceden tanımlayın (yalnızca hiç hesap
  yokken kullanılır; isterseniz sonra parolayı dosyadan silin, hesap kalır).
- Parola, PBKDF2-HMAC-SHA256 (310 000 tur, rastgele salt) olarak `/config/drivepinner/account.json` (0600) içinde
  saklanır. Oturumlar sunucu tarafındadır (`sessions.json`, 0600, her oturum kimliğinin yalnızca hash'i); tarayıcı
  rastgele bir oturum kimliğini 30 gün boyunca HttpOnly, SameSite=Lax bir çerezde tutar.
- **Ayarlar › Hesap**: parolayı değiştirme (diğer tüm cihazlarda oturumu kapatır) ve **Oturumu kapat** (kenar
  çubuğunda ve telefonda **Diğer** menüsünde de var).
- Bir adresten dakikada beş başarısız oturum açma denemesinden sonra bir dakika beklenir; mesaj, kullanıcı adının mı
  parolanın mı yanlış olduğunu asla söylemez.
- **Parolayı unuttum / sıfırlama**: `docker exec drivepinner drivepinner reset-account` (ya da
  `/DATA/AppData/drivepinner/config/drivepinner/account.json` ve `sessions.json` dosyalarını silin). Bir sonraki
  ziyarette kurulum sayfası yeniden görünür. Sürücülere ve ayarlara dokunulmaz.
- Konteynerin içinden gelen istekler (sağlık kontrolü, `docker exec`) oturum açma gerektirmez. Dışarıdan gelen her
  şey, hangi ana makine adı ya da ters vekil sunucu kullanılırsa kullanılsın, gerektirir; POST istekleri ayrıca
  sayfanın CSRF token'ını ve aynı kaynaklı bir `Origin` başlığını gerektirir.
- `X-Forwarded-Proto: https` ayarlayan bir HTTPS ters vekil sunucunun arkasında çerez `Secure` olarak işaretlenir.

### Kurtarma token'ı (isteğe bağlı, betikler için de) {#recovery-token-optional-also-for-scripts}

Bir erişim token'ı, kurtarma ya da API yöntemi olarak hâlâ çalışır: `DRIVEPINNER_TOKEN` ya da bir kez
`/config/drivepinner/web-token` (0600) içine üretilen rastgele bir token (yenilemek için silip yeniden başlatın). Bu
tarayıcıda oturum açmak için `http://<sunucu>:5590/?t=<token>` adresini açın ya da betiklerden `X-DP-Lan` başlığı
olarak gönderin. Token'ı okuyabilen herkes web arayüzünü kullanabilir: config klasörünü gizli tutun.

## Güvenlik notları {#security-notes}

- Konteyner **root** olarak, `CAP_SYS_ADMIN`, `/dev/fuse` ve kısıtlanmamış bir AppArmor profiliyle çalışır: ana
  makinenin ve diğer konteynerlerin görebildiği FUSE bağlamaları bunu gerektirir. Yalnızca 5590 portu yayınlanır;
  rclone'un RC API'si ve arayüzü konteynerin içinde 127.0.0.1'de dinler ve dönüşümlü RC parolasıyla korunur.
- `rclone.conf` sağlayıcı token'larınızı tutar. Yalnızca `/config` biriminde bulunur, asla imajda değil.
- `/DATA/DrivePinner` ana makinenin her kullanıcısı tarafından okunabilir (0644 dosyalar): ana makine paylaşılıyorsa
  onu gizli bir yere koyun.

## Durdurma {#stopping}

> [!WARNING]
> `docker stop` / `docker compose down`, yöneticinin (supervisor) her sürücüyü ayırmasına izin verir (servise en
> fazla 50 sn verilir; ardından `/drives` altında kalan bağlamalar tembel olarak ayrılır), böylece ana makinede
> bayat bağlamalar kalmaz. `stop_grace_period: 60s` kullanın (Docker'ın varsayılanı olan 10 sn, yavaş bir
> bağlantıda bunu yarıda kesebilir).

## Offline testi {#offline-test}

Offline garantisi testi, imajın içinde bir test klasörüne karşı, kendi yalıtılmış örneği ve "ağ" rolünü üstlenen
yerel bir vekil sunucuyla çalışır:

```sh
docker exec drivepinner /app/tests/offline_e2e.sh "gdrive:Some Test Folder" a.txt sub/b.bin
docker exec -e E2E_WRITE=1 -e E2E_PROVIDER=dropbox drivepinner /app/tests/offline_e2e.sh dropbox:test a.txt
```

## Derleme {#building}

```sh
docker buildx build --platform linux/arm64,linux/amd64 -f docker/Dockerfile -t fxerkan/drivepinner:$(cat VERSION) --push .
```

`main`e yapılan ve imajın içeriğini değiştiren her merge, `fxerkan/drivepinner:<VERSION>` ve `:latest` imajlarını
otomatik olarak derleyip yayımlar (`.github/workflows/docker.yml`); yukarıdaki komut elle derleme içindir.

Dockerfile, resmî rclone ikili dosyasını (sabitlenmiş sürüm, SHA256'sı rclone'un yayımladığı `SHA256SUMS` ile
doğrulanır), `fuse3`, `tini` ve Python 3'ü `debian:trixie-slim` üzerine kurar.
