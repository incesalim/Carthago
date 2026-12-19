# Türkiye bağlam kaydı

**Durum:** ilk sürüm, 2026-12-19. Kayıt dosyası:
[`data/context/turkiye_baglam.json`](../data/context/turkiye_baglam.json).
Biçim testi: [`tests/test_turkiye_baglam.py`](../tests/test_turkiye_baglam.py).

## Ne için

Bir bankacılık serisinde sıçrama gören analistin (insan ya da ileride analist
ajanı) şu soruyu cevaplaması için: **bu hareket bir düzenlemeden, politika
rejiminden ya da şoktan mı geliyor, yoksa bankanın kendi performansından mı?**

Kayıt, 2018'den bugüne Türk bankacılığını etkileyen düzenlemeleri, para
politikası rejimlerini, şokları ve yapısal kırılmaları tarihli olarak tutar;
2018 öncesi için kısa bir arka plan vardır. Her kayıtta kaynak künyesi, hangi
serileri etkilediği ve analist için bir okuma notu bulunur.

Bu bir veri hattı değildir: D1'e yazmaz, sitede gösterilmez, iş akışı yoktur.
Elle düzenlenen, CI'da biçimi denetlenen bir referans dosyasıdır.

## Kaynak kuralı

Kaynaklar **Türkçe asıl metinlerdir** (Salim, 2026-12-19: "Kaynağımız tek
dilli olmalı"). İngilizce sayfa bağlantısı test tarafından reddedilir.

| Kaynak türü | Künye biçimi | Nerede |
|---|---|---|
| `bddk_kurul_karari` | `BDDK Kurul Kararı GG.AA.YYYY, sayı` | `bddk.org.tr/Mevzuat/DokumanGetir/<id>`; liste: *Resmi Gazetede Yayımlanmayan Kurul Kararları* (`/Mevzuat/Liste/56`) |
| `bddk_duyuru` | `BDDK Basın Açıklaması GG.AA.YYYY` | `bddk.org.tr/Duyuru/Detay/<id>`; basın açıklamalarının metni ekli PDF'tedir |
| `resmi_gazete` | `Resmî Gazete GG.AA.YYYY, sayı N: belge` | Resmî Gazete künyesi |
| `tcmb_duyuru` | `TCMB Basın Duyurusu YYYY-NN` | URL, TCMB Türkçe sitesinin o yılın duyuru listesidir |
| `evds` | `EVDS <kod>` | evds3.tcmb.gov.tr |
| `ikincil` | haber veya ikincil yayın | yalnızca birincil metin okunamadığında |
| `yabanci_kurum` | Fed, ECB gibi yabancı kurumun kendi duyurusu | yalnızca küresel olaylarda; asıl dilinde |
| `carthago` | repo belgesi | yalnızca profil ve veri notlarında, verimizin nasıl tutulduğu için |

**Küresel olaylar** aynı kayıtta, aynı biçimde durur; başlıkları "Küresel:" ile
başlar. Bir küresel olay ancak Türk bankacılığına bir aktarım kanalı varsa girer
(dış fonlama maliyeti, sermaye akımı ve kur, enerji/emtia, ihracat talebi) ve
bu geçiş TCMB'nin kendi metninde (PPK özeti) ya da elimizdeki bir seride
(Brent, yabancı DİBS akımı, bankaların dış borcu) görünür. Kararın kendisi
için yabancı kurumun asıl metni, Türkiye'ye etkisi için TCMB'nin metni
kaynaktır; analist notu izlenecek EVDS serilerini adıyla verir. Yeni adaylar
her PPK özetinin "küresel gelişmeler" bölümünden çıkar.

**TCMB notu:** bizim TCMB akışımız (`news_items`, source=tcmb) duyuruları
TCMB'nin İngilizce sitesinden alıyor. TCMB duyuru numaraları iki dilde aynıdır
(ör. ANO2022-36 = Basın Duyurusu 2022-36), bu yüzden kayıt Türkçe duyuru
numarasını ve Türkçe yıl listesini gösterir; içerik bizim akıştaki resmî
metinden okunmuştur ve kayıtta bu not durur. tcmb.gov.tr bulut ortamından
erişilemediği için Türkçe sayfa tek tek açılmadı. Düzenleme akışının Türkçeye
geçirilmesi ayrı bir iştir.

## Şema

Üst düzey alanlar: `schema_version`, `as_of`, `vocabulary`, `profile`,
`regimes`, `policy_rate`, `data_coverage`, `events`. Anahtarlar İngilizce, değerler
Türkçedir.

**`events[]`** (tarihe göre sıralı):

| Alan | Zorunlu | Anlamı |
|---|---|---|
| `id` | evet | `YYYY-AA-GG-kisa-ad`; tarihle başlar, değişmez |
| `date` | evet | kararın/olayın tarihi (ISO) |
| `date_precision` | hayır | `gun` (varsayılan), `ay`, `yil` |
| `effective` | hayır | yürürlük tarihi, karar tarihinden farklıysa |
| `end` | hayır | tedbirin sona erdiği tarih; zincirlerde son adım |
| `kind` | evet | `yasal_cerceve`, `rejim`, `para_politikasi`, `makroihtiyati`, `ihtiyati`, `muhasebe`, `sok`, `kurum`, `istatistik` |
| `issuer` | evet | BDDK, TCMB, Cumhurbaşkanlığı, HMB, SPK, TMSF, TBMM, Piyasa |
| `title`, `summary` | evet | ne oldu; zincirlerde sonraki adımlar karar sayılarıyla |
| `affects` | evet | etkilenen seri etiketleri (`vocabulary.affects`) |
| `analyst_note` | hayır | seriyi okurken neye dikkat edilmeli |
| `sources` | evet | en az bir kaynak; `type`, `ref`, isteğe bağlı `url` |
| `verification` | evet | `dogrulandi` veya `ikincil` |
| `verification_note` | hayır | neyin nereden okunduğu, eksik kalan |
| `related` | hayır | ilgili kayıt veya rejim kimlikleri |

Birbirini izleyen kararlar (ör. SYR kur esnekliği 2020→2025, kart asgari
ödeme, kredi büyüme sınırları) **tek kayıtta zincir** olarak tutulur: kayıt
ilk adımın tarihini taşır, `summary` sonraki adımları sayılarıyla sayar, `end`
son adımı gösterir. Ayrıca ölçülebilir etki yaratan dönüm noktaları (ör. 8
haftalık ölçüme geçiş) ayrı kayıttır.

**`profile[]`**: Türkiye'nin değişmeyen ya da yavaş değişen yapısı, yedi kısa
madde: para politikası çerçevesi, kredi ve mevduatın idari yönlendirilmesi,
muhasebe ve raporlama, dolarizasyon, bankaların dış fonlaması, enerji
bağımlılığı, banka grupları. Her madde kaynaklı ve ilgili olaylara bağlıdır.
Rakam yerine "nereye bakılır" verir; güncel seviyeler seriden okunur. Analist
ajanı genel model bilgisiyle yanlış varsayım yapmasın diye var (ör. bankalar
TMS 29 uyguluyor sanmak).

**`regimes[]`**: 2018-08'den bugüne kesintisiz altı dönem; her biri `start`,
`end` (sonuncusu `null`), `summary` ve `watch` (o dönemde serilerde neye
dikkat edilmeli) taşır. Test, dönemlerin boşluksuz ve çakışmasız olmasını
denetler.

**`policy_rate`**: EVDS `TP.PY.P02.1H` değişiklik tarihleri ve yeni seviye.

**`data_coverage[]`**: Carthago verisinin nereden başladığı (EVDS 2018,
haftalık bülten 2019-11, aylık bülten 2020-01, denetim raporları 2022-Q1, KKM
kalemi 2022-02-14 vb.). Bir serinin başı bir veri kapsamı başlangıcıysa bu
bir olay değildir. Aynı listede birkaç veri notu da var (birimler, sektör
düzeyi faizler, kâr/zarar satır numaraları, null ≠ 0). Güncel kapsam için
[PROJECT_STATE.md](PROJECT_STATE.md) esastır.

## Doğrulama politikası

- **`dogrulandi`**: kaynak kurumun kendi metni okundu: BDDK karar veya duyuru
  PDF'i, Resmî Gazete, TCMB duyurusu ya da EVDS verisi. Bir kayıt `dogrulandi`
  ise en az bir birincil kaynağı olmak zorundadır (test).
- **`ikincil`**: basın, ikincil yayın (ör. alomaliye.com'da yayımlanan karar
  metni) veya genel bilgi. Ağırlıklı olarak 2018–2021 TCMB adımları, atamalar,
  siyasi olaylar ve bizim beslemelerimiz dışındaki kurumların (HMB, SPK, TMSF)
  kararlarıdır.
- Hafızadan kayıt girilmez. Rakamlar (oran, eşik, tutar) yalnızca okunan
  metinden yazılır; okunmayan ayrıntı yazılmaz, `verification_note`'ta
  "ayrıntı özetlenmedi" denir.

77 Türkiye ve 8 küresel kayıt var.

## Bilinen boşluklar

Bu boşluklar bilinçli olarak açık bırakıldı; doldurulduğunda kayıt
güncellenir.

1. **TCMB 2018–2021.** Bizim TCMB akışımız Ocak 2022'de başlıyor. Bu dönemin
   faiz adımları EVDS'ten doğrulandı; zorunlu karşılık (2019 kredi büyümesine
   bağlı ZK), KKM başlangıç tebliği ve atamalar ikincil. TCMB arşivine
   tarayıcıyla erişilerek doğrulanabilir.
