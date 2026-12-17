<p><img src="../assets/wordmark.svg" width="200" alt="DrivePinner"></p>

# Dosyalarımı Düzenle

**Düzenle**, sürücüleriniz için bir toparlama planı hazırlar ve bir şey yapmadan önce neyin değişeceğini gösterir.
İstediğiniz önerileri işaretleyip **İncele ve uygula**'ya basıp onaylayana kadar hiçbir dosya taşınmaz, birleştirilmez
veya silinmez.

## Öneriler {#suggestions}

Plan [tarama dizininden](analyze.md#large-files-and-junk) oluşturulur; önce sürücülerinizi tarayın.

Her önerinin yanındaki **i** ne olacağını, ne kazanacağınızı, nelere dikkat etmeniz gerektiğini ve nasıl geri
alınacağını anlatır. Başlangıçta yalnız sistem artıkları işaretlidir.

- **Kopyalar**: [Analiz](analyze.md#duplicates) sayfasındaki seçimin aynısı: kalacak kopyayı seçin, önizleyin,
  diğerlerini silin ya da ayırın.
- **Gereksiz ve boş dosyalar**: her tür ve klasör için ayrı öneri: sistem artıkları (`.DS_Store`, `Thumbs.db`), Office
  kilit dosyaları ve boş dosyalar. Listeyi açıp kalmasını istediğiniz dosyanın işaretini kaldırın. Araçların adıyla
  aradığı boş dosyalar (`__init__.py`, `.gitkeep` …) hiç listelenmez; bu arada içerik kazanmış dosyaya dokunulmaz.
- **Dağınık dosyaları sırala**: sürücü kökünde veya İndirilenler/Masaüstü'nde duran dosyalar türlerine göre bir
  klasöre gider (görsel, PDF, kurulum …). *Photos*, *Resimler* gibi var olan bir klasör kullanılır, yoksa yenisi açılır.
  Hiçbir şey sıkıştırılmaz veya silinmez. **Başka klasör…** hedefi değiştirir, tek tek dosyaların işareti kaldırılabilir.
  Taşınan dosyanın yolu değişir; eski yolu kullanan programlar dosyayı bulamaz.
- **Benzer klasörleri birleştir**: `İş` ve `İş (1)`, `Copy of Photos`, `Photos - kopya` … en çok dosya olana
  birleştirilir. İkisinde de farklı içerikle bulunan dosya yerinde kalır, asla üzerine yazılmaz.

## Önce ve sonra {#before-and-after}

Üstteki kart kullanılan alanı, dosya sayısını, kopya israfını, dağınık dosyaları, gereksizleri ve benzer klasörleri
şimdi ve seçili öneriler uygulandıktan sonra karşılaştırır. **Öngörüler** kısayoldur: her
kart kendi listesini ya da tam o dosyaların onayını açar. En büyük dosyalarını listelemek, taşımak veya silmek için bir
dosya türüne ya da *Büyük ve dokunulmamış* kartına tıklayın.

## AI asistan (isteğe bağlı, Mac) {#ai-assistant-optional-mac}

**AI asistan**'ı açarsanız dağınık dosyaların nereye ait olduğunu yerel [Claude Code](https://claude.com/claude-code)
CLI önerir. Yalnız klasör adları, dosya sayıları ve dağınık dosyaların adları gönderilir, dosya içerikleri asla.
Öneriler **AI önerileri** altında seçilmemiş olarak çıkar ve yalnız gerçekten var olan yollar tutulur. AI asla silme önermez.

## Güvenlik {#safety}

- Silmeler **Ayarlar**'daki güvenlik sınırına uyar ve sağlayıcının çöp kutusu varsa oraya gider.
- Dosyalar silinmeden önce sağlayıcıda yeniden kontrol edilir; taramadan sonra değişene dokunulmaz.
- **Son düzenlemeyi geri al** taşınan her dosyayı eski yerine götürür; `_Duplicates` içine ayrılan kopyalar dahil.
- İş arka planda çalışır ve **Etkinlik**'te görünür.
