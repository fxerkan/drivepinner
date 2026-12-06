# Sürücü ekleme

DrivePinner bulut hesaplarını sizin yerinize bağlar: sağlayıcının kendi sitesinde oturum açar, bir iki soruyu
yanıtlarsınız ve sürücü bir klasör olarak görünür. Terminal yok, rclone komutu yok.

## 1. Sihirbazı başlatın {#1-start-the-wizard}

**Sürücü ekle**'ye tıklayın — kenar çubuğunun üstünde, Genel Bakış'ta ya da Sürücüler sayfasında.

## 2. Bir hizmet seçin {#2-pick-a-service}

![Bir hizmet seçin](img/add-drive-1-provider.png)

| Hizmet | Nasıl bağlanırsınız |
|---|---|
| Google Drive, OneDrive, Dropbox, Box, pCloud | Sağlayıcının sitesinde (tarayıcıda) oturum açarak |
| iCloud Drive | Apple Kimliği + parola, ardından Apple'ın iki adımlı doğrulama kodu |
| S3 (AWS, Cloudflare R2, Wasabi, MinIO, …) | Erişim anahtarı + gizli anahtar |
| WebDAV (Nextcloud, ownCloud, …), SFTP | Sunucu adresi + oturum bilgileri |
| Diğer hizmet | rclone'un desteklediği 50'den fazla hizmetten herhangi biri; DrivePinner gereken alanları gösterir |

**Bu Mac'te zaten kurulu**, daha önce rclone ile yaptığınız ama henüz DrivePinner sürücüsü olmayan bağlantıları
listeler; birini seçmek doğrudan 6. adıma geçer.

## 3. İstenen erişimi kontrol edin {#3-check-what-access-is-requested}

![Erişim](img/add-drive-2-access.png)

Her sağlayıcı sayfası DrivePinner'ın ne istediğini ve nedenini açıklar. Oturum bilgileri bu Mac'te, rclone'un
yapılandırma dosyasında (`~/.config/rclone/rclone.conf`) kalır; DrivePinner bunları başka hiçbir yere göndermez,
hiçbir zaman göstermez ve hiçbir kayda yazmaz.

Google Drive ve OneDrive için **hangi hesabın** kullanılacağını da seçebilirsiniz:

- **Hesap e-postası (isteğe bağlı)**, oturum açma sayfasında hesabı önceden doldurur.
- **Başka bir hesap kullan** (varsayılan olarak açık), tarayıcınızda zaten açık olan hesabı sessizce kullanmak
  yerine sağlayıcının hangi hesabı kullanacağınızı sormasını sağlar.

Google Drive'da bu sayfada iki seçenek daha vardır:

- **Bu bir Ortak Drive (ekip sürücüsü)** — *Drive'ım* için kapalı bırakın. Açıksa Ortak Drive'ı oturum açtıktan sonra
  seçersiniz.
