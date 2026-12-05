# Şifreli klasörler

Şifreli klasör, dosyaları yüklenmeden önce bu Mac'te şifrelenen bir sürücüdür (rclone *crypt*). Bulutta yalnızca
karıştırılmış dosya adları ve içerikler saklanır; Mac'inizde ise normal dosyalar görürsünüz.

## Bir tane oluşturun {#create-one}

1. **Sürücüler**'i açın ve **Şifreli klasör ekle** bölümüne inin.
2. **Saklanacağı yer**: şifreli dosyaları tutacak sürücüyü ve klasörü seçin.
3. **Yeni alt klasör** (isteğe bağlı): bunlar için yeni bir klasör, ör. `Ozel`.
4. Bir **ad**, bu Mac'te bir **klasör** (isteğe bağlı) ve iki kez bir **parola** (en az 8 karakter) girin.
5. **Şifreli sürücü oluştur**'a tıklayın.

![Şifreli klasör](img/encrypted-folder.png)

Yeni sürücü diğer sürücüler gibi görünür ve offline kullanılabilir yapılabilir.

## Parolayı güvende tutun {#keep-the-password-safe}

> [!WARNING]
> Parola olmadan dosyaların şifresi çözülemez — DrivePinner parolayı kurtaramaz. rclone parolayı bu Mac'teki
> `rclone.conf` içinde gizlenmiş olarak tutar; hiçbir zaman gösterilmez ya da kayda geçmez. Parola yöneticinizde
> saklayın.
