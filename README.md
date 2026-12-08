# 🔋 BatteryBuddy

Kablosuz cihazlarınızın pil seviyelerini gösteren şirin bir Windows masaüstü uygulaması.

![Windows](https://img.shields.io/badge/Windows-0078D6?style=flat&logo=windows&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.8+-3776AB?style=flat&logo=python&logoColor=white)

## ✨ Özellikler

- 🖱️ Fare, klavye, kulaklık ve gamepad pil seviyelerini gösterir
- 🎨 Karanlık temalı, animasyonlu şirin arayüz
- 🔄 Her 30 saniyede otomatik güncelleme
- 📌 System tray desteği - arka planda çalışır
- 🏷️ Bilinen marka isimlerini otomatik tanır (Razer, Logitech, Corsair...)
- 🇹🇷 Türkçe arayüz

## 📸 Ekran Görüntüsü

Uygulama, bağlı kablosuz cihazlarınızı kartlar halinde gösterir. Her kartta cihaz ikonu, ismi, türü ve pil seviyesi animasyonlu bir çubukla görüntülenir.

## 🚀 Kurulum

```bash
# Depoyu klonlayın
git clone https://github.com/omurefeguclu/BatteryBuddy.git
cd BatteryBuddy

# Bağımlılıkları yükleyin
pip install -r requirements.txt

# Uygulamayı çalıştırın
python main.py
```

## 📋 Gereksinimler

- Windows 10/11
- Python 3.8+
- WebView2 Runtime (Windows 11'de varsayılan olarak yüklü)

## 🛠️ Nasıl Çalışır

Uygulama Windows PnP (Plug and Play) API'sini kullanarak bağlı kablosuz cihazları tespit eder ve `DEVPKEY_Device_BatteryLevel` özelliğini okuyarak pil seviyelerini alır.

> **Not:** Bazı 2.4GHz dongle cihazları pil seviyesini Windows'a raporlamayabilir. Bu durumda cihaz listede görünür ancak pil bilgisi "Pil bilgisi yok" olarak gösterilir.

## 🎨 Desteklenen Cihaz Türleri

| İkon | Tür | Açıklama |
|------|-----|----------|
| 🖱️ | Fare | Kablosuz fareler |
| ⌨️ | Klavye | Kablosuz klavyeler |
| 🎧 | Kulaklık | Bluetooth/kablosuz kulaklıklar |
| 🎮 | Oyun Kolu | Kablosuz gamepadler |
| 🔌 | Çevre Birimi | Diğer kablosuz cihazlar |

## 📄 Lisans

MIT License