2. **BDDK 2018 öncesi** yalnızca başlık. 2018 öncesi arka plan beş kayıtla
   sınırlı (5411, Basel II, TFRS 9 yönetmeliği, KGF 2017, Karar 32).
3. **Resmî Gazete'de yayımlanan BDDK yönetmelik ve tebliğleri** (ör. sermaye
   yeterliliği, karşılıklar, kart yönetmeliği değişiklikleri) BDDK'nın
   *yayımlanmayan kararlar* listesinde yok. Yalnızca basın açıklamalarında
   geçenler kayda girdi. Bizim RG hattımız 2026-11-27'de başladığı için
   geçmişi kapsamıyor.
4. **Beslemelerimiz dışındaki kurumlar:** HMB (KGF, KKM'nin Hazine ayağı),
   SPK (Eylül 2026 fon tasfiyesi), TMSF (mevduat sigortası limiti; önceki
   limit değişiklikleri derlenmedi).
5. **Yalnızca PPK özetinde geçen tedbirler:** 8 haftalık kredi büyüme
   ölçümü (2025-08) PPK özetinden; düzenlemenin kendi metni okunmadı.
6. **Bazı kararların içeriği özetlenmedi:** 10534 (YP net genel pozisyon),
   7930–7932 (2018 kart/tüketici), 2026-11-11 KOBİ dışı ticari sınır. Kayıtta
   işaretli.
7. **Taranmış BDDK kararları:** 2026'daki bazı kurul kararları görüntü PDF'i;
   metin okunamayan karar kayda yalnızca BDDK duyurusu varsa girdi.

## Repo ile çelişki: enflasyon muhasebesi

Repo dokümanlarında bankaların TAS-29 (TMS 29) ile enflasyona göre yeniden
düzenlenmiş tablo verdiği yazıyor: `docs/METRICS.md` (değerleme uyarısı ve
"net parasal pozisyon" satırı), `docs/PROJECT_STATE.md` (değerleme bölümü),
`web/app/lib/valuation.ts` (arayüzde gösterilen uyarı). BDDK ise bankaların
2023, 2024 ve 2025 tablolarında TMS 29 uygulamamasına karar verdi (10744,
11021, 11340; bkz. `2023-12-12-enflasyon-muhasebesi`). Banka tabloları
nominaldir. Bu dokümanların ve arayüz uyarısının düzeltilmesi ayrı bir iştir;
bu kayıt yalnızca çelişkiyi belgeler.

## Analist nasıl kullanır

1. Seride bir kırılma gördüğünde o tarihi kapsayan **rejimi** bul
   (`regimes[].watch`), sonra tarih ±1 çeyrekte ve ilgili `affects`
   etiketinde **olayları** tara.
2. `end` alanı olan kayıtlar geçici tedbirdir: bitişleri de kırılma yaratır
   (ör. 2021-09-30 sınıflama esnekliği, 2026-01-01 SYR esneklikleri).
3. Bir sıçramayı düzenlemeye bağlamadan önce aynı dönemde **tüm sektörde**
   görülüp görülmediğine bak; düzenleme etkisi sektör geneline yayılır, banka
   performansı yayılmaz.
4. Bir kaydı alıntılarken `sources[].ref` künyesini kullan; `ikincil`
   kayıtları kesin olgu gibi sunma.

Kayıt henüz hiçbir koda bağlı değil. Analist V2 araçlarına
(`web/app/lib/analyst/v2/tools.ts`) bağlanması ve `/regulation` sayfasının
buradan beslenmesi sonraki adımlardır.

## Güncelleme prosedürü

TCMB, BDDK ve Resmî Gazete akışları her hafta D1'e geliyor (`news_items`,
`regulation_events`). Yeni bir karar çıktığında:

