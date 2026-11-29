# mer4t-timer

Windows için küçük, her zaman üstte duran bir AFK sayacı.

Bir pencerede tetik tuşuna (varsayılan: Enter) bastığında sayaç o pencereye kilitlenir ve her saniye artar. Aynı pencerede tuşa her basışında sıfırlanır. Belirlediğin süre boyunca tuşa basmazsan uyarı verir ve bu AFK süresini günlüğe yazar.

## Özellikler

- Her zaman üstte duran, sürüklenebilir küçük pencere
- Ayarlanabilir uyarı limiti, saydamlık, koyu/açık tema ve sesli uyarı
- Tetik tuşunu değiştirebilme
- AFK günlüğü: tarih filtresi, günlük özet, CSV'ye aktarma
- Mola planlama ve geri sayım

## Çalıştırma

Python 3.14 ve Windows gerekir.

```powershell
py -3.14 -m pip install -r requirements.txt
py -3.14 deneme.py
```

## Exe oluşturma

```powershell
py -3.14 -m pip install pyinstaller
py -3.14 -m PyInstaller --onefile --noconsole --name mer4t-timer deneme.py
```

Exe, `dist` klasöründe oluşur.

## Veriler

Ayarlar `ayarlar.json`, AFK günlüğü ise `afk_kayitlari.txt` dosyasında tutulur. Bu dosyalar kişiseldir ve depoya eklenmez.
