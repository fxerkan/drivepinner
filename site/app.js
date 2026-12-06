/* DrivePinner site: i18n (EN in the HTML, TR below), theme, nav, offline demo, tabs, copy, lightbox. */
(function () {
  'use strict';
  var d = document, root = d.documentElement;
  var reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ------------------------------------------------------------ dictionary */
  var EN_EXTRA = {
    docTitle: 'DrivePinner — Pin every drive, even offline',
    docDesc: 'Google Drive, OneDrive, Dropbox, Box, pCloud, iCloud Drive, S3, WebDAV and any rclone remote as plain folders on your Mac or Linux server, with real “available offline” pinning, a guaranteed offline view and no File Provider freezes. Free and open source.',
    off: 'off', copied: 'Copied', themeToLight: 'Switch to light theme',
    stChecking: 'Checking provider…', stOffline: 'Offline view', stBack: 'Online',
    demoChecking: 'Network is off. DrivePinner’s connectivity probe notices the provider is unreachable…',
    demoOffline: 'Offline view: only completely downloaded files are shown, read-only. The 40% Dataset.zip is hidden instead of appearing as an empty file. Your Thesis edit is safe and waits.',
    demoBack: 'Back online: the cloud folder returned by itself and the pending Thesis edit was uploaded.',
    upUploading: 'uploading…', upDone: 'uploaded', upWaiting: 'edit kept · uploads after reconnect',
    lbOf: 'of'
  };
  var TR = {
    docTitle: 'DrivePinner — Her sürücü elinizde, internetsiz bile',
    docDesc: 'Google Drive, OneDrive, Dropbox, Box, pCloud, iCloud Drive, S3, WebDAV ve her rclone uzak sürücüsü Mac’inizde ya da Linux sunucunuzda düz klasör olarak; gerçek “çevrimdışı kullanılabilir” sabitleme, garantili çevrimdışı görünüm ve File Provider donmaları yok. Ücretsiz ve açık kaynak.',
    off: 'kapalı', on: 'açık', copied: 'Kopyalandı', themeToLight: 'Açık temaya geç', themeToDark: 'Koyu temaya geç',
    stChecking: 'Sağlayıcı kontrol ediliyor…', stOffline: 'Çevrimdışı görünüm', stBack: 'Çevrimiçi', stOnline: 'Çevrimiçi',
    demoChecking: 'Ağ kapalı. DrivePinner’ın bağlantı denetimi sağlayıcıya ulaşılamadığını fark ediyor…',
    demoOffline: 'Çevrimdışı görünüm: yalnızca tamamen inmiş dosyalar salt okunur gösterilir. %40’ı inmiş Dataset.zip boş bir dosya gibi görünmek yerine gizlenir. Thesis’teki değişikliğiniz güvende ve bekliyor.',
    demoBack: 'Yeniden çevrimiçi: bulut klasörü kendiliğinden geri geldi ve bekleyen Thesis değişikliği yüklendi.',
    upUploading: 'yükleniyor…', upDone: 'yüklendi', upWaiting: 'değişiklik korunuyor · bağlanınca yüklenir',
    lbOf: '/',
    skip: 'İçeriğe geç', navLabel: 'Ana menü', langLabel: 'Dil', menu: 'Menü',
    nProblem: 'Neden', nHow: 'Nasıl çalışır', nFeatures: 'Özellikler', nInstall: 'Kurulum', nGuides: 'Kılavuzlar', nCompare: 'Karşılaştırma', nFaq: 'SSS', nDocs: 'Belgeler', ctaDocs: 'Belgeler',
    eyebrow: 'Ücretsiz ve açık kaynak · macOS + Docker/Linux',
    slogan: 'Her sürücü elinizde, internetsiz bile.',
    lede: 'Google Drive, OneDrive, Dropbox, iCloud Drive ve her <a href="https://rclone.org">rclone</a> uzak sürücüsü düz klasör olarak — gerçek “çevrimdışı kullanılabilir” sabitleme, garantili çevrimdışı görünüm ve File Provider donmaları olmadan.',
    ctaStart: 'Hemen başla', ctaStar: 'GitHub’da yıldızla', providersLabel: 'Desteklenen servisler', provMore: '+50 rclone arka ucu',
    mockLabel: 'DrivePinner ekran görüntüleri',
    altOverview: 'DrivePinner genel bakış: iki sürücü çevrimiçi, her şey güncel, çevrimdışı öğeler listeleniyor',
    altOverviewDark: 'Koyu temada, kenar çubuğu daraltılmış DrivePinner genel bakışı',
    altPhone: 'Yerel ağ üzerinden telefonda DrivePinner',
    ctxPin: 'Çevrimdışı kullanılabilir yap', ctxOpen: 'Google Drive’da aç', ctxLink: 'Bağlantıyı kopyala',
    chipOffline: 'Çevrimdışı · 5 / 5 dosya hazır',
    k1: 'Sorun', problemTitle: 'Bulut sürücünüz Mac’inizi dondurmamalı.',
    problemSub: 'Bulut istemcileri Apple’ın File Provider çatısına geçtiğinden beri büyük sürücülü birçok Mac’te <code>fileproviderd</code> %100 CPU’da, Finder donuyor, Aç/Kaydet pencereleri takılıyor. Yalnız siz değilsiniz — forumlar bununla dolu.',
    notResponding: 'Finder (Yanıt Vermiyor)',
    r1: 'OneDrive, macOS Tahoe 26.4.1’de Finder’ı kilitliyor', r2: 'Microsoft, Mac’teki File Provider eşitlemesini yeniden yazıyor',
    r3: 'File Provider v3 gerilemesi: Aç/Kaydet panelleri gecikiyor', r4: 'fileproviderd %100 CPU, Finder yanıt vermiyor',
    r5: 'Google Drive yüksek CPU', r6: 'Dropbox File Provider’a geçince Finder donuyor', r7: 'Arta kalan Google Drive File Provider eklentisi Mac’i yavaşlatıyor',
    rcloneAsk: 'Düz rclone kullanıcıları da yıllardır sabitleme istiyor: <a href="https://forum.rclone.org/t/vfs-cache-granularity-windows-always-available-offline/17691">“her zaman çevrimdışı kullanılabilir”</a>, <a href="https://forum.rclone.org/t/pinned-persistent-cache/25520">sabitlenmiş kalıcı önbellek</a>, <a href="https://forum.rclone.org/t/always-keep-some-files-local-when-mounted/44420">bazı dosyaları yerelde tut</a>, <a href="https://forum.rclone.org/t/enable-to-mount-remotes-offline-in-case-a-vfs-cache-exists/29821">önbellekten çevrimdışı bağla</a>. DrivePinner tam olarak bunu ekliyor.',
    k2: 'Nasıl çalışır', howTitle: 'Düz klasörler, kullanıcı alanında.',
    howSub: 'DrivePinner tek bir <a href="https://rclone.org">rclone</a> sunucusu çalıştırır ve her sürücüyü <a href="https://www.fuse-t.org">FUSE-T</a> üzerinden bağlar — çekirdek eklentisi yok, File Provider yok, Spotlight dizinleme yükü yok. İstekler paralel karşılanır; yavaş bir indirme Finder’ı kilitlemez.',
    flowLabel: 'Veri yolu', fCloud: 'Bulutlarınız', fRclone: 'tek RC sunucusu · VFS önbelleği (full) · sabitlenenler her gün tazelenir',
    fFuse: 'kullanıcı alanında bağlama · kext yok · paralel istekler', fFinder: '<code>~/DrivePinner/&lt;sürücü&gt;</code> · rozetler · sağ tık menüsü',
    fOffline: '<b>Ağ yok mu?</b> Her sağlayıcı için bir bağlantı denetimi, yaklaşık 10 saniye içinde bağlantıyı <b>tamamen inmiş dosyaların salt okunur görünümüne</b> çevirir — sağlayıcı yeniden yanıt verince de geri döner. Yarım inmiş dosyalar asla boş dosya olarak gösterilmez.',
    demoTitle: 'Deneyin: fişi çekin.', demoSub: 'Ağı kapatın ve sürücünün çevrimdışı görünüme geçişini izleyin. (Hızlandırıldı — gerçekte yaklaşık 10 saniye sürer.)',
    network: 'Ağ', fileProjects: 'Projeler', fileInvoices: 'Faturalar 2026.pdf', fileThesis: 'Thesis.docx', filePhotos: 'Fotoğraflar', fileDataset: 'Dataset.zip', fileVideo: 'Tatil.mov',
    upPending: 'düzenlendi · yüklenmeyi bekliyor', stOfflineBanner: 'Çevrimdışı — inmiş dosyalar gösteriliyor (salt okunur)',
    lgPinned: 'çevrimdışı kullanılabilir', lgCloud: 'yalnız bulutta',
    demoReady: 'Ağ açık: sürücüdeki tüm dosyalar listeleniyor; sabitlenen dosyalar zaten bu Mac’te.',
    k3: 'Özellikler', featTitle: 'rclone’un ulaştığı her şey, nihayet rahat.', featSub: 'Tek uygulama, tek klasör, her sürücü — artı bulut istemcinizde olmasını istediğiniz araçlar.',
    ft1: 'Her şeyi çevrimdışı sabitleyin', ft1d: 'Finder’da sağ tıklayın, web arayüzünde tıklayın ya da <code>drivepinner pin &lt;yol&gt;</code> çalıştırın. DrivePinner her dosyayı indirir, ilerlemeyi ve eksik dosyaları gösterir, sabitlenenleri her gece yeniden denetler; önbellekten asla düşmezler.',
    altOffline: 'Çevrimdışı sayfası: iki klasör, tüm dosyalar hazır',
    ft2: 'Çevrimdışı garantisi', ft2d: 'Açılışta ya da çalışırken ağ mı yok? Sürücü ~10 sn içinde tamamen inmiş dosyaların salt okunur görünümüne geçer, sonra kendiliğinden geri döner. Kopmadan hemen önce yapılan değişiklikler bağlantı gelince yüklenir. <code>tests/offline_e2e.sh</code> ile test edilir.',
    ft3: 'File Provider donmaları yok', ft3d: 'Apple’ın File Provider’ı yerine rclone + FUSE-T: çekirdek eklentisi yok, paralel istekler, Spotlight dizinleme yükü yok. FUSE-T yoksa rclone NFS’e geçer.',
    ft4: 'Terminal’siz sürücü ekleme', ft4d: 'Servisi seçin, kendi sitesinde oturum açın, bir iki soruyu yanıtlayın, klasörü seçin. Google Drive, OneDrive (kişisel, iş, SharePoint), Dropbox, Box, pCloud, iki adımlı doğrulamalı iCloud Drive, S3, WebDAV, SFTP — ya da rclone’un 50’den fazla servisinden biri. Mevcut rclone uzak sürücüleri de çalışır.',
    altWizard: 'Sürücü ekleme sihirbazı: servis seçimi',
    ft5: 'Telefonda da çalışan web arayüzü', ft5d: 'Genel bakış, küçük resimli ve klasör boyutlu gezgin, çevrimdışı liste, canlı aktarımlar, istatistikler, sade dille sorunlar. Türkçe ve İngilizce, açık ve koyu tema, gizli bağlantı ve QR kodla isteğe bağlı yerel ağ erişimi.',
    ft6: 'Finder menüsü, rozetler, menü çubuğu', ft6d: 'Çevrimdışı kullanılabilir yap, sağlayıcının sitesinde aç, bağlantıyı kopyala, yenile — doğrudan Finder’da. Sağlayıcı ve çevrimdışı rozetleri neyin yerelde olduğunu gösterir; menü çubuğu simgesi durumu gösterir.',
    ft7: 'Analiz', ft7d: 'Sürücü başına ya da tüm sürücülerde ağaç haritası ve güneş patlaması grafiği, büyük dosyalar, gereksiz dosyalar, bulutlar arası kopyalar, klasör karşılaştırma ve tüm sürücülerde arama.',
    altSunburst: 'Analiz: bir sürücünün güneş patlaması grafiği',
    ft8: 'Buluttan buluta kopyalama ve taşıma', ft8d: 'Sürücüler arasında — farklı bulutlar arasında bile — kopyalayın ya da taşıyın. İş rclone üzerinden yapılır; önce Mac’inize hiçbir şey indirilmez.',
    ft9: 'Eşitleme görevleri', ft9d: 'Kopya, ayna ya da çift yönlü eşitleme; saatlik, günlük ya da haftalık. Deneme (dry-run) önizlemesi, geçmiş ve bir şey değiştirmeden önce çalışmayı durduran silme sınırı.',
    ft10: 'Şifreli klasörler', ft10d: 'rclone crypt: dosyalar yüklenmeden önce şifrelenir; bulut yalnızca karıştırılmış adlar ve içerik görür.',
    ft11: 'WebDAV paylaşımları', ft11d: 'Bir sürücü klasörünü kendi parolasıyla Finder’a, Dosyalar uygulamasına ya da ağınızdaki diğer cihazlara sunun.',
    ft12: 'Bant genişliği sınırı ve duraklatma', ft12d: 'Kotalı bağlantıda hızı sınırlayın ya da devam ettirene kadar tüm aktarımları duraklatın.',
    ft13: 'CLI ve yerel API', ft13d: '<code>drivepinner pin | unpin | status | list | add-drive …</code> — üretici istemcilerinin aksine betiklenebilir.',
    ft14: 'Docker, Linux, NAS, CasaOS', ft14d: 'Aynı sabitleme, çevrimdışı garantisi, web arayüzü, sürücü ekleme sihirbazı ve eşitleme görevleri bir konteynerde: her sürücü sunucuda bir klasör olur. linux/arm64 (Raspberry Pi 4/5) ve linux/amd64 imajları; compose dosyası aynı zamanda bir CasaOS uygulamasıdır.',
    ft15: 'Yalnız çevrimiçi sürücüler', ft15d: 'Büyük bir iş sürücüsünü yalnız çevrimiçi işaretleyin; DrivePinner ondan asla çevrimdışı kopya tutmaz.',
    k4: 'Ekran görüntüleri', galTitle: 'Bir tur atın.', galSub: 'DrivePinner web arayüzünden gerçek ekran görüntüleri (örnek verilerle). Büyütmek için tıklayın; ok tuşlarıyla gezinin.',
    g1: 'Genel bakış: tüm sürücüler tek bakışta', g2: 'Gezgin: indirmeden göz atın', g3: 'Çevrimdışı öğeler ve ilerlemeleri', g4: 'Etkinlik: aktarımlar, kuyruk, hız sınırı',
    g5: 'Sürücü ekle: sağlayıcının sitesinde oturum açın', g6: 'Sürücü ekle: ad ve klasör', g7: 'Analiz: tüm sürücüler yan yana', g8: 'Büyük ve gereksiz dosyalar',
    g9: 'Bulutlar arası kopya dosyalar', g10: 'Tüm sürücülerde arama', g11: 'Buluttan buluta kopyalama ve taşıma', g12: 'İki klasörü karşılaştırma',
    g13: 'Önizlemeli ve geçmişli eşitleme görevleri', g14: 'Sürücüler: sağlık durumu ve yeniden deneme', g15: 'WebDAV paylaşımları', g16: 'Şifreli klasör',
    g17: 'QR kodlu telefon ve yerel ağ erişimi', g18: 'Sade dille sorunlar', g19: 'Telefonda gezgin',
    lbLabel: 'Ekran görüntüsü', prev: 'Önceki', next: 'Sonraki', close: 'Kapat',
    k5: 'Kurulum', instTitle: 'Sıfırdan ilk sabitlenmiş klasörünüze.', instSub: 'Platformunuzu seçin. Mac uygulaması menü çubuğunda yaşar; Docker sürümü her Linux sunucuda, NAS’ta ya da Raspberry Pi’de çalışır.',
    platform: 'Platform', copy: 'Kopyala', copyCmd: 'Komutu kopyala', copyCompose: 'Compose dosyasını kopyala',
    m1: 'FUSE-T’yi kurun', m1d: 'DrivePinner sürücüleri <a href="https://www.fuse-t.org">FUSE-T</a> ile bağlar — macOS için kullanıcı alanında çalışan, çekirdek eklentisi gerektirmeyen bir FUSE. fuse-t.org’dan kurun. macOS 13 veya üstü ve Python 3 gerekir.',
    m2: 'Resmî rclone’u kurun', m2d: '<a href="https://rclone.org/downloads/">rclone.org</a>’daki ikili dosyayı kullanın — Homebrew sürümünde bağlama (mount) desteği yok. rclone’un kendi kurulum betiği bunu yapar:',
    m3: 'DrivePinner’ı kurun', m3d: 'Kurulum betiği uygulamayı derler ve arka plan ajanlarını hazırlar.',
    m4: 'İlk sürücünüzü ekleyin', m4d: 'Menü çubuğundaki DrivePinner simgesi › <b>DrivePinner’ı Aç</b> (ya da <code>http://127.0.0.1:5590</code> adresini açın), sonra <b>Sürücü ekle</b>: servisi seçin, sitesinde oturum açın, klasörü seçin. Terminal gerekmez.',
    altStep1: 'Adım: servis seçimi', altStep3: 'Adım: sağlayıcının sitesinde oturum açma', altStep7: 'Adım: sürücü hazır',
    m5: 'Bir klasörü sabitleyin', m5d: 'Finder’da <code>~/DrivePinner</code> içindeki bir klasöre sağ tıklayın › <b>Çevrimdışı kullanılabilir yap</b> — ya da Gezgin’de <b>Çevrimdışı yap</b>. Tüm dosyalar yerele inince yeşil onay rozeti görünür.',
    macAside: '<code>./install.sh --uninstall</code> uygulamayı ve ajanları kaldırır; önbelleğiniz, ayarlarınız ve bulut verileriniz kalır. Sorun mu var? <a href="docs/tr/troubleshooting.html" data-doc="troubleshooting.html">Sorun giderme</a>’ye bakın.',
    d1: 'Compose dosyasını alın', d1d: '<code>linux/arm64</code> ve <code>linux/amd64</code> imajları <a href="https://hub.docker.com/r/fxerkan/drivepinner">Docker Hub</a>’da. Konteynerin bağlamalar için <code>/dev/fuse</code> ve <code>SYS_ADMIN</code> yetkisine ihtiyacı var; yalnızca web arayüzü portu yayınlanır.',
    d2: 'Başlatın', d3: 'Web arayüzünü açın ve hesabınızı oluşturun', d3d: '<code>http://&lt;sunucu&gt;:5590</code> adresini açın. İlk ziyarette <b>DrivePinner hesabınızı oluşturun</b> ekranı açılır: bir kullanıcı adı ve parola (en az 8 karakter) seçin. Bundan sonra her tarayıcı bununla oturum açar.',
    d4: 'Herhangi bir tarayıcıdan sürücü ekleyin', d4d: '<b>Sürücü ekle</b>’ye tıklayıp oturum açın. Sunucu, oturum açtığınız bilgisayar olmadığı için sağlayıcı tarayıcınızı en sonda <code>http://127.0.0.1:53682/…</code> (ya da <code>localhost:53682</code>) adresine yönlendirir ve sayfa açılmaz — bu beklenen durumdur. Açılmayan sayfanın adresini kopyalayıp sihirbaza yapıştırın; DrivePinner oturumu konteyner içinde tamamlar.',
    d5: 'Sürücülerinizi kullanın', d5d: 'Her sürücü, bağlanan sunucu klasörü altında bir klasör olarak görünür (burada <code>/srv/drivepinner/&lt;sürücü&gt;</code>). Gezgin’de klasörleri sabitleyin; sağlayıcıya ulaşılamadığında klasör tıpkı Mac’teki gibi çevrimdışı görünüme geçer.',
    dockerAside: 'Mac sürümünden farklar, güvenlik notları ve çevrimdışı testi: <a href="docs/tr/docker.html" data-doc="docker.html">Docker / Linux / CasaOS kılavuzu</a>.',
    c1: 'Uygulamayı içe aktarın', c1d: 'Resmî <a href="https://github.com/fxerkan/drivepinner/blob/main/docker/compose.yaml">docker/compose.yaml</a> CasaOS bilgilerini içerir. <b>CasaOS › App Store › Custom Install › Import</b> ekranına yapıştırın ya da uygulama klasörüne kopyalayıp başlatın:',
    c2: 'Panodan açın', c2d: 'DrivePinner simgesiyle CasaOS panosunda görünür (port 5590). İlk ziyarette kullanıcı adınızı ve parolanızı oluşturursunuz.',
    c3: 'Sürücü ekleyin ve sabitleyin', c3d: 'Sağlayıcıda Docker adımlarındaki gibi oturum açın (açılmayan <code>127.0.0.1:53682</code> adresini yapıştırın). Sürücüler <code>/DATA/DrivePinner</code> altında görünür; veriler <code>/DATA/AppData/drivepinner/{config,cache}</code> içinde durur.',
    k6: 'Kılavuzlar', guidesTitle: 'Adım adım kılavuzlar.', guidesSub: 'Her özelliğin belgelerde Türkçe ve İngilizce resimli bir kılavuzu var.',
    gu1: 'Başlangıç', gu1d: 'Web sayfası, kenar çubuğu, temalar, dil, bant genişliği ve duraklatma.',
    gu2: 'Sürücü ekleme', gu2d: 'Tüm sağlayıcılar, oturum açma, OneDrive ve SharePoint seçimleri, sık hatalar.',
    gu3: 'Klasörleri çevrimdışı sabitleme', gu3d: 'Çevrimdışı kullanılabilir yapma, eksik dosyalar, internetsizken ne olur.',
    gu4: 'Finder menüsü ve rozetler', gu4d: 'Sağ tık işlemleri, sağlayıcı ve çevrimdışı rozetleri.',
    gu5: 'Analiz', gu5d: 'Ağaç haritası, güneş patlaması, büyük dosyalar, gereksizler, kopyalar, arama.',
    gu6: 'Kopyalama, taşıma, karşılaştırma ve eşitleme', gu6d: 'Buluttan buluta aktarımlar ve zamanlanmış kopya, ayna ya da çift yönlü eşitleme.',
    gu7: 'Şifreli klasörler', gu7d: 'Dosyaları buluta ulaşmadan önce kendi makinenizde şifreleyin.',
    gu8: 'Telefon ve yerel ağ erişimi', gu8d: 'Aynı Wi-Fi’daki telefonunuzdan DrivePinner’ı açın.',
    gu9: 'WebDAV paylaşımları', gu9d: 'Bir sürücü klasörünü Finder, Dosyalar ve diğer cihazlarla paylaşın.',
    gu10: 'Docker / Linux / CasaOS', gu10d: 'DrivePinner’ı sunucuda, NAS’ta ya da Raspberry Pi’de çalıştırın.',
    gu11: 'Sorun giderme', gu11d: 'Sorunlar sayfası, sürücü sağlığı, sık hatalar, sürümler ve günlükler.',
    k7: 'Karşılaştırma', cmpTitle: 'DrivePinner diğerlerine göre.', cmpSub: 'Aralık 2026 itibarıyla adil ve kaynaklı bir özet. Üreticilerin özellikleri değişebilir — karar vermeden önce bağlantılı sayfalara bakın. “—” doğrulayamadığımız anlamına gelir.',
    yes: 'Evet', no: 'Hayır', partly: 'Kısmen', unk: 'Doğrulanmadı', srcTitle: 'Kaynaklar (Aralık 2026’da kontrol edildi)',
    k8: 'SSS', faqTitle: 'Sorular ve yanıtlar.',
    q1: 'DrivePinner ücretsiz mi?', a1: 'Evet. MIT lisanslı açık kaynak bir yazılım. Yalnızca bulut sağlayıcılarınıza, eskisi gibi ödeme yaparsınız.',
    q2: 'Google Drive masaüstü, OneDrive ya da Dropbox uygulamasının yerini tutar mı?', a2: 'Amaç bu: DrivePinner bu hesapları rclone üzerinden bağlar; dosyalara göz atmak, açmak ve sabitlemek için üretici uygulamalarına ve File Provider eklentilerine artık gerek kalmaz.',
    q3: 'Çevrimdışı olunca tam olarak ne olur?', a3: 'Yaklaşık 10 saniye içinde sürücünün klasörü tamamen inmiş dosyaların salt okunur görünümüne geçer. Yarım inmiş dosyalar asla boş dosya olarak gösterilmez. Sağlayıcıya yeniden ulaşılınca bulut klasörü geri gelir ve kopmadan hemen önce yapılan değişiklikler yüklenir. Kılavuz: <a href="docs/tr/offline.html#without-internet" data-doc="offline.html#without-internet">Offline dosyalar</a>',
    q4: 'Çekirdek eklentisi ya da macFUSE gerekiyor mu?', a4: 'Hayır. Çekirdek eklentisi olmadan kullanıcı alanında çalışan FUSE-T’yi kullanır. FUSE-T yoksa DrivePinner rclone’un NFS bağlamasına geçer.',
    q5: 'Oturum bilgilerim nerede saklanıyor?', a5: 'Kendi makinenizdeki rclone yapılandırma dosyasında. DrivePinner bunları başka hiçbir yere göndermez, göstermez ve günlüğe yazmaz. Mac’te dahili rclone parolası Anahtar Zinciri’nde durur.',
    q6: 'Zaten rclone kullanıyorum. Uzak sürücülerimi koruyabilir miyim?', a6: 'Evet. Sürücü ekleme sihirbazı önceden kurulmuş uzak sürücüleri listeler (“Bu Mac’te zaten kurulu”) ya da <code>drivepinner add-drive &lt;remote:&gt; [ad] [klasör]</code> çalıştırın. Kılavuz: <a href="docs/tr/add-drive.html#2-pick-a-service" data-doc="add-drive.html#2-pick-a-service">Sürücü ekleme</a>',
    q7: 'Telefonumdan açabilir miyim?', a7: 'Mac’te Ayarlar › Telefon ve yerel ağ erişimi’ni açıp QR kodu okutun. Yalnızca yerel ağınızda çalışır, internetten asla erişilemez. Docker sürümü her zaman oturum açma ekranının arkasındadır. Kılavuz: <a href="docs/tr/mobile-lan.html" data-doc="mobile-lan.html">Telefon ve yerel ağ erişimi</a>',
    q8: 'İş OneDrive’ım uygulamanın kurum tarafından onaylanması gerektiğini söylüyor.', a8: 'İş ve okul Microsoft hesapları yeni uygulamaları engelleyebilir. BT ekibinizden Microsoft Entra ID’de “rclone” için yönetici onayı vermesini isteyin ya da kişisel bir hesap kullanın. Kılavuz: <a href="docs/tr/add-drive.html#if-something-goes-wrong" data-doc="add-drive.html#if-something-goes-wrong">Sürücü ekleme › Bir şeyler ters giderse</a>',
    q9: 'Raspberry Pi’de ya da NAS’ta çalışır mı?', a9: 'Evet — linux/arm64 (Raspberry Pi 4/5, Pi 5’in 16K sayfa çekirdeği dahil) ve linux/amd64 için Docker konteyneri olarak, ayrıca CasaOS uygulaması olarak. Kılavuz: <a href="docs/tr/docker.html" data-doc="docker.html">Docker / Linux / CasaOS</a>',
    q10: 'Nasıl kaldırırım?', a10: '<code>./install.sh --uninstall</code> çalıştırın. Uygulamayı ve ajanları kaldırır; önbelleğiniz, ayarlarınız ve bulut verileriniz kalır.',
    footVer: 'Sürüm', mit: 'MIT lisansı', docs: 'Belgeler', issues: 'Sorun bildir', privacy: 'Gizlilik', terms: 'Koşullar',
    disclaimer: 'DrivePinner bağımsız bir açık kaynak projesidir; Google, Microsoft, Dropbox, Apple, Box veya pCloud ile bağlantılı değildir ve onlar tarafından onaylanmamıştır. Ürün adları sahiplerinin ticari markalarıdır. rclone ve FUSE-T üzerine kuruludur.'
  };
  var CMP_TR = {"cv1": "Ücretsiz · MIT", "cv2": "MIT", "cv3": "her rclone arka ucu", "cv4": "garantili: ~10 sn'de tam inmiş dosyaların salt okunur görünümü, otomatik geri döner", "cv5": "FUSE-T", "cv6": "menü + rozetler", "cv7": "web arayüzü, yerel ağda telefon", "cv8": "Docker arm64/amd64", "cv9": "rclone crypt", "cv10": "kopya / ayna / çift yönlü", "cv11": "Ücretsiz uygulama", "cv12": "yalnız Google", "cv13": "sabitlenenler açılır; macOS sabitlenmemişleri silebilir", "cv14": "File Provider", "cv15": "web + mobil uygulamalar", "cv16": "Ücretsiz uygulama", "cv17": "yalnız Microsoft", "cv18": "Her zaman bu cihazda tut", "cv19": "disk dolunca macOS dosyaları yalnız çevrimiçi yapabilir", "cv20": "File Provider", "cv21": "web + mobil uygulamalar", "cv22": "Ücretsiz + ücretli planlar", "cv23": "yalnız Dropbox", "cv24": "çevrimdışı dosyalar açılır", "cv25": "File Provider", "cv26": "web + mobil uygulamalar", "cv27": "Linux uygulaması", "cv28": "Kişisel ücretsiz · Business $29/ay", "cv29": "15 servis", "cv30": "sabitlenenler çevrimdışı çalışır, sonra eşitlenir", "cv31": "File Provider (kext yok)", "cv32": "web konsolu (Business)", "cv33": "Linux + sunucu sürümü", "cv34": "$29,99/yıl veya $69,99 ömür boyu (App Store)", "cv35": "~12 servis", "cv36": "AES-256 (üretici beyanı)", "cv37": "Ücretli lisans", "cv38": "açık kaynak Cyberduck tabanlı", "cv39": "~17 protokol", "cv40": "Smart Sync", "cv41": "eşitlenen dosyalar çevrimdışı çalışır", "cv42": "File Provider (sürücü yok)", "cv43": "rozetler + menü", "cv44": "Cryptomator kasaları", "cv45": "$20/kullanıcı/ay'dan; ücretsiz plan 2026'da bitti", "cv46": "artık Procore / SharePoint odaklı", "cv47": "sabitlenenler çevrimdışı çalışır", "cv48": "başsız sunucu ajanı", "cv49": "hesap başı tek seferlik $49,99", "cv50": "Google Drive, OneDrive, Dropbox", "cv51": "dosya yöneticisi entegrasyonu", "cv52": "Linux + başsız", "cv53": "Ücretsiz", "cv54": "70+ (rclone)", "cv55": "macFUSE gerekmez (üretici)", "cv56": "klasör olarak bağlar", "cv57": "tünel üzerinden mobil uygulamalar", "cv58": "Linux", "cv59": "zamanlama + izleyiciler", "cv60": "Temel ücretsiz · PLUS $19,8/yıl", "cv61": "70+ (rclone)", "cv62": "bağlananlar Finder'da görünür", "cv63": "mobil uygulamalar", "cv64": "Linux", "cv65": "rclone crypt", "cv66": "yalnız PLUS", "cv67": "Ücretsiz", "cv68": "MIT", "cv69": "70+ (rclone)", "cv70": "düzenlemeler bağlanınca yüklenir", "cv71": "rclone NFS (macFUSE isteğe bağlı)", "cv72": "Finder eklentisi", "cv73": "yalnız macOS", "cv74": "Ücretsiz", "cv75": "70+", "cv76": "VFS önbelleği; boştaki dosyalar varsayılan 1 sa sonra silinir", "cv77": "nfsmount veya FUSE-T", "cv78": "crypt uzak sürücüsü", "cv79": "ayrı rclone sync/bisync + cron", "cProduct": "Ürün", "cPrice": "Fiyat", "cOss": "Açık kaynak", "cMulti": "Çoklu sağlayıcı", "cPin": "Çevrimdışı sabitleme", "cOff": "Çevrimdışı davranış", "cKext": "Kext yok / File Provider yok", "cFinder": "Finder entegrasyonu", "cWeb": "Web arayüzü / mobil", "cLinux": "Linux / Docker", "cEnc": "Şifreleme", "cSync": "Eşitleme görevleri"};
  for (var ck in CMP_TR) TR[ck] = CMP_TR[ck];

  /* EN dictionary = the HTML itself + extras */
  var EN = {};
  var textEls = d.querySelectorAll('[data-i18n]'), htmlEls = d.querySelectorAll('[data-i18n-html]'), attrEls = d.querySelectorAll('[data-i18n-attr]');
  textEls.forEach(function (el) { var k = el.dataset.i18n; if (!(k in EN)) EN[k] = el.textContent; });
  htmlEls.forEach(function (el) { var k = el.dataset.i18nHtml; if (!(k in EN)) EN[k] = el.innerHTML; });
  attrEls.forEach(function (el) {
    el.dataset.i18nAttr.split(';').forEach(function (pair) {
      var p = pair.split(':'); if (!(p[1] in EN)) EN[p[1]] = el.getAttribute(p[0]) || '';
    });
  });
  for (var ek in EN_EXTRA) EN[ek] = EN_EXTRA[ek];

  var lang = root.lang === 'tr' ? 'tr' : 'en';
  function t(k) { var v = lang === 'tr' ? TR[k] : EN[k]; return v == null ? (EN[k] || k) : v; }

  function applyLang(l, save) {
    lang = l; root.lang = l;
    d.querySelectorAll('[data-i18n]').forEach(function (el) { el.textContent = t(el.dataset.i18n); });
    d.querySelectorAll('[data-i18n-html]').forEach(function (el) { el.innerHTML = t(el.dataset.i18nHtml); });
    d.querySelectorAll('[data-i18n-attr]').forEach(function (el) {
      el.dataset.i18nAttr.split(';').forEach(function (pair) { var p = pair.split(':'); el.setAttribute(p[0], t(p[1])); });
    });
    d.title = t('docTitle');
    var md = d.querySelector('meta[name="description"]'); if (md) md.setAttribute('content', t('docDesc'));
    d.querySelectorAll('.lang button').forEach(function (b) { b.setAttribute('aria-pressed', String(b.dataset.lang === l)); });
    d.querySelectorAll('[data-doc]').forEach(function (a) { a.setAttribute('href', 'docs/' + l + '/' + a.dataset.doc); });
    d.querySelectorAll('[data-legal]').forEach(function (a) { a.setAttribute('href', a.dataset.legal + '?lang=' + l); });
    labelCompare(); syncThemeLabel();
    if (save) { try { localStorage.setItem('dp-lang', l); } catch (e) {}
      var u = new URL(location.href); u.searchParams.set('lang', l); history.replaceState(null, '', u); }
  }

  /* comparison: column labels for the mobile card layout */
  function labelCompare() {
    var heads = d.querySelectorAll('.cmp thead th');
    d.querySelectorAll('.cmp tbody tr').forEach(function (tr) {
      tr.querySelectorAll('td').forEach(function (td, i) { var h = heads[i + 1]; if (h) td.setAttribute('data-label', h.textContent); });
    });
  }

  /* ------------------------------------------------------------ theme */
  var themeBtn = d.getElementById('themeBtn');
  function syncThemeLabel() { if (themeBtn) themeBtn.setAttribute('aria-label', t(root.dataset.theme === 'dark' ? 'themeToLight' : 'themeToDark')); }
  themeBtn.addEventListener('click', function () {
    var n = root.dataset.theme === 'dark' ? 'light' : 'dark'; root.dataset.theme = n;
    try { localStorage.setItem('dp-theme', n); } catch (e) {}
    syncThemeLabel();
  });
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function (e) {
    var saved = null; try { saved = localStorage.getItem('dp-theme'); } catch (x) {}
    if (!saved) { root.dataset.theme = e.matches ? 'dark' : 'light'; syncThemeLabel(); }
  });

  d.querySelectorAll('.lang button').forEach(function (b) { b.addEventListener('click', function () { applyLang(b.dataset.lang, true); }); });

  /* ------------------------------------------------------------ header + mobile nav */
  var top = d.getElementById('top'), nav = d.getElementById('nav'), menuBtn = d.getElementById('menuBtn');
  function onScroll() { top.classList.toggle('scrolled', scrollY > 8); }
  addEventListener('scroll', onScroll, { passive: true }); onScroll();
  function setMenu(open) { nav.classList.toggle('open', open); menuBtn.setAttribute('aria-expanded', String(open)); }
  menuBtn.addEventListener('click', function () { setMenu(!nav.classList.contains('open')); });
  nav.addEventListener('click', function (e) { if (e.target.closest('a')) setMenu(false); });
  d.addEventListener('keydown', function (e) { if (e.key === 'Escape' && nav.classList.contains('open')) { setMenu(false); menuBtn.focus(); } });

  /* ------------------------------------------------------------ offline demo */
  var sw = d.getElementById('netSwitch'), finder = d.getElementById('finder'), live = d.getElementById('demoLive');
  var netState = d.getElementById('netState'), stTxt = d.getElementById('finderStatusTxt'), upTag = d.getElementById('upTag'), upTxt = d.getElementById('upTxt');
  var timers = [];
  function setKey(el, k) { el.dataset.i18n = k; el.textContent = t(k); }
  function later(fn, ms) { timers.push(setTimeout(fn, reduce ? 0 : ms)); }
  sw.addEventListener('click', function () {
    timers.forEach(clearTimeout); timers = [];
    var on = sw.getAttribute('aria-checked') !== 'true';
    sw.setAttribute('aria-checked', String(on));
    setKey(netState, on ? 'on' : 'off');
    upTag.classList.remove('done');
    if (!on) {
      finder.dataset.state = 'checking'; setKey(stTxt, 'stChecking'); setKey(live, 'demoChecking');
      later(function () {
        finder.dataset.state = 'offline'; setKey(stTxt, 'stOffline'); setKey(live, 'demoOffline'); setKey(upTxt, 'upWaiting');
        d.getElementById('finderBanner').setAttribute('aria-hidden', 'false');
      }, 1500);
    } else {
      finder.dataset.state = 'online'; setKey(stTxt, 'stOnline'); setKey(upTxt, 'upUploading');
      d.getElementById('finderBanner').setAttribute('aria-hidden', 'true');
      later(function () { upTag.classList.add('done'); setKey(upTxt, 'upDone'); setKey(live, 'demoBack'); }, 1300);
    }
  });

  /* ------------------------------------------------------------ tabs */
  var tabs = Array.prototype.slice.call(d.querySelectorAll('[role=tab]'));
  function selectTab(tab, focus) {
    tabs.forEach(function (x) {
      var sel = x === tab; x.setAttribute('aria-selected', String(sel)); x.tabIndex = sel ? 0 : -1;
      d.getElementById(x.getAttribute('aria-controls')).hidden = !sel;
    });
    if (focus) tab.focus();
  }
  tabs.forEach(function (tab, i) {
    tab.addEventListener('click', function () { selectTab(tab); });
    tab.addEventListener('keydown', function (e) {
      var j = null;
      if (e.key === 'ArrowRight') j = (i + 1) % tabs.length; else if (e.key === 'ArrowLeft') j = (i - 1 + tabs.length) % tabs.length;
      else if (e.key === 'Home') j = 0; else if (e.key === 'End') j = tabs.length - 1;
      if (j !== null) { e.preventDefault(); selectTab(tabs[j], true); }
    });
  });

  /* ------------------------------------------------------------ copy buttons */
  d.querySelectorAll('.copy').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var text = btn.parentNode.querySelector('code').textContent;
      var done = function () {
        var lab = btn.querySelector('span'); lab.dataset.i18n = 'copied'; lab.textContent = t('copied'); btn.classList.add('done');
        setTimeout(function () { lab.dataset.i18n = 'copy'; lab.textContent = t('copy'); btn.classList.remove('done'); }, 1800);
      };
      if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(text).then(done, fallback); else fallback();
      function fallback() {
        var ta = d.createElement('textarea'); ta.value = text; ta.setAttribute('readonly', ''); ta.style.position = 'fixed'; ta.style.opacity = '0';
        d.body.appendChild(ta); ta.select(); try { d.execCommand('copy'); done(); } catch (e) {} d.body.removeChild(ta);
      }
    });
  });

  /* ------------------------------------------------------------ lightbox */
  var lb = d.getElementById('lightbox'), lbImg = d.getElementById('lbImg'), lbCap = d.getElementById('lbCap'), lbCount = d.getElementById('lbCount');
  var items = Array.prototype.slice.call(d.querySelectorAll('#gallery button')), cur = 0, opener = null;
  function show(i) {
    cur = (i + items.length) % items.length;
    var b = items[cur], cap = b.querySelector('span').textContent, th = b.querySelector('img');
    lbImg.src = b.dataset.full; lbImg.alt = cap; lbImg.width = th.width * 2; lbImg.height = th.height * 2;
    lbCap.textContent = cap; lbCount.textContent = (cur + 1) + ' ' + t('lbOf') + ' ' + items.length;
  }
  items.forEach(function (b, i) {
    b.querySelector('img').alt = '';
    b.addEventListener('click', function () { opener = b; show(i); lb.showModal(); d.getElementById('lbClose').focus(); });
  });
  d.getElementById('lbPrev').addEventListener('click', function () { show(cur - 1); });
  d.getElementById('lbNext').addEventListener('click', function () { show(cur + 1); });
  d.getElementById('lbClose').addEventListener('click', function () { lb.close(); });
  lb.addEventListener('click', function (e) { if (e.target === lb) lb.close(); });
  lb.addEventListener('close', function () { if (opener) opener.focus(); });
  lb.addEventListener('keydown', function (e) {
    if (e.key === 'ArrowRight') { e.preventDefault(); show(cur + 1); }
    else if (e.key === 'ArrowLeft') { e.preventDefault(); show(cur - 1); }
  });
  var sx = null;
  lb.addEventListener('touchstart', function (e) { sx = e.touches[0].clientX; }, { passive: true });
  lb.addEventListener('touchend', function (e) { if (sx === null) return; var dx = e.changedTouches[0].clientX - sx; if (Math.abs(dx) > 50) show(cur + (dx < 0 ? 1 : -1)); sx = null; });

  /* ------------------------------------------------------------ init */
  applyLang(lang, false);
})();
