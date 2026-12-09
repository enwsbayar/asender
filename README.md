# Asender

Paint your Blender models' textures in Aseprite, live, one face at a time.

**Türkçe aşağıda.**

## What it does

- **Paint in Aseprite:** one button opens the object's texture in Aseprite. If the object has no texture, Asender creates one at 16 to 256 px and sets it up for pixel art (Closest filtering, texture shown in Solid view).
- **Live sync:** every stroke in Aseprite shows up on the model in Blender right away.
- **Face focus:** select faces in Blender's Edit Mode. Aseprite outlines them in yellow and selects them, so you can only paint inside those faces. No more guessing which UV island is which side of the cube.
- **UV guide layer:** every face outline sits on its own `Blender UV` layer in Aseprite. It is never sent back to Blender.
- **Safe saving:** painted textures are packed into the `.blend` file (or written back to their image file) when you save in Blender.

## Requirements

- Blender 4.2 or newer
- Aseprite 1.3 or newer

## Install

1. Build the packages (Windows PowerShell): `./build.ps1`. This makes `dist/asender-blender.zip` and `dist/asender.aseprite-extension`.
2. **Blender:** Edit > Preferences > Get Extensions > the arrow menu > Install from Disk, then pick `asender-blender.zip`.
3. **Aseprite:** Edit > Preferences > Extensions > Add Extension, then pick `asender.aseprite-extension`. Restart Aseprite. When Aseprite asks whether the script may open a network connection, allow it. The connection only goes to `127.0.0.1` (your own computer).

## Use

1. Open Blender and Aseprite. In Blender, press N in the 3D view and open the **Asender** tab. It should say *Aseprite connected*.
2. Select a mesh that has a UV map and press **Paint in Aseprite**.
3. Paint in Aseprite. The model updates after each stroke.
4. Tab into Edit Mode and select faces: they get highlighted and selected in Aseprite.

## Limits in 0.1

- Only frame 1 of the Aseprite sprite is used.
- The face selection in Aseprite is the face's bounding box, which is exact for rectangular UV faces.
- One texture per object (the active material's active image node).

---

# Asender (Türkçe)

Blender'daki modellerinin texture'larını Aseprite'ta, canlı ve yüz yüz boya.

## Ne yapar

- **Aseprite'ta Boya:** Tek tuşla objenin texture'ını Aseprite'ta açar. Texture yoksa 16 ile 256 px arasında yeni bir tane oluşturur ve pixel art için ayarlar (Closest filtre, Solid görünümde texture).
- **Canlı senkron:** Aseprite'taki her fırça darbesi Blender'daki modelde hemen görünür.
- **Yüz odaklama:** Blender'da Edit Mode'da yüz seçersin. Aseprite o yüzleri sarıyla çizer ve seçer, böylece sadece o yüzün içine boyarsın. Küpte "hangi ada hangi yüz" derdi biter.
- **UV rehber katmanı:** Tüm yüz çizgileri Aseprite'ta ayrı bir `Blender UV` katmanında durur. Bu katman Blender'a gönderilmez.
- **Güvenli kayıt:** Blender'da kaydettiğinde boyanan texture'lar `.blend` dosyasına gömülür (ya da kendi resim dosyasına yazılır).

## Gereksinimler

- Blender 4.2 veya üstü
- Aseprite 1.3 veya üstü

## Kurulum

1. Paketleri oluştur (Windows PowerShell): `./build.ps1`. Bu, `dist/asender-blender.zip` ve `dist/asender.aseprite-extension` dosyalarını üretir.
2. **Blender:** Edit > Preferences > Get Extensions > ok menüsü > Install from Disk, sonra `asender-blender.zip` dosyasını seç.
3. **Aseprite:** Edit > Preferences > Extensions > Add Extension, sonra `asender.aseprite-extension` dosyasını seç. Aseprite'ı yeniden başlat. Aseprite, betiğin ağ bağlantısı açmasına izin isterse izin ver. Bağlantı sadece `127.0.0.1` adresine, yani kendi bilgisayarına gider.

## Kullanım

1. Blender'ı ve Aseprite'ı aç. Blender'da 3D görünümde N tuşuna bas ve **Asender** sekmesini aç. *Aseprite connected* yazmalı.
2. UV haritası olan bir mesh seç ve **Paint in Aseprite** tuşuna bas.
3. Aseprite'ta boya. Her fırça darbesinden sonra model güncellenir.
4. Tab ile Edit Mode'a geç ve yüz seç. Seçtiğin yüzler Aseprite'ta işaretlenip seçilir.

## 0.1 sürümünün sınırları

- Aseprite'taki sprite'ın sadece 1. karesi kullanılır.
- Aseprite'taki yüz seçimi, yüzün sınır kutusudur. Dikdörtgen UV yüzlerinde birebir doğrudur.
- Obje başına bir texture (aktif malzemedeki aktif resim node'u).

## Test

`python tests/test_ws.py` (Blender gerekmez).

## License / Lisans

MIT
