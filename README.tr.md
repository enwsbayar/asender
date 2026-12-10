<p align="center">
  <img src="docs/banner.svg" alt="Asender: Blender ve Aseprite arasında canlı pixel art texture boyama" width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Blender-4.2%2B-f08a3c" alt="Blender 4.2+">
  <img src="https://img.shields.io/badge/Aseprite-1.3%2B-7d6ef0" alt="Aseprite 1.3+">
  <img src="https://img.shields.io/badge/license-MIT-3c9a6e" alt="MIT lisansı">
  <a href="https://youtu.be/ls4khaZbB_4"><img src="https://img.shields.io/badge/YouTube-Tan%C4%B1t%C4%B1m%20Videosu-e62117?logo=youtube&logoColor=white" alt="YouTube'da Tanıtım Videosunu İzle"></a>
</p>

<p align="center">
  <a href="README.md">English</a> | Türkçe
</p>

Asender, Blender ile Aseprite'ı birbirine bağlar. 3D modellerinin texture'larını Aseprite'ta boyarsın, sonucu boyarken modelin üzerinde görürsün.

Açılmış UV haritalarını okumak zordur: basit bir küpte bile hangi adanın hangi yüz olduğu belli değildir. Asender bu tahmin oyununu bitirir. Blender'da bir yüz seçersin, Aseprite texture'ın tam o kısmını işaretler ve boyamayı oraya sınırlar.

<p align="center">
  <img src="docs/workflow.svg" alt="Blender'da yüz seç, Aseprite'ta boya, model canlı güncellenir" width="100%">
</p>

## Tanıtım videosu

<p align="center">
  <a href="https://youtu.be/ls4khaZbB_4">
    <img src="https://img.youtube.com/vi/ls4khaZbB_4/maxresdefault.jpg" alt="Asender tanıtım videosunu YouTube'da izle" width="85%">
  </a>
</p>
<p align="center">
  <a href="https://youtu.be/ls4khaZbB_4">YouTube'da tanıtım videosunu izle</a>
</p>

## Ekran görüntüleri

<table>
  <tr>
    <td width="45%"><img src="docs/blender.jpg" alt="Asender paneli açık Blender, küpün ön yüzü seçili"></td>
    <td width="55%"><img src="docs/aseprite.jpg" alt="Seçili yüzü işaretlenmiş, texture'ın geri kalanı karartılmış Aseprite"></td>
  </tr>
  <tr>
    <td align="center">Blender: Edit Mode'da ön yüz seçili.</td>
    <td align="center">Aseprite: aynı yüz seçili, geri kalanı karartılmış.</td>
  </tr>
</table>

## Özellikler

- **Tek tıkla kurulum.** *Paint in Aseprite* objenin texture'ını Aseprite'ta açar. Objenin texture'ı yoksa Asender 16 ile 256 px arasında yeni bir texture oluşturur, malzemeye bağlar ve pixel art için ayarlar (Closest filtre, Solid görünümde texture).
- **Canlı senkron.** Fırça darbeleri sen boyarken modelde görünür. Blender penceresinin odakta olması gerekmez.
- **Yüz odaklama.** Blender'da Edit Mode'da seçilen yüzler Aseprite'ta da seçilir. Bu yüzlerin pikselleri tamamen görünür kalır, tuvalin geri kalanı karartılır ve boyama seçimle sınırlanır.
- **UV rehber katmanı.** Hiç yüz seçili değilken bütün yüzlerin soluk çizgileri yerleşimi gösterir. Rehber ayrı bir `Blender UV` katmanında durur ve Blender'a hiçbir zaman gönderilmez.
- **Yeni yüzler, bozulmayan UV'ler.** Extrude ile eklenen yüzlere Blender UV haritasında yer açmaz, o yüzden bu yüzler boyanamaz. Asender bunları panelde sayar. *Unwrap New Faces* bu yüzlere texture'da aynı piksel boyutunda, piksel ızgarasına oturan kendi yerlerini verir; daha önce boyadığın yüzler yerinden oynamaz. Texture doluysa *Double Texture Size* tuvali Blender'da ve Aseprite'ta büyütür, boyanmış her piksel yerinde kalır.
- **Renge göre malzeme.** Boyadığın her renk panelde listelenir. Her renk için Matte, Plastic, Metal, Glow, Glass ya da Fabric seçersin ve o rengin her pikseli o malzeme olur. Roughness, metallic, ışık ve şeffaflık haritalarını Asender kendisi üretir ve malzemeye bağlar. *Advanced* her seçimin arkasındaki değerleri gösterir.
- **Güvenli kayıt.** `.blend` dosyasını kaydettiğinde boyanan texture'lar dosyanın içine gömülür. Texture diskten geldiyse kendi resim dosyasına yazılır.
- **Bağımlılık yok.** Saf Python ve Lua. İki program sadece `127.0.0.1` üzerinden WebSocket ile konuşur.

