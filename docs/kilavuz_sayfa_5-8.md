# Kullanım kılavuzu — Sayfa 5–8

Uygulama: https://bsm419-arsa-izmit.streamlit.app
Sol menüden sayfa seçilir. Her sayfanın üstünde proje başlığı, öğrenciler, danışman ve yasal uyarı bulunur.

---

## 5. Senaryolar

Amaç: "ne olurdu?" sorularını test etmek. İki senaryo vardır.

### a) Emsal değişikliği
1. Bir **ilan** seçin ve **Yeni emsal** değerini ayarlayın.
2. Önce / sonra tahmini birim değer (TL/m²), yüzde değişim ve parsel toplamındaki fark görünür.
3. **Tüm alan** bölümünde standart konut parselinin emsalini değiştirip **Haritayı yeniden hesapla**'ya basın:
   bütün ızgara yeniden tahmin edilir; medyan değişim, %5–%95 aralığı ve yeni medyan değer görünür.
4. Not: ağaç modelleri eğitim verisindeki aralığın dışına çıkamaz; çok yüksek emsal değerlerinde etki sabitlenir.

### b) Yeni toplu taşıma istasyonu / park / okul / hastane
1. **Eklenecek tesis** türünü ve **Değişimi göster (km yarıçap)** değerini seçin.
2. Haritada tesisin yerine tıklayın (kırmızı yıldız ve yarıçap çemberi görünür), sonra **Senaryoyu çalıştır**.
3. Uygulama uzaklık katmanını kendi arka ucunda yeniden hesaplar (yeni uzaklık = min(eski uzaklık,
   yeni tesise uzaklık)) ve değerleri yeniden tahmin eder.
4. Sonuçlar:
   - haritada değişim katmanı: sarı ≈ +%1, turuncu ≈ +%5, kırmızı ≥ +%15, mavi = azalış
   - **Etkilenen hücre**, yarıçap içinde **ortalama değişim**, **en büyük artış**, yarıçap içindeki **ilan sayısı**
   - etkilenen ilanların önce / sonra tablosu ve **CSV indirme**

## 6. Fiyat endeksi haritası

Amaç: her 50 m hücrenin değerini çalışma alanı medyanına göre görmek (medyan = 100).

1. Harita 7 sınıfla gösterilir: Çok düşük (0–50) … En yüksek (> 800). Lejant haritanın sağ altındadır.
2. **Endeks özeti**: medyan TL/m², kullanılan model ve standart parsel (imar, m², tapu).
3. Haritada bir hücreye tıklayın: o hücrenin endeksi ve sınıfı görünür.
4. **Mahallelere göre medyan endeks**: en az 3 ilanı olan mahallelerin grafiği ve tablosu
   (medyan endeks, medyan ilan TL/m², standart parsel TL/m²).
5. **Endeks haritasını indir (GeoTIFF)** — CBS yazılımlarında (QGIS, ArcGIS) açılabilir.

## 7. Veri yükleme ve eğitim

Amaç: yeni ilanlarla modeli güncellemek.

1. Üstte etkin model, eğitim ilanı sayısı, mekânsal CV R² / RMSE ve **sürüm geçmişi** tablosu bulunur.
2. **1. Şablonu indirin**: `yeni_ilan_sablonu.csv`.
   Gerekli sütunlar: `latitude, longitude, imar_durumu, m2, fiyat_tl`.
   İsteğe bağlı: `ilan_tarihi, ilce, mahalle, kaks_emsal, gabari, tapu_durumu`.
   GeoJSON da kabul edilir (Point geometri + aynı özellikler).
   Dosyada öznitelik sütunları da varsa (ör. `ndvi`, `dist_park`), uygulamanın hesapladığı değerlerin yerine
   kullanılır (öznitelik verisi güncellemesi).
3. **2. Dosyayı yükleyin**: dosya kontrol edilir; eksik sütun varsa hangi sütunların gerektiği yazılır, hatalı
   satırlar satır numarasıyla listelenir (enlem/boylam boş veya sayı değil, koordinat İzmit çevresi dışında,
   m² veya fiyat boş / 0, imar durumu boş, birim fiyat 50–250.000 TL/m² dışında, konum su üzerinde).
4. **3. Modeli güncelleyin**: geçerli satırlar eğitim verisine eklenir, model aynı parametrelerle yeniden eğitilir,
   mekânsal CV ile değerlendirilir, harita ve endeks yeniden üretilir.
5. Sonuçta **güncelleme öncesi ve sonrası** doğruluk (CV R², RMSE, MAE, MdAPE), yeni **model sürümü** ve tarihi
   görünür. **Sürüm değiştir** ile önceki bir sürüme dönülebilir.
6. Not: Streamlit Community Cloud'da yüklenen dosyalar uygulama yeniden başlatılınca silinir; kalıcı güncelleme
   için yeni ilanlar depoya eklenip `python run_all.py` çalıştırılır.

## 8. Model ve indirmeler

1. Etkin model, eğitim tarihi ve ilan sayısı.
2. **Modellerin karşılaştırılması**: Ridge, Random Forest, XGBoost ve LightGBM için mekânsal blok CV ve bağımsız
   test bloklarında R², RMSE, MAE, MdAPE.
3. Global **Moran's I**, **SHAP** grafikleri, gözlenen–tahmin grafiği ve **LISA** haritası.
4. **İndirmeler**: ilanlar + tahminler (CSV), arazi değeri ve endeks haritaları (GeoTIFF),
   model karşılaştırma tablosu (CSV), `value_points.geojson`.

> Sonuçlar yalnızca yol göstericidir; lisanslı bir değerleme uzmanının resmî ekspertiz raporu yerine geçmez.
