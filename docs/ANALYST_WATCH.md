# What an analyst checks, and the alarms that come of it

The checklist gone through for every bank, every quarter. No model, no D1, no cost beyond reading R2. It was written on 2027-01-01 because what the analyst looked at had been chosen by eye: fourteen topics, all of them changes. A bank could stand below a legal floor, or slide a little every quarter, and not be named.

```
the base's ratios (ANALYST_BASE.md)  →  questions: what the sources ask, whom it matters to
                                     →  market:    shares and prices among the banks
                                     →  alarms:    limit · level · build-up · jump · combined  →  a page for every bank
                                     →  trial:     the same alarms on past quarters
```

Code in `src/analyst/watch/`, run by `scripts/analyst/watch.py`; `analyst-research.yml` runs it every time and seals the page with the rest. The log gets counts only. It stands beside the agenda and the roots and does not replace them: the agenda ranks what moved earnings and capital, the roots say what is behind it, this asks whether anything is wrong.

## The questions

32 questions, 86 ratios. The wording is the one the page prints.

| Area | Question | Readers | Source |
|---|---|---|---|
| Sermaye | Yasal sınırların üstünde ne kadar yer kaldı? | Banka yönetimi, Yatırımcı, Kredi veren ve derecelendirme, Denetim otoritesi, Strateji ekibi | Bankaların Sermaye Yeterliliği Yönetmeliği; Sermaye Koruma Tamponu Yönetmeliği; EBA/GL/2021/11 |
| Sermaye | BDDK'nın %12 hedefinin altında mı? | Banka yönetimi, Yatırımcı, Kredi veren ve derecelendirme, Denetim otoritesi | BDDK hedef oranı; İş Yatırım banka notları |
| Sermaye | Çekirdek sermaye sessizce eriyor mu? | Banka yönetimi, Yatırımcı, Kredi veren ve derecelendirme, Denetim otoritesi | CAMELS (sermaye); OCC erken uyarı listesi |
| Sermaye | Sermayenin ne kadarı borç? | Yatırımcı, Kredi veren ve derecelendirme, Denetim otoritesi | Fitch ve Moody's sermaye başlıkları |
| Sermaye | Kazandığı para büyümesini taşıyor mu? | Banka yönetimi, Strateji ekibi, Yatırımcı, Kredi veren ve derecelendirme | OCC erken uyarı listesi (varlığın sermayeden hızlı büyümesi) |
| Kredi kalitesi | Takipteki kredi ne kadar ve artıyor mu? | Hepsi | EBA risk tablosu; Moody's; Fitch; CAMELS (aktif kalitesi) |
| Kredi kalitesi | Takibe yeni düşen kredi hızlanıyor mu? | Hepsi | EBA/GL/2021/11 (yeni takip artışı); Fitch Türkiye banka notu; İş Yatırım |
| Kredi kalitesi | Oran, kredi silindiği ya da satıldığı için mi iyi görünüyor? | Yatırımcı, Kredi veren ve derecelendirme, Denetim otoritesi | İş Yatırım banka notları; Moody's |
| Kredi kalitesi | Yakın izlemede biriken var mı? | Banka yönetimi, Yatırımcı, Kredi veren ve derecelendirme, Denetim otoritesi | EBA risk tablosu; sınıflandırma ve karşılık yönetmeliği; Garanti ve İş Yatırım sunumları |
| Kredi kalitesi | Yapılandırılan kredi ne kadar? | Banka yönetimi, Yatırımcı, Kredi veren ve derecelendirme, Denetim otoritesi | EBA risk tablosu (yapılandırma %4 üstü kötü) |
| Kredi kalitesi | Ayrılan karşılık yeter mi? | Banka yönetimi, Yatırımcı, Kredi veren ve derecelendirme, Denetim otoritesi | EBA risk tablosu (karşılık %40 altı kötü); OCC (takip karşılıktan hızlı artıyorsa) |
| Kredi kalitesi | Karşılık gideri kazancın ne kadarını yiyor? | Banka yönetimi, Yatırımcı, Kredi veren ve derecelendirme, Denetim otoritesi | Moody's (karşılık öncesi kârın %50'sini aşması kötü); Fitch |
| Kredi kalitesi | Sorun hangi kredide? | Hepsi | İş Yatırım ve Garanti sunumları (bireysel, kart, ticari ayrımı) |
| Kredi kalitesi | Hangi iş kolunda yoğunlaştı, orada bozulma var mı? | Banka yönetimi, Strateji ekibi, Satış ekipleri, Kredi veren ve derecelendirme, Denetim otoritesi | Basel d330 (yoğunlaşma); Moody's (tek sektör) |
| Büyüme | Kredi piyasadan çok hızlı mı büyüyor? | Hepsi | Moody's (piyasanın 1,5 katı büyüme); Basel d330; Correia, Luck ve Verner (NY Fed SR1117) |
| Büyüme | Risk bilanço dışında mı büyüyor? | Banka yönetimi, Kredi veren ve derecelendirme, Denetim otoritesi, Satış ekipleri | CAMELS (bilanço dışı riskler); Moody's |
| Büyüme | Kendi grubuyla ne kadar iş yapıyor? | Banka yönetimi, Yatırımcı, Kredi veren ve derecelendirme, Denetim otoritesi | 5411 sayılı Kanun md. 49-54; Basel d330 (ilişkili krediler) |
| Kârlılık | Asıl bankacılık işinden kazanıyor mu? | Hepsi | OCC (tek seferlik kazanca ve vergiye dayanan kâr); Basel d330; Fitch |
| Kârlılık | Kârlılık enflasyon ve benzerleri karşısında nerede? | Banka yönetimi, Strateji ekibi, Yatırımcı | EBA risk tablosu; McKinsey (özkaynak kârlılığı) |
| Kârlılık | Marj, swap maliyeti düşülünce ne durumda? | Banka yönetimi, Strateji ekibi, Satış ekipleri, Yatırımcı | İş Yatırım (swapa göre düzeltilmiş marj) |
| Kârlılık | Kârda tek seferlik gelir var mı? | Yatırımcı, Kredi veren ve derecelendirme, Banka yönetimi | OCC erken uyarı listesi; denetçi görüşündeki serbest karşılık notları |
| Kârlılık | Gider gelirden hızlı mı artıyor? | Banka yönetimi, Strateji ekibi, Yatırımcı | EBA risk tablosu; McKinsey (gider/varlık) |
| Kârlılık | Ücret geliri gideri ne kadar karşılıyor? | Banka yönetimi, Strateji ekibi, Satış ekipleri, Yatırımcı | İş Yatırım (ücret/gider); McKinsey (ücret payı) |
| Fonlama ve likidite | Likidite yasal sınırın ne kadar üstünde? | Banka yönetimi, Yatırımcı, Kredi veren ve derecelendirme, Denetim otoritesi | Likidite Karşılama Oranı Yönetmeliği (toplam %100, yabancı para %80); NSFR %100 |
| Fonlama ve likidite | Mevduat dışı ve kısa vadeli paraya bağımlılığı artıyor mu? | Banka yönetimi, Yatırımcı, Kredi veren ve derecelendirme, Denetim otoritesi | Correia, Luck ve Verner (mevduat dışı fonlama); Moody's (piyasa fonlaması); ECB WP1597 |
| Fonlama ve likidite | Dövize ve altına kayış var mı? | Banka yönetimi, Yatırımcı, Kredi veren ve derecelendirme, Denetim otoritesi, Strateji ekibi | Fitch Türkiye sektör notu (döviz mevduat payı) |
| Fonlama ve likidite | Faiz değişince kim kaybeder? | Banka yönetimi, Yatırımcı, Kredi veren ve derecelendirme, Denetim otoritesi | Bankacılık hesaplarından kaynaklanan faiz riski yönetmeliği; CAMELS (piyasa riskine duyarlılık) |
| Pazar | Kredide pay mı kazanıyor, kaybediyor mu? | Banka yönetimi, Strateji ekibi, Satış ekipleri, Yatırımcı | McKinsey küresel bankacılık; rakip analizi kılavuzu (ICBA) |
| Pazar | Mevduatta pay mı kazanıyor, hangi fiyatla? | Banka yönetimi, Strateji ekibi, Satış ekipleri, Yatırımcı | McKinsey küresel bankacılık; rakip analizi kılavuzu (ICBA) |
| Pazar | Hangi üründe hızlanıyor, hangisinden çekiliyor? | Strateji ekibi, Satış ekipleri, Banka yönetimi | Rakip analizi kılavuzu (ICBA); McKinsey (segment büyümesi) |
| Pazar | Ücret gelirinde payı ne yönde? | Strateji ekibi, Satış ekipleri, Yatırımcı | McKinsey (ücret payı) |
| Pazar | Rakiplerden ucuza mı pahalıya mı çalışıyor? | Strateji ekibi, Satış ekipleri, Banka yönetimi | Rakip analizi kılavuzu (ICBA); McKinsey fiyatlama yazısı |