- **Kendi Google istemci kimliğimi kullan.** [DrivePinner'ın Google uygulaması](#drivepinners-google-app)
  yapılandırılmışsa yeni Google sürücüleri onu otomatik kullanır ve bu seçenek gerekmez (kendi istemci kimliğiniz yine
  de onun yerine geçer). İkisi de yoksa DrivePinner rclone'un ortak Google istemci kimliğiyle oturum açar. Aynı anda pek çok kişi onu kullandığı için Google onu sık sık
  yavaşlatır (*hız sınırı*) ve rclone onu 2026 içinde kullanımdan kaldırıyor. Kendi istemci kimliğiniz ücretsizdir ve
  yaklaşık beş dakika sürer:
  1. [Google Cloud Console](https://console.cloud.google.com/projectcreate)'u açıp bir proje oluşturun (ad önemli
     değil).
  2. **APIs & Services › Library**: **Google Drive API**'yi etkinleştirin.
  3. **OAuth consent screen**: **External**'ı seçin, uygulama adını ve e-postanızı girin, kendi Google hesabınızı
     **Test users** altına ekleyin (ya da uygulamayı yayımlayın).
  4. **Credentials › Create credentials › OAuth client ID**, uygulama türü **Desktop app**.
  5. **Client ID** ve **Client secret** değerlerini iki alana yapıştırıp devam edin.

  Oturum açarken Google *Google bu uygulamayı doğrulamadı* der — **Devam**'ı seçin, uygulama sizin. Uygulama
  *Testing* aşamasındayken Google 7 gün sonra yeniden oturum açmanızı ister; uygulamayı yayımlamak (*In production*)
  bunu önler. Ayrıntılar: [rclone kılavuzu](https://rclone.org/drive/#making-your-own-client-id).

  Zaten eklenmiş bir Google sürücüsü sonradan geçiş yapabilir: **Sürücüler › Kendi istemci kimliğimi kullan** (DrivePinner'ın
  Google uygulaması yapılandırılmışsa **Google oturum uygulaması**) iki değeri sorar ya da DrivePinner'ın uygulamasını
  kullanır, yeniden oturum açar ve sürücüyü yeniden bağlar. Dosyalar, klasörler ve offline kopyalar olduğu gibi
  kalır.

## 4. Oturum açın {#4-sign-in}

![Oturum açma](img/add-drive-3-sign-in.png)

1. **… ile oturum aç**'a tıklayın. Yeni bir tarayıcı sekmesinde sağlayıcının oturum açma sayfası açılır.
2. Oturum açın ve erişimi onaylayın.
3. Sekmede *Success* yazınca sekmeyi kapatıp DrivePinner'a dönün — kendiliğinden devam eder.

> [!TIP]
> **… ile oturum aç** normal bir bağlantıdır, bu yüzden açılır pencere engelleyiciler onu durdurmaz.
> **Oturum açma bağlantısını kopyala** ile bağlantıyı kopyalayıp istediğiniz tarayıcıya da yapıştırabilirsiniz.
> Bağlantı yalnızca bu Mac'te ve yalnızca bir kez çalışır.

Anahtar ya da parola kullanan hizmetlerde bunun yerine bir form görünür:

![Bağlantı bilgileri](img/add-drive-4-details.png)

## 5. Sağlayıcının sorularını yanıtlayın {#5-answer-the-providers-questions}

Çoğu bağlantı hiç soru gerektirmez: DrivePinner teknik soruları kendisi yanıtlar (Google Drive'ın ortak istemci
kimliği, gelişmiş seçenekler, az önce aldığı bir token'ın değiştirilmesi). Bazı sağlayıcılar yine de gerçek bir seçim
ister — bir OneDrive iş ya da okul hesabı neyi bağlayacağını seçer (kendi OneDrive'ını ya da bir SharePoint sitesini),
bir Ortak Drive listeden seçilir, iCloud iki adımlı doğrulama kodunu sorar. DrivePinner her soruyu basit bir form
olarak gösterir. OneDrive sürücüleri adları ve türleriyle (OneDrive Kişisel, OneDrive İş,
SharePoint kitaplığı) ve sahipleriyle listelenir; hesabın kendi sürücüsü en üstte ve önceden seçili gelir, hesabın
açamadığı sürücüler ise sunulmaz. Teknik kimlikler yalnızca **Ayrıntılar** altındadır.

Bir seçim işe yaramazsa (örneğin *Bu sürücü açılamıyor* — sürücü oturum açtığınız hesaba ait değil), adım şunları
sunar: **Geri** (başka bir şey seçin), **Tekrar dene**, **Başka bir hesapla oturum aç** ve **Vazgeç**. Sağlayıcının
hata metni **Teknik ayrıntılar** altındadır. Vazgeç, yarım kalan bağlantıyı kaldırır.

Her adımda **Geri** ve **Devam** bulunur; **Vazgeç** ayrıdır. Bir sorudayken **Geri**, önceki soruyu yanıtınız seçili
olarak yeniden gösterir; ilk sorudan önce oturum açma ya da bağlantı bilgileri adımına döner.

![Soru](img/add-drive-5-question.png)

## 6. Bir ad ve klasör seçin {#6-choose-a-name-and-a-folder}

![Ad ve klasör](img/add-drive-6-folder.png)

- **Ad**: sürücünün Finder'da ve DrivePinner'da görünen adı.
- **Bu Mac'teki klasör**: varsayılan olarak `~/DrivePinner/<ad>`. Boş ya da yeni olmalıdır.
- **Yalnız çevrimiçi**: bu sürücünün kopyalarını asla bu Mac'te tutmaz (bkz. [Offline dosyalar](offline.md#online-only-drives)).

**Sürücü ekle**'ye tıklayın. DrivePinner sürücüyü bağlar ve ilerlemeyi gösterir; büyük sürücülerde ilk seferde bu bir
dakika sürebilir.

![Hazır](img/add-drive-7-ready.png)

## DrivePinner'ın Google uygulaması {#drivepinners-google-app}

DrivePinner, Google Drive'a rclone'un ortak istemci kimliği yerine kendi Google OAuth uygulamasıyla (DrivePinner'ın
Google Cloud projesindeki bir *Desktop app* istemcisi) oturum açabilir. Böylece sürücünüz Google'ın hız sınırlarını
rclone kullanan herkesle paylaşmaz; verilerinizin işlenişinde hiçbir şey değişmez: uygulama yalnızca cihazınızda
çalışır ve oturum bilgisi oradaki rclone yapılandırma dosyasında kalır (bkz.
[gizlilik politikası](https://fxerkan.github.io/drivepinner/privacy.html?lang=tr)).

- **Yeni Google sürücüleri**, yapılandırılmışsa DrivePinner'ın uygulamasını otomatik kullanır. **Kendi Google istemci
  kimliğimi kullan** yine de onun yerine geçer.
- **Mevcut Google sürücüleri** eklendikleri istemciyle kalır. Geçirmek için: **Sürücüler › Google oturum uygulaması ›
  DrivePinner'ın Google uygulamasını kullan**, ardından yeniden oturum açın. Dosyalar, klasörler ve offline kopyalar
  olduğu gibi kalır.
- **Kendiniz ayarlayın** (örneğin bütün ekip için kendi uygulamanız): `drivepinner set-google-client <client_id>
  <client_secret>` komutu `~/.config/drivepinner/oauth_clients.json` dosyasını (yalnızca sizin okuyabileceğiniz şekilde)
  yazar ve uygulamayı yeniden derlemeden çalışır; `drivepinner set-google-client "" ""` onu kaldırır. Docker:
  `DRIVEPINNER_GOOGLE_CLIENT_ID` ve `DRIVEPINNER_GOOGLE_CLIENT_SECRET` ortam değişkenlerini ayarlayın. Google'a göre
  masaüstü uygulaması istemcisinin gizli anahtarı gizli bilgi sayılmaz (rclone da kendisininkini aynı şekilde dağıtır).

> [!NOTE]
> **Google, DrivePinner'ın uygulamasını doğrulamayı bitirene kadar** oturum açma sayfası *Google bu uygulamayı
> doğrulamadı* der. Bu beklenen bir durumdur: devam etmek için **Gelişmiş › DrivePinner'a git (güvenli değil)**'i
> seçin. Doğrulama tamamlanana kadar Google uygulamayı toplam 100 kullanıcıyla da sınırlar; oturum açma sayfası
> kullanıcı sınırına ulaşıldığını söylerse şimdilik kendi istemci kimliğinizi kullanın (3. adım).

## Bir şeyler ters giderse {#if-something-goes-wrong}

| Mesaj | Ne yapmalı |
|---|---|
| *Kurumunuzun önce DrivePinner'ı onaylaması gerekiyor* | İş ve okul Microsoft hesapları yeni uygulamaları engelleyebilir. BT ekibinizden Microsoft Entra ID'de "rclone" için yönetici onayı vermesini isteyin ya da kişisel bir hesap kullanın. |
| *Oturum açma iptal edildi* | Sağlayıcının sayfasında erişim onaylanmadı. **Tekrar dene**'ye tıklayıp İzin ver'i seçin. |
| *Oturum açma çok uzun sürdü* | Oturum açma sayfası 10 dakikadan uzun süre açık kaldı. Baştan başlayın. |
| *Başka bir oturum açma sürüyor* | Aynı anda yalnızca bir oturum açma çalışabilir (port 53682). Diğer `rclone config` pencerelerini kapatın. |
| *Başka bir klasör seçin* | Klasör boş değil ya da başka bir sürücü onu kullanıyor. |
| *Bu sürücü açılamıyor* | Sürücü, oturum açılan hesaba ait değil. **Geri**'ye tıklayıp başka bir sürücü seçin ya da **Başka bir hesapla oturum aç**. |
| *Bu hesapla erişim yok* | Bu hesap seçtiğiniz yeri açamıyor. Başka bir şey seçin ya da başka bir hesapla oturum açın. |
| *Az kaldı — Google bekleniyor* / *Google Drive istekleri sınırlıyor* | Google, rclone'un ortak istemci kimliğini yavaşlatıyor. Yapmanız gereken bir şey yok: DrivePinner kendiliğinden tekrar dener (15 sn, 30 sn, 60 sn … en fazla 5 dakikada bir) ve bu sırada sürücü *Bağlanıyor* gösterir. Bundan kalıcı olarak kurtulmak için [DrivePinner'ın Google uygulamasını](#drivepinners-google-app) ya da kendi istemci kimliğinizi kullanın (3. adım ya da **Sürücüler › Kendi istemci kimliğimi kullan**). |