1. Kararın Türkçe asıl metnini oku (BDDK PDF'i, RG, TCMB duyurusu).
2. Mevcut bir zinciri değiştiriyorsa o kaydın `summary`'sine adımı ekle ve
   gerekirse `end`'i güncelle; yeni bir tedbir ise yeni kayıt aç.
3. Kaynak künyesini ve `verification`'ı yaz; okunmayan ayrıntıyı yazma.
4. `as_of`'u güncelle; `pytest tests/test_turkiye_baglam.py` çalıştır.

Her yıl sonunda (TCMB'nin bir sonraki yılın para politikası metniyle aynı
dönemde) bir gözden geçirme yapılır: açık `end`'li tedbirler, rejim sınırı,
`ikincil` kayıtların birincil metinle doğrulanması.

Önerilen sonraki adım (yapılmadı): yeni TCMB/BDDK karar başlıklarını
kayıttaki künyelerle karşılaştırıp eksik olanları haftalık raporlayan bir
kontrol. Düzenleme akışı şu an Türkçe kaynağa geçiriliyor, kontrol o iş
bittikten sonra yazılmalı.

## BDDK'dan metin almak (bulut ortamı)

`www.bddk.org.tr` ara sertifikayı göndermiyor. Repodaki ara sertifikayla:

```bash
cat ~/.ccr/ca-bundle.crt src/scrapers/_ca/bddk_intermediates.pem > /tmp/bddkca.pem
curl --cacert /tmp/bddkca.pem https://www.bddk.org.tr/Mevzuat/Liste/56
```

Basın açıklamasının metni `Duyuru/Detay/<id>` sayfasındaki
`Duyuru/EkGetir/<id>?ekId=<n>` ekindedir. PDF'ler PyMuPDF ile okunur.