"Satış ekipleri" are the bank's own commercial and sales teams, who ask what rivals do and at what price.

What the same sources ask and the reports do not say is in `CANNOT_SEE` and printed at the end of every page: large customers, whose loans went bad, liquidity within the week, prices by customer, targets, customer numbers, management, market prices.

## The alarms

| Kind | When | Where the number comes from |
|---|---|---|
| limit | below a legal floor; near it | regulation: room over 4.5 / 6 / 8 with the buffers, leverage 3, LCR 100 and 80, NSFR 100. Development and investment banks have no liquidity floor |
| level | a published scale calls it bad | EBA's risk dashboard: bad loans above 8%, restructured above 4%, coverage below 40%, loans over deposits above 150%, leverage below 5% |
| build-up | worse in three of four quarters, and over the year by more than nine in ten such changes | the peer group's own past, twelve quarters |
| jump | worse in one quarter by more than nine in ten such changes | the same |
| combined | ratios that are harmless alone | growth eating the capital room, bad loans outrunning cover, a profit that hides a loss from banking, released provisions, card limits growing while cards sour, share won by price |

- A change counts in full for the bank's own part and at half weight as a whole, as in the agenda. Market shares need to be rarer (19 in 20), because either way is only news.
- On the safe side of twice what is required a move is no alarm: a young bank's 60% capital ratio falls by itself.
- EBA's marks for return on equity and for CET1 under 11% are **not** used: they were made for banks without Türkiye's inflation.
- A bank's buffers are 2.5 where it does not print its whole requirement, so the room shown is the most it can be.
- A share is counted over the banks that reported in all five quarters. A price is held against the peers' median, and only one that stood for two quarters counts: costs of a quarter are divided by two quarter ends, and a balance that swings at the end gives a price nobody paid.
- Moves at least 70% of the banks made come first on the page, as the sector's.
- Weight 1 is a broken floor or a loss from banking, 2 is serious, 3 is to watch. Nothing is cut: 2026Q3 has 0 to 17 alarms a bank.

