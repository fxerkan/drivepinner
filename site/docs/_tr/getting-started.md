# Başlangıç

DrivePinner bulut sürücülerinizi Mac'inizde düz klasörler olarak bağlar (`~/DrivePinner` içinde ve seçtiğiniz her
yerde) ve seçtiğiniz klasörleri offline kullanılabilir tutar. Her şey, yalnızca sizin Mac'inizin açabildiği tek bir
web sayfasından yönetilir.

## 1. DrivePinner'ı açın {#1-open-drivepinner}

Menü çubuğundaki DrivePinner simgesine tıklayıp **DrivePinner'ı aç**'ı seçin ya da bu Mac'teki herhangi bir
tarayıcıda http://127.0.0.1:5590 adresini açın.

![Genel Bakış](img/overview.png)

**Genel Bakış** yukarıdan aşağıya şunları gösterir:

1. **Sürücü ekle** — yeni bir bulut hesabı bağlar (bkz. [Sürücü ekleme](add-drive.md)).
2. Durum satırı: her şey güncel, süren indirmeler ya da ilgilenilmesi gereken bir sürücü.
3. **Sürücüleriniz**: her sürücü için depolama alanını, bu Mac'te tutulanları ve yükleme kuyruğunu gösteren bir kart.
4. Hız, yerel önbellek, offline öğeler, yüklemeler ve sorunlara tek bakışta özet.

## 2. Yolunuzu bulun {#2-find-your-way-around}

Soldaki kenar çubuğu tüm sayfaları listeler: **Gezgin** (tüm sürücülere göz atma), **Offline**, **Etkinlik**,
**Analiz**, **İstatistik**, **Sorunlar**, **Sürücüler** ve **Ayarlar**. DrivePinner sürümü adın altında görünür.

- **Kenar çubuğunu** simgelere **daraltmak** için adın yanındaki panel simgesine tıklayın; bir simgenin üzerine
  gelince adı görünür. DrivePinner seçiminizi hatırlar. Telefonda kenar çubuğunun yerini alttaki sekmeler alır.
- Üstteki **güneş / ay** düğmesi temayı değiştirir: Otomatik, Açık ya da Koyu.
- **TR / EN** dili değiştirir.

![Daraltılmış kenar çubuğu, koyu tema](img/overview-dark-collapsed.png)

## 3. Dosyalarınıza göz atın {#3-browse-your-files}

**Gezgin** tüm sürücüleri gösterir. Birini açıp içinde gezinin — bir klasörü listelemek dosyalarını asla indirmez.

![Gezgin: sürücüler](img/explorer-drives.png)

![Gezgin: bir klasör](img/explorer-folder.png)

- Tablo, liste, simge ve küçük resim görünümleri arasında geçiş yapın.
- Sürücüye, türe, değişiklik tarihine (bugün, bu hafta, bu ay, daha eski) ya da boyuta göre **gruplayın**; bir grubu
  katlamak için başlığına tıklayın. Seçiminiz hatırlanır.
- DrivePinner'ın başka yerlerinde (Offline, Etkinlik, İstatistik, Sorunlar, Analiz, arama sonuçları) gösterilen
  yollar birer bağlantıdır: klasörler Gezgin'de açılır, dosyalar ise vurgulanmış olarak kendi klasörlerinde açılır.
  Yanlarındaki küçük Finder düğmesi öğeyi Finder'da gösterir.

![Bir bağlantıdan açılan dosya vurgulanır](img/explorer-grouped-highlight.png)

## Bant genişliği ve duraklatma {#bandwidth-and-pause}

**Etkinlik**, şu anda yüklenen ve indirilenleri, aktarım geçmişini ve süren işleri gösterir. Hızı sınırlamak için
(örneğin yavaş ya da kotalı bir bağlantıda) üstteki **Hız sınırı** menüsünü kullanın; tüm aktarımları **Devam et**'e
basana kadar durdurmak için **Duraklat**'a basın. Aynı sınır **Ayarlar › rclone › Bant genişliği sınırı**'nda da
bulunur.

![Etkinlik](img/activity.png)

## Sürümler {#versions}

> [!TIP]
> **Ayarlar › Hakkında**, DrivePinner, rclone, FUSE-T, macOS ve Python sürümlerini listeler — bir sorun
> bildirirken bunları ekleyin.

![Hakkında](img/settings-about.png)
