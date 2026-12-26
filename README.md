# BAU AVT — Tesla Model Y kaplama mockup'ı

BAU AVT (Bahçeşehir Üniversitesi Alternatif Vasıta Teknolojileri) takım renklerinde bir
**Tesla Model Y kaplama mockup'ı**. Aracın ekranındaki **Paint Shop** (Toybox → Paint Shop → Wraps)
için hazırlandı; takımın görselini araç üzerinde denemek ve sunmak içindir.

> Resmî bir Tesla ürünü değildir; Tesla, Inc. ile bağlantısı yoktur.
> *Unofficial BAU AVT team livery mockup for the Tesla Model Y Paint Shop (custom wraps).*

<p align="center">
  <img src="docs/model-y-2023-on-sol.jpg" width="32%" alt="Model Y 2023 — önden sol">
  <img src="docs/model-y-2023-on-sag.jpg" width="32%" alt="Model Y 2023 — önden sağ">
  <img src="docs/model-y-2023-arka-sol.jpg" width="32%" alt="Model Y 2023 — arkadan sol">
</p>
<p align="center"><sub>Model Y 2023'ün kendi ekranında (Paint Shop) <code>out/modely/BAUAVT.png</code> ile.</sub></p>

<details><summary>Düz şablon önizlemesi</summary>

![Model Y 2020–2024 şablon önizlemesi](out/modely/onizleme.png)

</details>

## Tasarım

- **Renkler:** AVT laciverti `#0B1F3A` / `#050D1A`, logo kırmızısı `#FF001B` (koyu ton `#A3020E`), beyaz/gümüş.
- **Kaput:** AVT logosu ve takım üyelerinin soyadları (Space Grotesk), aracın önünden okunacak yönde.
- **Yanlar:** logodaki kıvrımdan gelen kırmızı şerit ve beyaz çizgi; panel geçişlerinde hizalı.
  Ön kapılarda "AVT – Alternatif Vasıta Teknolojileri" logosu, çamurluklarda şimşek.
- **Arka:** bagaj kapağında AVT logosu (plaka yuvasının üstünde), kırmızı tampon.

## Dosyalar

| Klasör | Araç |
|---|---|
| [`out/modely/`](out/modely/) | Model Y 2020–2024 |
| [`out/modely-2025-base/`](out/modely-2025-base/) | Model Y 2025+ (Juniper, standart) |

Her klasörde:

- `BAUAVT.png` — araca yüklenecek dosya (1024×1024, < 1 MB)
- `BAUAVT-4096.png` — sunum için 4× çözünürlük
- `BAUAVT.svg` — vektör kaynak
- `onizleme.png` — şablon çizgileriyle önizleme

`docs/` klasöründe aracın ekranından alınmış görüntüler var.

Doğru modelin dosyasını kullanın; 2025 dosyası 2020–2024 kasaya oturmaz (ve tersi).
Premium, Performance ve Model Y L şablonları farklıdır, şimdilik desteklenmiyor.

## Araca yükleme

1. USB belleği **exFAT** veya **FAT32** biçimlendirin (NTFS desteklenmez).
2. Kök dizinde `Wraps` klasörü açıp `BAUAVT.png` dosyasını içine koyun.
   Bellekte harita/yazılım güncelleme dosyası olmasın.
3. Araçta **Toybox → Paint Shop → Wraps** sekmesinden seçin.

Tesla uygulaması 4.59+ ile **Creations → Wrap → Upload** üzerinden de yüklenebilir.

Bu bir ekran mockup'ıdır, baskı dosyası değildir; gerçek folyo kaplama için kaplamacının
ölçtüğü panel kalıplarıyla yeniden hazırlanması gerekir.

## Yeniden üretme

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
npm install playwright && npx playwright install chromium
.venv/bin/python build.py            # tüm modeller, ya da: build.py modely
```

Tesla'nın şablonları bu depoda tutulmaz; ilk derlemede
[teslamotors/custom-wraps](https://github.com/teslamotors/custom-wraps) deposundan indirilir.
Farklı bir Playwright/Chromium kullanmak için `PW_MODULE` ve `PW_CHROME` ortam değişkenleri.

## Lisans

Kod MIT. AVT logosu, kaplama görselleri ve takım isimleri © BAU AVT; kendi aracınızda kullanabilirsiniz.
Space Grotesk yazı tipi SIL OFL 1.1. Ayrıntılar: [LICENSE](LICENSE).