## Gereksinimler

| | En düşük sürüm |
|---|---|
| Blender | 4.2 |
| Aseprite | 1.3 |

Windows'ta Blender 5.3 ve Aseprite 1.3.18 ile geliştirildi ve test edildi.

## Kurulum

1. [Son sürüm](../../releases/latest) sayfasından `asender-blender.zip` ve `asender.aseprite-extension` dosyalarını indir.
2. **Blender:** *Edit > Preferences > Get Extensions* sayfasında sağ üstteki açılır menüden *Install from Disk* seç ve `asender-blender.zip` dosyasını göster.
3. **Aseprite:** *Edit > Preferences > Extensions > Add Extension* ile `asender.aseprite-extension` dosyasını seç. Aseprite'ı yeniden başlat.
4. İlk seferde Aseprite, betiğin ağ bağlantısı açmasına izin ister. İzin ver (*Give full trust*). Bağlantı bilgisayarının dışına çıkmaz.

## Kullanım

1. Blender'ı ve Aseprite'ı aç. Blender'da fareyi 3D görünümün üzerine getir, <kbd>N</kbd> tuşuna bas ve **Asender** sekmesini aç. Sekmede *Aseprite connected* yazar.
2. UV haritası olan bir mesh seç ve **Paint in Aseprite** butonuna tıkla.
3. Aseprite'ta boya. Model sen boyarken güncellenir.
4. Modelin bir kısmına odaklanmak için Blender'da <kbd>Tab</kbd> ile Edit Mode'a geç, <kbd>3</kbd> ile yüz seçimine geç ve yüzlere tıkla. Birden fazla yüz için <kbd>Shift</kbd> tuşunu basılı tut.
5. Renklere malzeme vermek için paneldeki **Materials** bölümünde her rengin yanından birini seç. 3D görünüm sonucu hemen göstermek için *Material Preview*'a geçer.
6. `.blend` dosyasını her zamanki gibi kaydet. Boyanan texture'lar ve malzemeler onunla birlikte kaydedilir.

## Nasıl çalışır

Blender eklentisi `127.0.0.1:34620` üzerinde küçük bir WebSocket sunucusu çalıştırır. Sunucu bir Blender zamanlayıcısıyla kontrol edildiği için arayüzü hiç kilitlemez. Aseprite eklentisi bu sunucuya bağlanır ve Blender yeniden başlarsa kendiliğinden yeniden bağlanır.

| Mesaj | Yön | İçerik |
|---|---|---|
| `OPEN` | Blender'dan Aseprite'a | Texture pikselleri; bağlı sprite'ı açar ya da öne getirir |
| `UV` | Blender'dan Aseprite'a | Piksel koordinatlarında yüz çizgileri ve hangi yüzlerin seçili olduğu |
| `CANVAS` | Blender'dan Aseprite'a | Yeni tuval boyutu; içerik sol üst köşede kalır |
| `IMAGE` | Aseprite'tan Blender'a | Rehber katmanı hariç birleştirilmiş sprite |

Aseprite tuvali saniyede on kez kontrol eder ve sadece değiştiyse gönderir. Web sayfalarından gelen bağlantılar reddedilir.

## Şu anki sınırlar

- Aseprite sprite'ının sadece ilk karesi kullanılır.
- Obje başına bir texture: aktif malzemedeki aktif resim node'u.
- Yüz odaklama güncellemeleri Aseprite'ın geri alma geçmişine eklenir.
- Bir renk her yerde aynı malzemedir. Bir kısmını farklı yapmak için çok az farklı bir ton kullan.
- Aseprite yeniden başlayınca Blender resmi ile Aseprite sprite'ı arasındaki bağ kopar. Yeniden açmak için *Paint in Aseprite* butonuna tekrar tıkla.

## Yol haritası

- Texture'ın yanına `.aseprite` dosyası kaydederek bağı yeniden başlatmalarda korumak
- Yüz odaklamayı Aseprite'ın geri alma geçmişinin dışında tutmak
- Rehberde yüzleri yönlerine göre (üst, ön, yan) renklendirmek
- UV adalarını piksel ızgarasına eşit piksel yoğunluğuyla oturtmak
- Aseprite karelerinden ve tag'lerinden animasyonlu texture
- Obje başına birden fazla malzeme ve texture
- Texture Blender'da değişince Aseprite'a da göndermek

## Kaynaktan derleme

```powershell
./build.ps1
```

Bu komut iki paketi `dist/` klasörüne yazar. Testleri çalıştırmak için:

```powershell
python tests/test_ws.py
blender -b --factory-startup --python tests/test_blender.py
```

## Katkı

Hata bildirimleri ve pull request'ler memnuniyetle karşılanır. Büyük değişiklikler için lütfen önce bir issue aç.

## Lisans

[MIT](LICENSE)
