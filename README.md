# Piliçbox Rezervasyon Portalı

PiliçBox restoranı için yerel (internetsiz) çalışan Windows masaüstü sipariş, rezervasyon ve kasa yönetimi uygulaması.

## Öne Çıkan Özellikler
- **Tamamen Yerel Çalışma:** Siparişler (`pilicbox_siparisler.db`), ayarlar (`pilicbox_ayarlar.json`) ve otomatik yedekler (`yedekler/`) yalnızca restoranın kendi POS bilgisayarında saklanır. Bu depoya **asla** müşteri verisi yüklenmez.
- **Hızlı Sipariş ve Rezervasyon:** Tek tık ürün seçimi (sol tık `+1`, sağ tık `-1`), paket servis bölge kurye ücretleri, çift kayıt uyarısı ve teslimat filtreleri.
- **Parçalı Ödeme & Sağ Tık Hızlı İşlem:** Satıra sağ tıklayarak kalan tahsilat, ödeme yöntemi kırılımı (`Nakit` / `Kart` / `IBAN`) ve siparişi tamamlama.
- **Gün Sonu Kasa Kapanış Raporu (Z-Raporu):** Seçili güne göre satış, tahsilat, açık hesaplar, ürün kırılımı ve termal fiş / CSV çıktısı.
- **MutfakPOS Uyumlu Termal Yazdırma:** Perkon ve uyumlu termal yazıcılar için RAW ESC/POS, Windows Sürücü / GDI Kısa Fiş ve TCP/IP 9100 modları ile boş kağıt beslemeden kısa fiş baskısı ve yazıcı tanılama.
- **Uzaktan Güncelleme:** Program içinden `↺ Güncelle` butonuyla bu depodaki `version.json` manifesti üzerinden HTTPS + SHA-256 doğrulamalı 2 saniyelik otomatik güncelleme.

## Kurulum ve Güncelleme
İlk kurulumda `PilicBox_Kurulum_v2.6.exe` paketini çalıştırabilirsiniz. Sonraki sürümler `version.json` ve sürüm etiketleri (`vX.Y.Z`) üzerinden program içindeki **↺ Güncelle** butonuyla otomatik olarak indirilir.

Mevcut kurulumların üzerine kurulduğunda `pilicbox_siparisler.db`, `pilicbox_ayarlar.json` ve `yedekler/` klasörünüz korunur.
