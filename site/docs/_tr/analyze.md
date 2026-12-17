# Analiz

**Analiz** alanı neyin kapladığını gösterir ve temizlik yapmanıza yardım eder. Siz onaylamadan
hiçbir şey değişmez.

## Alan {#space}

Sürücülerinizi yan yana karşılaştırmak için **Tüm sürücüler**'i ya da tek bir sürücüyü seçin. Bir klasörün içine
girmek için bloğuna tıklayın; üstteki yol sizi geri götürür.

![Tüm sürücüler](img/analyze-all-drives.png)

**Ağaç haritası** ile **Güneş patlaması** arasında geçiş yapın (iç halka geçerli klasörün öğeleri, dış halka
onların içerikleridir).

![Güneş patlaması](img/analyze-sunburst.png)

Klasör boyutları sağlayıcıdan gelir ve arka planda hesaplanır; grafik kendiliğinden güncellenir. Tüm sürücüler
görünümünde bir hesabın boyutu, kullandığı depolama alanıdır.

**Tümü / Diskte / Yalnız çevrimiçi**, bu bilgisayarda gerçekten duranları yalnız sürücüde olanlardan ayırır ve her
birinin toplamını gösterir. *Diskte* yerel dosyalardan ölçülür: offline öğeler ve açtığınız dosyaların geçici
kopyaları. Yalnız bir kısmı okunmuş dosya, buradaki kısmıyla sayılır. Ölçüm başlangıçta ve her 10 dakikada bir
yapılır; yenile düğmesi yenisini başlatır.

## Büyük dosyalar ve gereksiz dosyalar {#large-files-and-junk}

En büyük dosyalarını ve gereksiz dosyalarını listelemek için bir sürücüyü (ya da tüm sürücüleri) bir kez tarayın:
`.DS_Store`, `._*`, Office `~$` kilit dosyaları, `Thumbs.db` ve boş dosyalar. Taranmış tüm sürücülerin sonuçlarını
birlikte görmek için **Tüm sürücüler**'i seçin. Her dosya adı, klasörünü Gezgin'de açar.

![Büyük dosyalar ve gereksiz dosyalar](img/analyze-large-junk.png)

> [!NOTE]
> Gereksiz dosyaları seçip **Sil**'e basın: DrivePinner tam olarak neyin kaldırılacağını gösterir ve güvenlik
> sınırının (Ayarlar › Güvenlik ve taramalar) üzerindeki silmeleri reddeder.

## Kopyalar {#duplicates}

Taranmış tüm sürücülerdeki aynı dosya ve klasörler: sağlayıcılar ortak bir hash türü kullanıyorsa aynı içerik (hash),
aksi halde aynı ad ve boyut. Bir klasör, tam olarak aynı dosyaları içeriyorsa kopya sayılır.

1. **Kalacak kopyayı seçin.** *Kalsın* tüm gruplar için kural koyar: yolu en kısa, en derin klasördeki, en yeni, en
   eski, offline olan ya da güvendiğiniz bir klasördeki. Tek bir grup için farklı seçmek isterseniz kopyaya tıklayın.
2. **Bakın.** Kopyalar klasörü, tarihi ve rozetleriyle yan yana durur. 10 MB'a kadar görsellerin küçük resmi
   kendiliğinden gelir; **Önizle** PDF, Office, video, metin ve klasör içeriğini gösterir. Buluttaki dosyaların
   önizlemesi geçici bir klasöre okunur ve küçük resim dışında bu bilgisayarda kalmaz. Resimler için macOS gerekir.
3. **Diğerlerine ne olacağını seçin.** *Silinsin* ya da aynı sürücüdeki *“_Duplicates” klasörüne taşınsın*; taşımayı
   **Düzenle › Son düzenlemeyi geri al** geri alır.
4. Tek grupta **Diğerlerini kaldır**'a basın ya da birkaçını işaretleyip **İncele**'ye basın.

**Hepsi kalsın** grubu gizler; **Gizlenen grupları göster** geri getirir.

Her değişiklikten hemen önce DrivePinner iki kopyayı da sağlayıcıya yeniden sorar. Biri değişmişse, yoksa ya da
yüklenmeyi bekleyen bir düzenlemesi varsa hiçbir şey kaldırılmaz. Tek seferde güvenlik sınırından fazla dosya silinmez.

![Kopyalar](img/analyze-duplicates.png)

## Tüm sürücülerde arayın {#search-every-drive}

En az iki harf yazın: sonuçlar, DrivePinner'ın daha önce listelediği klasörlerden anında gelir; **Bulutta ara** ise
çevrimiçi tüm sürücülere de sorar.

![Arama](img/analyze-search.png)
