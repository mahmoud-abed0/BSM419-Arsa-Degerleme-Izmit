# Kullanım kılavuzu — Sayfa 1–4

Uygulama: https://bsm419-arsa-izmit.streamlit.app
Sol menüden sayfa seçilir. Her sayfanın üstünde proje başlığı, öğrenciler, danışman ve yasal uyarı bulunur.
Menüdeki **Çevrimiçi altlık harita (OSM)** anahtarı yalnızca arka plan haritasını açıp kapatır; kapalıyken de
tüm katmanlar ve hesaplar çalışır.

---

## 1. Harita ve değer

Amaç: haritadaki herhangi bir noktanın tahmini arazi değerini (TL/m²) görmek.

1. Sağdaki **Harita katmanı** ile arka planı seçin: *Arazi değeri* (TL/m²), *Fiyat endeksi* (medyan = 100) veya *Yok*.
2. **İlan noktalarını göster** işaretliyken toplanan 304 ilan renkli noktalar olarak görünür:
   yeşil = Ucuz, turuncu = Makul, kırmızı = Pahalı (istenen fiyat / model tahmini, ±%15).
3. Haritada **boş bir yere tıklayın**: tıklanan yere mavi işaret konur ve sağda şunlar görünür:
   - **Birim değer** (TL/m²), **Toplam** (seçili parsel alanı için, milyon TL), **Fiyat endeksi**
   - değer sınıfı, imar ve tapu bilgisi
   - en yakın ilana uzaklık (3 km'den uzaksa "Güven düşük" uyarısı)
   - *Bu konumdaki öznitelikler*: o noktanın yükseklik, NDVI, gece ışığı, uzaklıklar gibi değerleri
4. Bir **ilan noktasına tıklayın**: ilanın mahallesi, imarı, alanı, fiyatı, istenen ve tahmini birim fiyatı,
   oranı ve Ucuz / Makul / Pahalı etiketi görünür. *İlanın tüm bilgileri* ile ayrıntılar açılır.
5. **Parsel özellikleri** bölümünde imar, alan (m²), tapu, emsal ve gabari değiştirilebilir; tıklanan noktanın
   değeri bu parsele göre yeniden hesaplanır.

Lejant haritanın sağ alt köşesindedir.

## 2. Fiyat kontrolü

Amaç: bir arsanın istenen fiyatı makul mü?

1. Sağ üstte **Yeni ilan girin** veya **Toplanan bir ilanı seçin**.
2. **Tolerans (±%)**: Makul aralığın genişliği (varsayılan ±%15).
3. Yeni ilan için: parselin yerine haritada tıklayın veya koordinatı yazın (ör. `40.76612, 29.94023`),
   ardından **İstenen fiyat (TL)**, imar, alan ve tapu girin. Emsal ve gabari isteğe bağlıdır.
4. Sonuç kartı sağ üstte görünür:
   - **Oran** = istenen TL/m² / tahmin TL/m²
   - oran < 1 − tolerans → **Ucuz**, 1 ± tolerans → **Makul**, > 1 + tolerans → **Pahalı**
   - makul fiyat aralığı (TL/m²) ve en yakın ilana uzaklık
5. Toplanan bir ilan seçilirse tahmin, o ilan eğitimden çıkarılarak yapılır (mekânsal çapraz doğrulama);
   böylece model ilanın kendi fiyatını ezberlemiş olmaz.
6. **Sonucu indir (CSV)** ile sonuç kaydedilir.

## 3. İlan arama

Amaç: bütçeye uygun ve değerine göre ucuz ilanları bulmak.

1. **En fazla bütçe (TL)**, **Alan (m²)** aralığı ve **İmar grubu** seçin.
2. İsteğe bağlı: **Mahalle** ve **Fiyat etiketi** (ör. yalnızca Ucuz ve Makul).
3. Uyan ilanlar, istenen / tahmin oranı en düşük olan (en uygun değerli) önce gelecek şekilde sıralanır.
4. İlk 25 ilan haritada numaralı işaretlerle, sağda tablo olarak görünür.
5. **Arama sonuçlarını indir (CSV)**.

## 4. Filtre ve görselleştirme

Amaç: ilanları ve tahmin haritasını imar durumuna ve değer sınıfına göre incelemek.

1. **İmar grubu**, **Değer sınıfı** (tahmin endeksine göre 7 sınıf) ve **Fiyat etiketi** seçin.
2. **İlanları renklendir**: değer sınıfına veya fiyat etiketine göre.
3. **Tahmin ızgarasında yalnızca seçili değer sınıflarını göster** işaretliyse haritada sadece seçili sınıflardaki
   50 m hücreler görünür.
4. Sağda: seçili ilan sayısı, imar grubuna göre medyan birim fiyat (ilan ve tahmin) grafiği ve
   değer sınıfı × fiyat etiketi tablosu.
5. **Filtrelenen ilanları indir (CSV)**.

> Sonuçlar yalnızca yol göstericidir; lisanslı bir değerleme uzmanının resmî ekspertiz raporu yerine geçmez.
