# Analiz

**Analiz** alanı neyin kapladığını gösterir ve temizlik yapmanıza yardım eder. Buradaki her şey yalnızca okur;
tek istisna gereksiz dosyaları silmektir ve bu her zaman önce onay ister.

## Alan {#space}

Sürücülerinizi yan yana karşılaştırmak için **Tüm sürücüler**'i ya da tek bir sürücüyü seçin. Bir klasörün içine
girmek için bloğuna tıklayın; üstteki yol sizi geri götürür.

![Tüm sürücüler](img/analyze-all-drives.png)

**Ağaç haritası** ile **Güneş patlaması** arasında geçiş yapın (iç halka geçerli klasörün öğeleri, dış halka
onların içerikleridir).

![Güneş patlaması](img/analyze-sunburst.png)

Klasör boyutları sağlayıcıdan gelir ve arka planda hesaplanır; grafik kendiliğinden güncellenir. Tüm sürücüler
görünümünde bir hesabın boyutu, kullandığı depolama alanıdır.

## Büyük dosyalar ve gereksiz dosyalar {#large-files-and-junk}

En büyük dosyalarını ve gereksiz dosyalarını listelemek için bir sürücüyü (ya da tüm sürücüleri) bir kez tarayın:
`.DS_Store`, `._*`, Office `~$` kilit dosyaları, `Thumbs.db` ve boş dosyalar. Taranmış tüm sürücülerin sonuçlarını
birlikte görmek için **Tüm sürücüler**'i seçin. Her dosya adı, klasörünü Gezgin'de açar.

![Büyük dosyalar ve gereksiz dosyalar](img/analyze-large-junk.png)

> [!NOTE]
> Gereksiz dosyaları seçip **Sil**'e basın: DrivePinner tam olarak neyin kaldırılacağını gösterir ve güvenlik
> sınırının (Ayarlar › Güvenlik ve taramalar) üzerindeki silmeleri reddeder.

## Kopyalar {#duplicates}

Taranmış tüm sürücülerdeki aynı dosyalar: sağlayıcılar ortak bir hash türü kullanıyorsa aynı içerik (hash), aksi
halde aynı ad ve boyut.

![Kopyalar](img/analyze-duplicates.png)

## Tüm sürücülerde arayın {#search-every-drive}

En az iki harf yazın: sonuçlar, DrivePinner'ın daha önce listelediği klasörlerden anında gelir; **Bulutta ara** ise
çevrimiçi tüm sürücülere de sorar.

![Arama](img/analyze-search.png)
