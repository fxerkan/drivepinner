# Telefon ve yerel ağ erişimi

Aktarımları kontrol etmek, dosyalara göz atmak, onları sağlayıcının sitesinde açmak ya da klasörleri offline
kullanılabilir yapmak için DrivePinner'ı aynı Wi-Fi'daki telefonunuzdan (ya da başka bir bilgisayardan) açın.

## Açın {#turn-it-on}

1. Mac'te **Ayarlar › Telefon ve yerel ağ erişimi**'ni açın.
2. **Yerel ağdan erişime izin ver**'i açın.
3. **Ayarlar › Hesap**'ta (Mac'in kendisinde) bir kullanıcı adı ve parola oluşturun. Diğer cihazlar bununla oturum
   açar.
4. Ya da QR kodunu telefonunuzun kamerasıyla okutun: bağlantı bir gizli anahtar içerir ve telefonda doğrudan oturum
   açar.

![Yerel ağ erişimi](img/lan-settings.png)

Başka bir cihazdan gelen her istek, açık bir oturum (30 gün) ya da gizli bağlantı gerektirir; Mac'in kendi tarayıcısı
hiçbir zaman sormaz. **Oturumu kapat** kenar çubuğunda (telefonda: **Diğer**) ve Ayarlar › Hesap'ta bulunur;
**Parolayı değiştir** diğer tüm cihazlarda oturumu kapatır. **Yeni gizli bağlantı** tüm eski bağlantıları geçersiz
kılar. Parolayı mı unuttunuz: Mac'te `drivepinner reset-account` komutunu çalıştırın ve Ayarlar'da yeni bir hesap
oluşturun.

## Telefonda {#on-the-phone}

<p><img src="img/phone-overview.png" width="300" alt="Telefonda Genel Bakış"> <img src="img/phone-explorer.png" width="300" alt="Telefonda Gezgin"></p>

Sayfa telefona uyum sağlar: altta sekmeler, daha büyük düğmeler, telefonunuz gibi açık ya da koyu tema.

> [!NOTE]
> Bazı şeyler yalnızca Mac'in kendisinde yapılabilir: sürücü eklemek ya da kaldırmak, dosyaları Finder'da göstermek
> ve yeni bir gizli bağlantı oluşturmak.

## WebDAV paylaşımları {#webdav-shares}

**Sürücüler › WebDAV paylaşımları**, bir sürücü klasörünü WebDAV üzerinden sunar; böylece Finder (Git › Sunucuya
Bağlan, ⌘K), iPhone/iPad'deki Dosyalar uygulaması (⋯ › Sunucuya Bağlan) ve çoğu dosya yöneticisi onu bir ağ sürücüsü
gibi açabilir.

1. **Bir klasör seçin…**'e tıklayın, sürücüyü ve klasörü seçin; diğer cihazların dosyaları değiştirmesi
   gerekmiyorsa **Salt okunur**'u açık bırakın, sonra **Paylaş**'a tıklayın.
2. DrivePinner adresi, bir kullanıcı adını ve rastgele bir parolayı gösterir. **Parola yalnızca bir kez
   gösterilir**: parola yöneticinize kaydedin. Parola macOS Anahtar Zinciri'nde tutulur ve bir daha gösterilmez;
   **Yeni parola** başka bir parola oluşturur (eskisi artık çalışmaz).

![WebDAV paylaşımları](img/webdav-shares.png)

- **Telefon ve yerel ağ erişimi** kapalıyken bir paylaşım yalnızca bu Mac'te (`127.0.0.1`) dinler. Yerel ağ
  erişimini açın, paylaşımlara ağınızdaki diğer cihazlardan ulaşılabilir; kapatın, yeniden yalnızca bu Mac'e döner.
- Paylaşımlar yeniden başlatmadan sonra kendiliğinden geri gelir. Çevrimdışı bir sürücünün paylaşımı, sürücü yeniden
  çevrimiçi olduğunda başlar.
- Dosyalar doğrudan buluttan okunur ve buluta yazılır (offline kopya kullanılmaz). **Paylaşımı durdur** paylaşımı
  sonlandırır ve parolasını siler.
- Paylaşımlar telefondan değil, yalnızca Mac'in kendisinde oluşturulabilir.

## Güvenlik {#safety}

- Yalnızca yerel ağınızda çalışır; DrivePinner'a internetten asla ulaşılamaz. WebDAV paylaşımları kendi parolalarıyla
  düz HTTP kullanır: onları güvendiğiniz ağlarda kullanın.
- İhtiyacınız olmadığında kapatın.