## Is it right?

**Do the changes last?** Half of the banks set the scale, the other half is judged, both ways. Two quarters later 89% and 90% of the slow slides and 72% of the jumps were still there. For changes of any size it is 83% and 68%, so the alarms are only a little steadier than the rest; what they add is size.

**Do the warnings come true?** Within a year, 2023Q1 to 2025Q3:

| Warning | First half | Second half | Usual |
|---|---|---|---|
| more bad loans (a point more than the median bank) | 2 of 5 | 7 of 15 | 12% and 20% |
| banking turns to a loss | 7 of 19 | 15 of 33 | 11% and 12% |

The two rules were put together from signs the sources name, after each sign had been looked at alone on both halves, so the test is milder than a blind one. Of 72 warnings 31 were right, about three times the usual, and the warning on bad loans misses most of them (9 of 31 had one). The trouble came from ten banks and eight banks: a hint, not a probability.

**What did not hold.** Counting alarms foretells nothing: banks with any alarm in an area did no worse later than banks without. Fast loan growth (Moody's, Basel, the failure literature) and market funding showed nothing dependable in our four years. The literature looks three years ahead at failures; we have neither the years nor the failures. Growth stays on the list as a question, its sentence claims no consequence.

**Against a human reading.** Seven 2026Q3 reports were read page by page and the findings written down before the analyst's output was opened; `GARAN` and `VAKIFK` were drawn by lot after the alarms were built.

| | Findings | Seen before | Seen now (agenda, roots and this list) |
|---|---|---|---|
| ODEA, ING, ALBRK, YKBNK, VAKBN (the rules were written knowing these) | 48 | 15 | 27 |
| GARAN, VAKIFK, first sight | 20 | 6 | 13 |
| GARAN, VAKIFK, after four rules they showed missing | 20 | 6 | 15 |

The list also named things the reader had missed (`YKBNK` housing loans from 25.6 to 69.3 billion TL in a year, `VAKIFK` provisions falling against loans). One reader, who is also the author of the rules: take it as an order of size. Nine of the ten gravest alarms of 2026Q3 were looked up on the report's page and stand there; the tenth report was not at hand.

## What it cannot do

- Facts that are only in a sentence: a chairman who left, an auditor's qualification, capital put into a subsidiary, property partnerships. [The roots](ANALYST_ROOTS.md) list some of these as new sentences.
- It names no cause.
- `ODEA`, `ALNTF` and `COLENDI` lack the closing balance of bad loans for 2026Q3 in the dataset; their shares of restructured and watched loans are taken over the balance sheet's gross loans, and their bad loan ratio has no alarm.
