# 🔋 BatteryBuddy

Kablosuz cihazlarınızın pil seviyelerini gösteren şirin bir Windows masaüstü uygulaması.

![Windows](https://img.shields.io/badge/Windows-0078D6?style=flat&logo=windows&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.9+-3776AB?style=flat&logo=python&logoColor=white)

## ✨ Özellikler

- 🖱️ 2.4GHz dongle ile bağlanan Compx çipli farelerin (yüzde + voltaj) ve klavyelerin pilini okur
- 💤 Fare uykudayken son okunan değeri ve ne zaman okunduğunu gösterir
- 🎯 Farenin %5'lik adımlarla bildirdiği değeri voltajdan 1'er 1'er inceltir. Voltaj→yüzde eğrisi farenin kendi adımlarından öğrenilir; tahmin farenin değerinin üstüne çıkmaz, bir adım altına inmez. Yeterli veri olana kadar ve şarjdan sonraki 10 dakika farenin kendi değeri gösterilir. Karşılaştırma için `%LOCALAPPDATA%\BatteryBuddy\voltage_log.csv` tutulur.
- 🎧 Razer Barracuda X (2022, alıcı 1532:0552) kulaklığın pilini ve şarj kablosu durumunu okur; alıcıyı sürekli dinler, açma/kapama ve şarja takma anında görünür
- 🎮 Oyun kollarını otomatik algılar: DualSense / DualShock 4 (yüzde + şarj durumu), Xbox / XInput kumandalar (yaklaşık seviye)
- 🎧 Bluetooth cihazların Windows'a bildirdiği pil seviyesini de gösterir
- 📌 Görev çubuğunda, saatin solunda o an bağlı her cihaz için renkli simge + pil yüzdesi (şarjdayken sarı ve yanıp sönen ⚡). Kapanan kulaklık kaybolur, bağlanan cihaz gelir; uyuyan fare/klavye son değeriyle kalır (uykuda pil harcamaz, uyanınca 5 sn içinde güncellenir); pil bildirmeyen oyun kolu yalnızca simgesiyle görünür. Tıklayınca pencere açılır, sağ tıklayınca menü. Tam ekran oyunlarda gizlenir.
- 🎨 Karanlık temalı, animasyonlu arayüz; pencere kapatılınca tray'de çalışmaya devam eder
- 🔄 Her 5 saniyede otomatik güncelleme

> **Not:** Menü için ayrıca tek bir tray ikonu vardır; Windows 11 onu `^` menüsüne saklayabilir, bu normaldir. Pil bilgisi görev çubuğundaki şeritte görünür.

## 🚀 Kurulum

```bash
git clone https://github.com/Berzanu10/BatteryBuddy.git
cd BatteryBuddy
pip install -r requirements.txt
```

Çalıştırmak için `BatteryBuddy.pyw` dosyasına çift tıklayın (terminal penceresi açılmaz) ya da:

```bash
pythonw BatteryBuddy.pyw
```

Çift tıklama hiçbir şey açmıyorsa `.pyw` dosya ilişkilendirmeniz bozuk olabilir. O durumda hedefi `pythonw.exe` (tam yoluyla), argümanı `BatteryBuddy.pyw` olan bir kısayol oluşturun; simge için `assets/icon.ico` kullanılabilir.

### Windows açılışında başlatma

`--tray` argümanıyla pencere açılmadan, yalnızca görev çubuğu şeridiyle başlar. Bunun için *Başlangıç* klasörüne (`Win+R` → `shell:startup`) hedefi şu olan bir kısayol koyun:

```
"<python klasörü>\pythonw.exe" "<repo>\BatteryBuddy.pyw" --tray
```

Kapatmak için kısayolu silmeniz yeterli.

Hata ve durum değişiklikleri `%LOCALAPPDATA%\BatteryBuddy\batterybuddy.log` dosyasına yazılır.

## 📋 Gereksinimler

- Windows 10/11
- Python 3.9+
- WebView2 Runtime (Windows 11'de yüklü gelir)

## 🛠️ Nasıl Çalışır

Cihazlar `hidapi` ile bulunur; isimler ve türler (fare, klavye, kulaklık) cihazın kendi HID tanımlayıcılarından okunur.

**Compx alıcılar (VID `3554`):** Birçok markanın 2.4GHz faresi ve klavyesi Compx alıcı kullanır. Alıcının üretici arayüzüne (usage page `0xFF02`) salt okunur bir pil sorgusu gönderilir: fareler için rapor `0x08` (yüzde + milivolt), klavyeler için rapor `0x13` (yüzde). Klavyede tuş basılıyken sorgu atlanır. Detaylar [`compx.py`](compx.py) dosyasında.

**Bluetooth cihazlar:** Windows'un `DEVPKEY_Device_BatteryLevel` özelliği arka planda okunur.

**Razer Barracuda X (1532:0552):** Uygulama alıcıya **hiç komut göndermez**, yalnızca dinler. Alıcıya komut göndermek (bağlantı kontrolü, pil sorgusu için yönlendirme değişimi) ses ve mikrofonda kesintilerle ve alıcının bir kez tamamen kilitlenmesiyle aynı zamana denk geldiği için kaldırıldı. Alıcı kulaklığın açılıp kapandığını (`E3`), pil yüzdesini (`21`) ve şarj kablosunu (`2A`) değiştikçe kendiliğinden bildirir. Bu yüzden uygulama açıldıktan sonra kulaklık ilk açılıp kapanana ya da yüzde ilk değişene kadar son kaydedilen değerler gösterilir. Protokol notları: [leag/razer-barracuda](https://github.com/leag/razer-barracuda/blob/main/docs/PROTOCOL.md). Detaylar [`razer_headset.py`](razer_headset.py) dosyasında.

> **Not:** Pil bilgisini dışarı vermeyen cihazlar listede "Pil okunamıyor" ya da "Pil bildirmiyor" olarak görünür (örneğin kendini kablolu Xbox 360 kumandası olarak tanıtan 2.4GHz oyun kolları).

## 📄 Lisans

MIT License
