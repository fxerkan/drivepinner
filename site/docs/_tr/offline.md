# Offline dosyalar

Bulut klasörleri tüm dosyaları gösterir, ama bir dosya yalnızca onu açtığınızda indirilir. Bir klasörü **offline
kullanılabilir** yapın; DrivePinner bu Mac'te internetsiz açılan, eksiksiz ve güncel bir kopyasını tutar.

## Bir klasörü offline kullanılabilir yapın {#make-a-folder-available-offline}

1. **Gezgin**'i açıp klasöre gidin (ya da Finder'da klasöre sağ tıklayıp › **Make available offline**).
2. Klasörün yanındaki **Offline yap**'a tıklayın.

![Gezgin](img/explorer-folder.png)

DrivePinner tüm dosyaları arka planda indirir; **Offline** sayfası her öğenin ilerlemesini gösterir.

![Offline](img/offline.png)

- **Offline** (yeşil): her dosya en yeni sürümüyle bu Mac'te.
- **N güncelleniyor** (mavi): bulutta yeni olan ya da değişen dosyalar indiriliyor; bir şey yapmanız gerekmez. İnemeyen
  dosya 5, 10, 20… dakika sonra yeniden denenir.
- **N eksik** (turuncu): bu dosyalar art arda üç kez inemedi ya da sürücü çevrimdışı. Dosyaları sayfa başına 20'şer
  görmek için iki rozetten birine tıklayın. Her
  dosyada **Yeniden indir**, **Yok say** (artık eksik sayılmaz), **Önbellekteki kopyayı sil** (yalnızca eski ya da
  yarım inmiş bir kopya için; yüklenmeyi bekleyen değişiklikleri olan dosyalara asla dokunulmaz), **Konumu aç**
  (Gezgin) ve **Finder'da göster** bulunur. **Tümünü indir** ve **Tümünü yok say** öğenin tüm eksik dosyalarına
  uygulanır; **N yok sayıldı — göster** yok sayılan dosyaları listeler; buradan bir dosyayı yok saymayı bırakabilir
  ya da listeyi temizleyebilirsiniz.
- Geçici ve kilit dosyaları (`~$x.docx`, `.~lock.x#`, `x.tmp.123.ab12`, `.swp`, `.DS_Store`, `._x`) asla eksik
  sayılmaz.
- **Kaldır** öğeyi yeniden yalnız çevrimiçi yapar ve kopyalarını önbellekten hemen siler (yüklenmeyi bekleyen
  değişiklikleri olan dosyalar yüklenene kadar kalır).

### Offline bir klasörün içinde bir klasörü yalnız çevrimiçi tutun {#keep-one-folder-online-only-inside-an-offline-folder}

Offline bir klasörün içindeki bir klasöre ya da dosyaya sağ tıklayıp › **Make online-only** (ya da Gezgin'de yanındaki
**Yalnız çevrimiçi**). Yalnızca o öğe yalnız çevrimiçi olur ve kopyaları önbellekten çıkar; sonradan eklenen dosya ve
klasörler dahil geri kalan her şey offline kalır. İstisnayı geri almak için öğeyi yeniden offline yapın. İstisnalar
`~/.config/drivepinner/excludes.txt` dosyasında tutulur.

**Offline** sayfası bunları **Yalnız çevrimiçi istisnalar** başlığı altında, her birinin içinde bulunduğu offline
klasörle birlikte listeler.

### Açtığınız ama offline yapmadığınız dosyalar {#files-you-opened-but-did-not-make-offline}

Offline olmayan bir dosyayı açmak, DrivePinner'ın önbelleğinde geçici bir kopya bırakır; çoğu zaman yalnız okunan kısmı.
Gezgin bunu **Bu Mac'te** ya da **Kısmen indi · diskteki boyut** olarak gösterir. Bu kopyalar offline dosya değildir:
Finder onları işaretlemez ve **Ayarlar**'daki süre kadar kullanılmazlarsa silinirler. Hemen silmek için dosyanın ya da
klasörün yanındaki **Online-only yap**'a basın; birkaçı için **Seç**'i kullanın. Bulutta hiçbir şey değişmez; offline
dosyalar, açık dosyalar ve yüklenmeyi bekleyen düzenlemeler kalır. **Bu Mac'te** filtresi yalnız bu dosyaları, ne kadar
yer tuttuklarını ve durdukları klasörü gösterir.

### Birçok öğeyi birden değiştirin {#change-many-items-at-once}

**Offline** sayfasında offline öğelerin ve istisnaların yanındaki kutuları işaretleyin (**Tümünü seç** tüm offline
öğeleri seçer; istisnalar başlığındaki kutu tüm istisnaları seçer). Çıkan çubukta işaretli istisnalar için
**Offline yap (N)**, işaretli offline öğeler için **Yalnız çevrimiçi yap (N)** bulunur; ikincisi bir kez daha
tıklamanızı ister.

### Finder'daki rozetler {#badges-in-finder}

- Bir sürücünün kendi klasörü (bağlama noktası ve `~/DrivePinner` içindeki girdisi) **sağlayıcı rozetini** taşır:
  sağlayıcının renginde, beyaz simgeli yuvarlatılmış bir kare (Google Drive üçgeni, OneDrive bulutu, Dropbox kutusu,
  diğer sürücüler için sade bir bulut).
- Offline kullanılabilir yaptığınız öğeler **offline rozetini** taşır: beyaz onay işaretli yeşil bir daire.
- Finder her öğede tek bir rozet gösterir: bir sürücünün kendi klasöründe, sürücünün tamamı offline olsa bile
  sağlayıcı rozeti öncelik kazanır; içindeki klasör ve dosyalar yeşil onay işaretini gösterir.

> [!TIP]
> DrivePinner her gece (Ayarlar › Önbellek ve senkron › Günlük offline tazeleme) offline öğeleri yeniden kontrol
> eder; değişmemiş dosyalar yeniden indirilmez.

## İnternet yokken {#without-internet}

Sürücü bağlıyken ağ kesilirse (Mac uyur, Wi-Fi değişir) klasör **bağlı kalır**: uygulamalar kaydettikleri klasörü
kaybetmez, indirilmiş dosyalar her zamanki gibi açılır, yeni değişiklikler bağlantı gelince yüklenir. Hiç
indirilmemiş bir dosyayı açmak beklemek yerine hata verir.

DrivePinner açılırken sağlayıcıya ulaşılamazsa (ya da bağlama başarısız olursa) sürücünün klasörü **tamamen
indirilmiş dosyaların salt okunur görünümünü** gösterir. Yarım inmiş dosyalar asla boş dosya olarak gösterilmez.
Sağlayıcı yanıt verince yerine bulut klasörü gelir.

## Yalnız çevrimiçi sürücüler {#online-only-drives}

Bir sürücü için **Yalnız çevrimiçi**'yi açın (sürücü ekleme sihirbazında ya da Sürücüler sayfasında); DrivePinner bu
sürücünün offline kopyalarını asla tutmaz — büyük bir iş sürücüsü ya da paylaşılan bir Mac için kullanışlıdır.
Çevrimiçiyken dosyalar yine normal şekilde açılır.

![Sürücüler](img/drives.png)
