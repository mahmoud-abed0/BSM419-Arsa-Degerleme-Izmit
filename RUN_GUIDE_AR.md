# دليل تشغيل المشروع خطوة بخطوة (بالعربي)

**مشروع تقييم الأراضي في İzmit / Kocaeli (مادة BSM419)**

الترتيب مهم. الخطوات **1 و2 و3** يمكن عملها في نفس الوقت، لأن كل واحد منكم يجمع إعلاناته.

---

## 0. التجهيز (مرة واحدة)
1. فكّ الملف `Arsa_Degerleme_Izmit.zip` في مكان قصير، مثل `D:\Arsa_Degerleme_Izmit`.
2. في VS Code اختر **File → Open Folder** وافتح هذا المجلد.
3. افتح Terminal (PowerShell)، واكتب الأوامر التالية **من داخل المجلد**:
```powershell
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## 1. تجربة كل شيء ببيانات تجريبية (DEMO) قبل البيانات الحقيقية
```powershell
python tools/make_demo_data.py
python run_all.py
streamlit run app/streamlit_app.py
```
- يفتح الموقع في المتصفح، وفي أعلاه **شريط أحمر DEMO**. هذا طبيعي، لأن البيانات **مُخترعة**.
- جرّب الصفحات. **لا تستعمل أي رقم أو صورة من DEMO في التقرير.**
- لإيقاف الموقع: اضغط **Ctrl+C** في Terminal.

## 2. إكمال الإعلانات (الثلاثة) بأداة `tools/ilan_tamamlama.html`
- **افتح الأداة** بالنقر مرتين، واختر ملف الإعلانات `Kocaeli_Izmit_Listings_Master_300_1.xlsx`، واختر **اسمك** من قائمة **Ben**. يظهر لكل واحد 100 إعلان من أحيائه.
- **لكل إعلان:**
  1. اضغط **İlanı bul** وافتح الإعلان.
  2. انسخ **الرابط ونص صندوق المعلومات (İlan No … Takas) والإحداثيات**، والصقها في المربع رقم 2، فتمتلئ الخانات وحدها.
  3. اختر **Kesin** أو **Yaklaşık**، ثم اضغط **Ctrl+Enter**.
- **الإعلان المحذوف من الموقع:** اضغط **İlan kaldırılmış**.
- **كل 20 إعلاناً تقريباً** اضغط **Excel olarak kaydet**. الملف `ilanlar_<الاسم>.xlsx` في Downloads هو النسخة الاحتياطية.
- **ممنوع تسجيل اسم البائع أو رقم هاتفه.**
- **في النهاية ضعوا الملفات الثلاثة** (`ilanlar_mahmoud.xlsx` و`ilanlar_ahmad.xlsx` و`ilanlar_faizullah.xlsx`) في `data\raw\listings\`.
- **الهدف:** 300 إعلان أو أكثر بعد التنظيف. إذا كان كثير من الإعلانات محذوفاً من الموقع، أضيفوا بدلها.

## 3. Google Earth Engine
1. الصق `gee/izmit_arsa_features_gee.js` في **code.earthengine.google.com**، ثم اضغط **Run**.
2. **من Console:** انسخ تاريخ أول صورة وآخر صورة Sentinel-2، وضعهما في `config.py` في السطر:
   `S2_DATES = "2026-06-03 – 2026-09-28 (34 scenes, median composite)"`
3. **من Tasks:** شغّل **التصديرين**.
4. من Google Drive (مجلد `Arsa_Izmit`) نزّل الملفين، وضعهما في `data\layers\`:
   - `Izmit_RS_Stack.tif`
   - `Izmit_S2_RGB.tif`

   **حدود İzmit** لا تأتي من GEE: تُنزَّل من OpenStreetMap تلقائياً في الخطوة 4.

⚠️ **قبل الخطوة 4:** احذف بيانات DEMO. الأمر يحذف **فقط** ملفات DEMO ويُبقي ملفات GEE الحقيقية:
```powershell
python tools/make_demo_data.py --clean
```

## 4. التشغيل على البيانات الحقيقية
```powershell
python run_all.py
```
- **الخطوة 2** (OpenStreetMap وحدود İzmit) تحتاج إنترنت، وتأخذ بضع دقائق مرة واحدة فقط.
- **انظر إلى النتائج المطبوعة:**
  - عدد الإعلانات بعد التنظيف: **يجب أن يكون 300 أو أكثر**.
  - Moran's I.
  - جدول النماذج.
- **إذا ظهر تحذير** أن العدد أقل من 300، فاجمعوا إعلانات أكثر وأعيدوا الخطوة.
- الإعلانات المحذوفة وسبب حذف كل واحد منها: `results/tables/cleaning_log.csv`.

## 5. الموقع ولقطات الشاشة للتقرير
```powershell
streamlit run app/streamlit_app.py
```
- **خذ لقطة لكل صفحة** وضعها في `report\screenshots\` بهذه الأسماء:
  `01_harita.png` · `02_fiyat_kontrolu.png` · `03_arama.png` · `04_filtre.png` · `05_senaryo.png` · `06_endeks.png` · `07_yukleme.png` · `08_model.png`
- في **صفحة 07** جرّب رفع ملف صغير (من زر القالب) وإعادة التدريب، ليظهر جدول قبل/بعد.
  - **بعد اللقطة** ارجع إلى **v1** من «Sürüm değiştir».
  - **أو** احذف `data\processed\uploaded_listings.csv` وأعد `python run_all.py --skip-osm`.

## 6. التقرير
```powershell
python src/make_report.py
```
**يُنتج ملفين:**
- `report/BSM419_Final_Report_Arsa_Degerleme.docx`: **التقرير**.
- `report/Private_Appendix_Listings.docx`: **الملحق الخاص** فيه أرقام الإعلانات وروابطها. **يُرسل للدكتور فقط، ولا يُرفع على GitHub.**

افتح التقرير واقرأه كله، ثم صدّره PDF من Word.

## 7. GitHub
1. أنشئ **مستودعاً جديداً عاماً (Public)** باسم `BSM419-Arsa-Degerleme-Izmit`، وضع رابطه في `config.py` (`GITHUB_URL`).
2. **ثبّت الإصدارات** حتى يعمل الموقع أونلاين بنفس إصدارات النموذج:
   ```powershell
   python tools/pin_requirements.py
   ```
3. **ارفع المشروع:**
   ```powershell
   git init
   git add .
   git status
   ```
   - **تأكد أن `data/raw` و`data/private` و`Private_Appendix` غير موجودة** في القائمة، فملف `.gitignore` يمنعها.
   ```powershell
   git commit -m "Arsa değerleme sistemi"
   git branch -M main
   git remote add origin https://github.com/mahmoud-abed0/BSM419-Arsa-Degerleme-Izmit.git
   git push -u origin main
   ```
4. **سجل commits لكل عضو (مطلوب):**
   - أضف زميليك من **Settings → Collaborators**.
   - **كل واحد يعمل commit بحسابه** لجزء عمله فعلاً. مثال للتقسيم (غيّروه حسب الواقع):
     - **Mahmoud:** الـ pipeline والنماذج.
     - **Ahmad:** قسم الإعلانات والتنظيف وdata_dictionary، وتدقيق التقرير.
     - **Faizullah:** صفحات الموقع والـ README واللقطات.

## 8. نشر الموقع أونلاين (Streamlit Community Cloud، مجاناً)
1. **share.streamlit.io**، ثم سجّل الدخول بـ GitHub، ثم **Create app**، ثم **Deploy a public app from GitHub**.
2. **الإعدادات:**
   - Repository: `mahmoud-abed0/BSM419-Arsa-Degerleme-Izmit`
   - Branch: `main`
   - Main file path: `app/streamlit_app.py`
3. من **Advanced settings** اختر **Python 3.11**، ثم **Deploy**.
4. **انسخ الرابط** (`https://....streamlit.app`) وضعه في:
   - `config.py` (`APP_URL`)
   - `README.md`

