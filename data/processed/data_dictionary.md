# Data dictionary — regression_dataset.csv / value_points.gpkg

304 rows, one per listing (parcel). Coordinate system of x, y: EPSG:32635. Sentinel-2 dates: 2026-06-02 – 2026-09-25 (44 scenes on 22 dates, median composite). OSM download: 2026-12-21.

| Column | Unit | Source | Description |
|---|---|---|---|
| point_id | - | Proje | Noktanın kimliği. Gerçek İlan No ve URL GitHub'da değil, raporun özel ekinde. |
| latitude, longitude | derece (WGS84) | Google Maps'ten elle | Parsel merkezinin konumu |
| x, y | m (UTM 35N, EPSG:32635) | latitude/longitude'dan | Projeksiyonlu koordinat |
| unit_tl_m2 | TL/m² | fiyat_tl / m2 | **Hedef (etiket)**: birim fiyat |
| ilan_tarihi | tarih | İlan | İlanın yayın tarihi |
| ilce, mahalle | - | İlan | İlçe ve mahalle |
| fiyat_tl | TL | İlan | İstenen fiyat |
| imar_durumu / imar_grup | kategori | İlan | İlandaki imar durumu ve 5 grup: Konut, Ticari, Sanayi, Tarım, Diğer |
| emsal | oran | İlan (Kaks/Emsal) | Boş = ilanda yok |
| gabari | m | İlan | Boş = ilanda yok veya 'Serbest' |
| m2 | m² | İlan | Parsel alanı |
| tapu_durumu / tapu_grup | kategori | İlan | Müstakil / Hisseli / Diğer |
| konum_dogrulugu | - | Toplayan | Kesin (ilan haritası) veya Yaklaşık (mahalle/sokak) |

## Features from the backend layers (data/layers/features.tif)

| Column | Unit | Source | Date | Resolution | Description |
|---|---|---|---|---|---|
| elevation | m | SRTM GL1 (USGS/SRTMGL1_003) | 2000 | 30 m → 50 m | Yükseklik |
| slope | ° | SRTM GL1 | 2000 | 30 m → 50 m | Eğim |
| ndvi | - | Sentinel-2 L2A | 2026-06-02 – 2026-09-25 (44 scenes on 22 dates, median composite) | 10 m → 50 m, 500 m ort. | Bitki örtüsü indeksi |
| ndbi | - | Sentinel-2 L2A | 2026-06-02 – 2026-09-25 (44 scenes on 22 dates, median composite) | 20 m → 50 m, 500 m ort. | Yapılaşma indeksi |
| mndwi | - | Sentinel-2 L2A | 2026-06-02 – 2026-09-25 (44 scenes on 22 dates, median composite) | 20 m → 50 m, 500 m ort. | Su indeksi |
| viirs | nW/cm²/sr | VIIRS DNB aylık (VCMSLCFG) | 2025 | ~460 m → 50 m | Gece ışıkları |
| landcover | sınıf | ESA WorldCover v200 | 2021 | 10 m → 50 m (mod) | Arazi örtüsü, 5 gruba toplandı |
| built_share | % | ESA WorldCover v200 | 2021 | 10 m → 50 m, 500 m ort. | Yapılaşmış alan payı |
| built_change | % puan | GHSL GHS-BUILT-S R2023A | 2010→2020 | 100 m → 50 m, 500 m ort. | Yapılaşma değişimi |
| dist_water | m | ESA WorldCover (su sınıfı) | 2021 | 50 m | Su yüzeyine uzaklık (deniz, göl) |
| dist_center | m | OpenStreetMap (place=city|town) | 2026-12-21 | 50 m | Şehir / ilçe merkezine uzaklık |
| dist_road | m | OpenStreetMap (motorway|trunk|primary) | 2026-12-21 | 50 m | Ana yola uzaklık |
| dist_transit | m | OpenStreetMap (tren, tramvay, otogar, iskele) | 2026-12-21 | 50 m | Toplu taşıma durağına uzaklık |
| dist_school | m | OpenStreetMap (amenity=school) | 2026-12-21 | 50 m | Okula uzaklık |
| dist_hospital | m | OpenStreetMap (amenity=hospital) | 2026-12-21 | 50 m | Hastaneye uzaklık |
| dist_park | m | OpenStreetMap (leisure=park) | 2026-12-21 | 50 m | Parka uzaklık |
| dist_coast | m | OpenStreetMap (natural=coastline) | 2026-12-21 | 50 m | Deniz kıyısına uzaklık |
| landcover_grup | kategori | ESA WorldCover | 2021 | 50 m | ağaç, çayır, tarım, yapı, diğer |

Shapefile field names are shortened to 10 characters: unit_tl_m2 → unit_tlm2, ilan_tarihi → ilan_tar, imar_durumu → imar_dur, imar_grup → imar_grp, tapu_durumu → tapu_dur, tapu_grup → tapu_grp, konum_dogrulugu → konum_dog, elevation → elev, built_share → built_shr, built_change → built_chg, dist_water → d_water, dist_center → d_center, dist_road → d_road, dist_transit → d_transit, dist_school → d_school, dist_hospital → d_hosp, dist_park → d_park, dist_coast → d_coast, landcover → landcov, landcover_grup → lc_grup, longitude → lon, latitude → lat.
