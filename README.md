# mer4t-timer

[![Testler](https://github.com/mer4t/mer4t-timer/actions/workflows/tests.yml/badge.svg)](https://github.com/mer4t/mer4t-timer/actions/workflows/tests.yml)

Windows için küçük, her zaman üstte duran bir AFK sayacı.

Bir yerde tetik tuşuna (varsayılan: Enter) bastığında sayaç o yere kilitlenir ve geçen süreyi sayar. Aynı yerde tuşa her basışında sıfırlanır. Belirlediğin süre boyunca tuşa basmazsan uyarı verir ve bu AFK süresini günlüğe yazar.

## İndirme

En son sürümün exe dosyası [Releases](https://github.com/mer4t/mer4t-timer/releases) sayfasında. Tek dosyadır, kurulum gerektirmez.

> **Windows SmartScreen / antivirüs uyarısı:** Exe dijital olarak imzalı değil ve klavyeyi sistem genelinde dinliyor; bu ikisi bazı antivirüslerin yanlışlıkla uyarı vermesine yol açabilir. Kaynak kod açıktır. İndirdiğin dosyanın değişmediğini, yayındaki `.sha256` dosyasındaki özetle karşılaştırarak doğrulayabilirsin:
>
> ```powershell
> Get-FileHash .\mer4t-timer.exe -Algorithm SHA256
> ```

## Özellikler

**Sayaç**
- İlk basılan yere kilitlenme, üç hassasiyet seviyesiyle (Ayarlar → Takip Ayarları):
  - **Alan** (varsayılan): sadece ilk Enter'a basılan yazı kutusu sayılır
  - **Sekme**: aynı sekme / sohbet / kanal sayılır (başlıktaki bildirim sayaçları yok sayılır)
  - **Pencere**: pencerenin her yeri sayılır

  Yazı kutusu Windows UI Automation ile tanınır. Alanlarını göstermeyen programlarda (çoğu oyun) otomatik olarak sekme seviyesinde çalışır.
- Gerçek geçen süreyle sayım (bilgisayar uykudayken geçen süre de dahil)
- Yönetici olarak çalışan pencerelerde uyarı: Windows bu pencerelerdeki tuşları normal programlara göstermez; sayaç bunu algılar, yanlışlıkla AFK saymaz ve tek tıkla yönetici olarak yeniden başlatılabilir

**Pencere**
- Her zaman üstte duran, sürüklenebilir küçük pencere
- Köşelerden orantılı boyutlandırma (%70–%250): içerik de pencereyle birlikte büyür; başlık çubuğuna çift tıklayınca normal boyuta döner
- **—** butonuyla sistem tepsisine gizleme; tepsi ikonundan geri getirme, duraklatma, ayarlar ve çıkış
- Odak çalmayan bildirimler: AFK uyarısı ve mola mesajları sayacın yanında belirir, yazdığın yere karışmaz
- Koyu/açık tema, saydamlık, ölçekli (yüksek DPI) ekranlarda net görüntü

**Diğer**
- Duraklat/devam kısayolu: **Ctrl+Alt+P**
- Windows açılınca otomatik başlatma (isteğe bağlı)
- AFK günlüğü: tarih filtresi, günlük özet, son 7/14/30 günün grafiği, CSV'ye aktarma
- Gizlilik: pencere başlıklarını günlüğe yazmama seçeneği
- Mola planlama ve geri sayım (program kapanıp açılsa da korunur)
- Tetik tuşunu değiştirebilme, sesli uyarı
- Tüm ayarlar anında uygulanır ve kaydedilir
- Aynı anda tek kopya çalışır

## Kaynak koddan çalıştırma

Python 3.14 ve Windows gerekir.

```powershell
py -3.14 -m pip install -r requirements.txt
py -3.14 main.py
```

## Exe oluşturma

```powershell
py -3.14 -m pip install -r requirements-dev.txt
py -3.14 tools/build.py
```

Exe ve SHA-256 özeti `dist` klasöründe oluşur. Hata ayıklamak için `--console` ekleyebilirsin.

GitHub'a `v3.0` gibi bir etiket gönderildiğinde exe otomatik derlenip [Releases](https://github.com/mer4t/mer4t-timer/releases) sayfasına eklenir:

```powershell
git tag v3.0
git push origin v3.0
```

## Testler

```powershell
py -3.14 -m unittest discover -s tests
```

Testler her gönderimde GitHub Actions'ta da çalışır. Arayüz testleri programı geçici bir klasörde açar; gerçek ayar ve günlük dosyalarına, kayıt defterine ve sistem geneli klavye dinleyicisine dokunmaz.

## Proje yapısı

| Dosya | Görevi |
| --- | --- |
| `main.py` | Başlatıcı (DPI, tek kopya kontrolü) |
| `mer4t_timer/app.py` | Ana pencere ve sayaç mantığı |
| `mer4t_timer/place.py` | Kilitlenilen yerin parmak izi ve eşleştirme |
| `mer4t_timer/focus_reader.py` | Odaklı yazı kutusunu okuyan arka plan thread'i |
| `mer4t_timer/scaling.py` | Köşeden orantılı boyutlandırma ve DPI |
| `mer4t_timer/notifier.py` | Odak çalmayan bildirimler |
| `mer4t_timer/tray.py` | Sistem tepsisi ikonu |
| `mer4t_timer/autostart.py` | Windows açılınca başlatma |
| `mer4t_timer/settings_window.py` | Ayarlar penceresi |
| `mer4t_timer/log_window.py` | AFK günlüğü penceresi |
| `mer4t_timer/chart.py` | Günlük AFK grafiği |
| `mer4t_timer/break_window.py` | Mola penceresi |
| `mer4t_timer/storage.py` | Ayar dosyası ve günlük (arayüzden bağımsız) |
| `mer4t_timer/winutil.py` | Windows işlemleri |
| `mer4t_timer/widgets.py` | Ortak arayüz parçaları |
| `mer4t_timer/config.py` | Sabitler ve temalar |
| `tools/build.py` | Exe derleme |
| `tools/make_icon.py` | Uygulama ikonunu üretir |

## Veriler

Ayarlar ve AFK günlüğü `%APPDATA%\mer4t-timer` klasöründe tutulur (`C:\Users\<kullanıcı>\AppData\Roaming\mer4t-timer`):

- `ayarlar.json`: ayarlar
- `afk_kayitlari.txt`: AFK günlüğü (her satır: `tarih|saat|saniye|pencere`)

Klasöre günlük penceresindeki **📁 Klasörü Aç** butonuyla ulaşılabilir. Exe nereye taşınırsa taşınsın kayıtlar korunur.

Eski sürümler bu dosyaları exe'nin yanında tutuyordu. Yeni sürüm ilk açılışta exe'nin yanındaki dosyaları bu klasöre bir kez taşır; AppData'da zaten aynı isimde dosya varsa üzerine yazmaz.

## Lisans

[MIT](LICENSE)

## Geçmiş

`main` dalındaki ilk commit, `mer4tsayac-1.7.exe` içinden kurtarılan orijinal koddur.