## 9. Zenodo DOI
1. **zenodo.org**، ثم **Log in with GitHub**، ثم من القائمة **GitHub**، وفعّل المستودع (ON).
2. **في GitHub** أنشئ Release من **Releases → Draft a new release**:
   - Tag: `v1.0.0`
   - ثم **Publish**.
3. **Zenodo يأخذ نسخة ويعطي DOI.**
   - ملف `.zenodo.json` يضع أسماءكم الثلاثة كمؤلفين، و**Danışman** في الوصف.
4. **ضع الـ DOI في:**
   - `config.py` (`ZENODO_DOI = "10.5281/zenodo.1234567"`)
   - `README.md`: مكان `XXXXXXX` في الشارة والروابط.
5. **أعد بناء التقرير:**
   ```powershell
   python src/make_report.py
   ```
   ثم:
   ```powershell
   git add .
   git commit -m "DOI and app link"
   git push
   ```

## ما يُسلَّم
1. **التقرير** (PDF/DOCX)، ومعه الملحق الخاص.
2. **رابط GitHub ورقم Zenodo DOI.**
3. **رابط الموقع** على Streamlit.

---

### ملاحظات مهمة
- **لا تشغّل `tools/make_demo_data.py` بعد وضع البيانات الحقيقية**، إلا مع `--clean`.
- **إذا عدّلتم الإعلانات:** أعيدوا `python run_all.py --skip-osm`.
- **كل الأرقام في التقرير تُقرأ من النتائج تلقائياً.** إذا تغيّرت البيانات، أعيدوا `make_report.py`.
