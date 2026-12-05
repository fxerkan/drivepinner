# Kopyalama, taşıma ve karşılaştırma

Dosyaları klasörler ve sürücüler arasında kopyalayın ya da taşıyın — farklı bulutlar arasında bile. İş rclone
üzerinden bulutta yapılır; önce Mac'inize hiçbir şey indirilmez.

## Kopyalama ya da taşıma {#copy-or-move}

1. **Gezgin**'de **Seç**'e tıklayın ve dosyaları ya da klasörleri işaretleyin.
2. **Kopyala…** ya da **Taşı…**'ya tıklayın.

![Seçim](img/copy-move-select.png)

3. Hedef sürücüyü ve klasörü seçip **Buraya kopyala** / **Buraya taşı**'ya tıklayın.

![Hedef](img/copy-move-destination.png)

> [!NOTE]
> Taşıma önce kaynaktan kaç dosya kaldıracağını gösterir ve güvenlik sınırının (Ayarlar › Güvenlik ve taramalar)
> üzerindeyse reddedilir. İlerleme **Etkinlik › İşler**'dedir; süren bir işi oradan iptal edebilirsiniz.

## İki klasörü karşılaştırın {#compare-two-folders}

Gezgin'de tam olarak iki klasör seçip **Karşılaştır**'a tıklayın ya da **Analiz › Karşılaştır**'ı açıp A ve B
klasörlerini seçin (farklı sürücülerde olabilirler). DrivePinner yalnızca A'da olan, yalnızca B'de olan, farklı ve
aynı dosyaları listeler. Hiçbir şey kopyalanmaz ya da silinmez.

![Karşılaştırma](img/compare-result.png)

İki sürücü aynı hash türünü kullanıyorsa dosyalar hash ile, aksi halde boyutla karşılaştırılır.

## Eşitleme işleri {#sync-jobs}

**Sürücüler › Eşitleme işleri** iki klasörü, aynı sürücüde ya da farklı bulutlarda, birbiriyle eşit tutar. **Yeni
eşitleme işi**'ne tıklayın, kaynak ve hedef klasörü seçin, ardından:

- **Mod**
  - **Kopyala**: yeni ve değişen dosyalar kaynaktan hedefe gider; hiçbir şey silinmez.
  - **Yansıt**: hedef, kaynağın birebir kopyası olur — yalnızca hedefte bulunan dosyalar silinir.
  - **Çift yönlü**: iki taraftaki değişiklikler (yeni, değişen ve silinen dosyalar) diğer tarafa gider. İlk
    çalıştırma yalnızca kopyalar: bir tarafta eksik olan dosyalar oraya kopyalanır ve bir dosya farklıysa daha yeni
    sürüm kazanır.
- **Zamanlama**: yalnız elle, her saat (seçtiğiniz dakikada), her gün ya da her hafta belirli bir saatte. Kaçırılan
  çalıştırmalar (Mac uykudaysa ya da kapalıysa), kaçırılan her dilim için değil, Mac geri geldiğinde bir kez
  çalışır.
- **En çok silinecek dosya** (Yansıt) / **En çok silinecek (%)** (Çift yönlü): daha fazlasını silecek bir
  çalıştırma hiçbir şeyi değiştirmeden durur ve **Silme sınırı durdurdu** gösterir.

![Eşitleme işleri](img/sync-jobs.png)

**Önizle** deneme çalıştırması yapar ve bir çalıştırmanın neleri ekleyeceğini, değiştireceğini ve sileceğini
listeler — hiçbir şey değişmez. **Şimdi çalıştır** gerçek bir çalıştırma başlatır; ikisi de ilerlemesini iş
satırında ve **Etkinlik › İşler**'de gösterir, oradan iptal edebilirsiniz. **Geçmiş** her çalıştırmayı (elle ya da
zamanlanmış, önizleme ya da gerçek) sonucuyla listeler. İşin sürücülerinden biri çevrimdışıysa çalıştırma atlanır ve
bir sonraki dilimde yeniden denenir. Başarısız olan ya da silme sınırına takılan zamanlanmış çalıştırmalar bildirim
gönderir.
