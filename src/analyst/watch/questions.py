"""The questions, where each comes from, and the ratios that answer it.

A question is here because a supervisor, a rating agency, an analyst or a bank's
own management is known to ask it; `source` says which. A fixed number (`floor`,
`level`) is used only where a rule or a published scale gives it. Everything else
is measured against the past of all banks (alarms.py), not set by hand.

The wording is Turkish because the readers are: it goes to the page as it stands.
"""

from __future__ import annotations

from dataclasses import dataclass

READERS = {
    "yonetim": "Banka yönetimi",
    "strateji": "Strateji ekibi",
    "satis": "Satış ekipleri",
    "yatirimci": "Yatırımcı",
    "kredi_veren": "Kredi veren ve derecelendirme",
    "denetim": "Denetim otoritesi",
}
# Development and investment banks take no deposits: the liquidity minimums are zero for them (their own reports say so).
NO_LIQUIDITY_FLOOR = ("TSKB", "EXIM", "KLNMA", "AKTIF", "PASHA", "TAKAS")


@dataclass(frozen=True)
class Watch:
    """One ratio and the ways it can raise an alarm."""

    measure: str
    name: str  # as a reader says it
    bad: int  # +1 a rise is bad, -1 a fall is bad, 0 either way is worth knowing
    floor: float | None = None  # a legal minimum (or maximum where a rise is bad)
    near: float = 0.0  # this close to the floor is an alarm too
    level: float | None = None  # a published scale calls the ratio bad beyond this
    level_by: str = ""  # whose scale
    exempt: tuple[str, ...] = ()
    calm: float | None = None  # on the safe side of this a move is no alarm: twice what is required, or too little to matter
    apart: bool = False  # far outside where the other banks stand is an alarm too, moved or not
    rank: bool = False  # among the worst tenth of banks and worse than a year ago is an alarm too: a slow slide is never a rare change
    twin: str = ""  # a ratio of the same question that says the same: a move is told once


@dataclass(frozen=True)
class Question:
    key: str
    area: str
    ask: str
    readers: tuple[str, ...]
    source: str
    watch: tuple[Watch, ...] = ()
    combined: tuple[str, ...] = ()  # rules of alarms.py that read several ratios together


Q, W = Question, Watch
ALL = tuple(READERS)
RISK = ("yonetim", "yatirimci", "kredi_veren", "denetim")

QUESTIONS = (
    Q("report_itself", "Rapor", "Rapordaki rakamlar bu çeyreğin mi?", RISK + ("strateji",), "Bankanın kendi önceki raporlarıyla karşılaştırma",
      (), ("table_not_renewed", "flow_restated")),
    # capital
    Q("capital_room", "Sermaye", "Yasal sınırların üstünde ne kadar yer kaldı?", RISK + ("strateji",), "Bankaların Sermaye Yeterliliği Yönetmeliği; Sermaye Koruma Tamponu Yönetmeliği; EBA/GL/2021/11",
      (W("capital_headroom", "En yakın sermaye sınırının üstündeki pay", -1, rank=True, calm=7.0, floor=0.0, near=1.0),
       W("leverage_ratio", "Kaldıraç oranı", -1, floor=3.0, near=0.75, level=5.0, level_by="EBA risk tablosu"),
       W("group_headroom", "İştiraklerle birlikte en yakın sermaye sınırının üstündeki pay", -1, calm=7.0, floor=0.0, near=1.0), W("group_leverage", "İştiraklerle birlikte kaldıraç oranı", -1, floor=3.0, near=0.75, twin="leverage_ratio"))),
    Q("capital_target", "Sermaye", "BDDK'nın %12 hedefinin altında mı?", RISK, "BDDK hedef oranı; İş Yatırım banka notları",
      (W("car", "Sermaye yeterliliği oranı", -1, calm=24.0, floor=12.0, near=1.0),)),
    Q("capital_trend", "Sermaye", "Çekirdek sermaye sessizce eriyor mu?", RISK, "CAMELS (sermaye); OCC erken uyarı listesi",
      (W("cet1_ratio", "Çekirdek sermaye oranı", -1, calm=14.0), W("leverage_times", "Varlıkların özkaynağa katı", 1, twin="cet1_ratio"))),
    Q("capital_quality", "Sermaye", "Sermayenin ne kadarı borç?", ("yatirimci", "kredi_veren", "denetim"), "Fitch ve Moody's sermaye başlıkları",
      (W("debt_in_own_funds", "Sermaye içinde borçlanmayla gelen pay", 1, rank=True), W("tier2_points", "Sermaye oranında uzun vadeli borcun payı", -1), W("deferred_tax_to_equity", "Ertelenmiş vergi alacağının özkaynağa oranı", 1, calm=10.0, apart=True),
       W("intangibles_to_equity", "Yazılım ve lisans gibi maddi olmayan varlığın özkaynağa oranı", 1, calm=10.0, apart=True)), ("capital_from_owners",)),
    Q("other_companies", "Sermaye", "Parasının ne kadarı başka şirketlerde ve projelerde?", RISK + ("strateji",), "Moody's ve Fitch (iştiraklere bağlanan sermaye); Basel d330 (bankacılık dışı işler)",
      (W("subsidiaries_to_equity", "Ortaklıklara bağlanan paranın özkaynağa oranı", 1, calm=10.0, apart=True), W("funds_and_projects_to_equity", "Fon, gayrimenkul projesi ve benzeri yatırımların özkaynağa oranı", 1, calm=5.0, apart=True))),
    Q("capital_generation", "Sermaye", "Kazandığı para büyümesini taşıyor mu?", ("yonetim", "strateji", "yatirimci", "kredi_veren"), "OCC erken uyarı listesi (varlığın sermayeden hızlı büyümesi)",
      (W("capital_generation", "Yıllık kârın çekirdek sermayeye oranı", -1), W("growth_over_capital", "Kredi büyümesi ile sermaye büyümesi arasındaki fark", 1), W("rwa_growth_year", "Risk ağırlıklı varlıkların yıllık büyümesi", 1)),
      ("growth_on_thin_capital",)),
    # loans
    Q("npl_stock", "Kredi kalitesi", "Takipteki kredi ne kadar ve artıyor mu?", ALL, "EBA risk tablosu; Moody's; Fitch; CAMELS (aktif kalitesi)",
      (W("npl_ratio_before_exits", "Silinen ve satılanlar geri eklenince takip oranı", 1, rank=True), W("npl_ratio", "Takip oranı", 1, level=8.0, level_by="EBA risk tablosu", twin="npl_ratio_before_exits"))),
    Q("npl_flow", "Kredi kalitesi", "Takibe yeni düşen kredi hızlanıyor mu?", ALL, "EBA/GL/2021/11 (yeni takip artışı); Fitch Türkiye banka notu; İş Yatırım",
      (W("npl_inflow", "Yeni takibe düşen kredinin canlı krediye yıllık oranı", 1, rank=True), W("npl_collection", "Takipten tahsilatın yeni girişe oranı", -1)), ("more_bad_loans_ahead",)),
    Q("npl_exits", "Kredi kalitesi", "Oran, kredi silindiği ya da satıldığı için mi iyi görünüyor?", ("yatirimci", "kredi_veren", "denetim"), "İş Yatırım banka notları; Moody's",
      (W("npl_exits", "Silinen ve satılan kredinin takibe oranı", 1, apart=True),), ("flattered_npl",)),
    Q("watch_loans", "Kredi kalitesi", "Yakın izlemede biriken var mı?", RISK, "EBA risk tablosu; sınıflandırma ve karşılık yönetmeliği; Garanti ve İş Yatırım sunumları",
      (W("stage2_ratio", "Yakın izlemedeki kredi oranı", 1), W("problem_loans", "Yakın izleme ve takip toplamı", 1, rank=True, level=25.0, level_by="EBA yakın izleme ve takip eşiklerinin toplamı", twin="stage2_ratio"))),
    Q("restructured", "Kredi kalitesi", "Yapılandırılan kredi ne kadar?", RISK, "EBA risk tablosu (yapılandırma %4 üstü kötü)",
      (W("restructured_ratio", "Yapılandırılmış kredi oranı", 1, level=4.0, level_by="EBA risk tablosu"), W("npl_restructured_share", "Takipteki kredide daha önce yapılandırılmış olanların payı", 1, calm=10.0))),
    Q("coverage", "Kredi kalitesi", "Ayrılan karşılık yeter mi?", RISK, "EBA risk tablosu (karşılık %40 altı kötü); OCC (takip karşılıktan hızlı artıyorsa)",
      (W("npl_coverage", "Takipteki kredinin karşılık oranı", -1, rank=True, level=40.0, level_by="EBA risk tablosu"), W("npl_to_equity", "Karşılığı ayrılmamış takibin özkaynağa oranı", 1, rank=True, apart=True), W("allowance_to_loans", "Tüm karşılıkların krediye oranı", -1)),
      ("bad_loans_outrun_cover",)),
    Q("credit_cost", "Kredi kalitesi", "Karşılık gideri kazancın ne kadarını yiyor?", RISK, "Moody's (karşılık öncesi kârın %50'sini aşması kötü); Fitch",
      (W("cost_of_risk_ttm", "Kredi maliyeti, son dört çeyrek", 1, rank=True), W("ecl_to_before_provisions", "Karşılık giderinin karşılık öncesi kâra oranı", 1, level=100.0, level_by="kazancın tamamı"))),
    Q("segments", "Kredi kalitesi", "Sorun hangi kredide?", ALL, "İş Yatırım ve Garanti sunumları (bireysel, kart, ticari ayrımı)",
      (W("card_loans_watch_ratio", "Kredi kartlarında yakın izleme oranı", 1, apart=True), W("consumer_loans_watch_ratio", "Tüketici kredilerinde yakın izleme oranı", 1, apart=True), W("export_loans_watch_ratio", "İhracat kredilerinde yakın izleme oranı", 1, apart=True)), ("limits_up_while_cards_sour",)),
    Q("sectors", "Kredi kalitesi", "Hangi iş kolunda yoğunlaştı, orada bozulma var mı?", ("yonetim", "strateji", "satis", "kredi_veren", "denetim"), "Basel d330 (yoğunlaşma); Moody's (tek sektör)",
      tuple(W(f"{s}_stage3", f"{n}: takipteki pay", 1) for s, n in (("construction", "İnşaat"), ("manufacturing", "Sanayi"), ("trade", "Ticaret"), ("energy", "Enerji"), ("tourism", "Turizm"), ("transport", "Ulaştırma"), ("real_estate", "Gayrimenkul"), ("agriculture", "Tarım"))) +
      tuple(W(f"{s}_exposure_share", f"{n}: riskteki pay", 1) for s, n in (("construction", "İnşaat"), ("energy", "Enerji"), ("real_estate", "Gayrimenkul"), ("tourism", "Turizm")))),
    # growth
    Q("growth", "Büyüme", "Kredi piyasadan çok hızlı mı büyüyor?", ALL, "Moody's (piyasanın 1,5 katı büyüme); Basel d330; Correia, Luck ve Verner (NY Fed SR1117)",
      (W("loan_growth_year", "Yıllık kredi büyümesi", 1), W("asset_growth_year", "Yıllık varlık büyümesi", 1, twin="loan_growth_year")), ("outgrows_market",)),
    Q("off_balance", "Büyüme", "Risk bilanço dışında mı büyüyor?", ("yonetim", "kredi_veren", "denetim", "satis"), "CAMELS (bilanço dışı riskler); Moody's",
      (W("guarantee_growth_year", "Teminat mektubu ve benzeri garantilerin yıllık büyümesi", 1), W("derivatives_to_assets", "Türev işlemlerin varlıklara oranı", 1), W("forward_deals_to_assets", "Vadeli alım satım sözlerinin varlıklara oranı", 1, calm=10.0))),
    Q("use_of_money", "Büyüme", "Toplanan para nereye gidiyor?", ("yonetim", "strateji", "satis", "yatirimci"), "Moody's (varlık dağılımı); McKinsey (bilanço kullanımı)",
      (W("cash_share", "Varlıklarda nakit ve Merkez Bankası'nda duran paranın payı", 0), W("financial_sector_loans_share", "Kredilerde banka dışı finans şirketlerinin payı", 0))),
    Q("related", "Büyüme", "Kendi grubuyla ne kadar iş yapıyor?", RISK, "5411 sayılı Kanun md. 49-54; Basel d330 (ilişkili krediler)",
      (W("related_loans_to_own_funds", "Kendi grubuna verdiği kredinin özkaynağa oranı", 1, apart=True), W("related_deposit_share", "Mevduatta kendi grubunun payı", 1, apart=True))),
    # earnings
    Q("core_profit", "Kârlılık", "Asıl bankacılık işinden kazanıyor mu?", ALL, "OCC (tek seferlik kazanca ve vergiye dayanan kâr); Basel d330; Fitch",
      (W("operating_result", "Asıl faaliyet sonucunun özkaynağa oranı", -1, floor=0.0),), ("profit_made_elsewhere", "profit_made_by_tax", "margin_gain_lost", "loss_ahead")),
    Q("cash_earnings", "Kârlılık", "Yazdığı faizi tahsil ediyor mu?", RISK, "CAMELS ve OCC erken uyarı listesi (tahsil edilmeden gelir yazılan faiz)",
      (W("interest_collected", "Gelir yazılan faizin nakit tahsil edilen kısmı, son dört çeyrek", -1, calm=100.0, apart=True),)),
    Q("return", "Kârlılık", "Kârlılık enflasyon ve benzerleri karşısında nerede?", ("yonetim", "strateji", "yatirimci"), "EBA risk tablosu; McKinsey (özkaynak kârlılığı)",
      (W("roe_ttm", "Özkaynak kârlılığı, son dört çeyrek", -1, rank=True), W("roa_ttm", "Varlık kârlılığı, son dört çeyrek", -1, twin="roe_ttm"))),
    Q("margin", "Kârlılık", "Marj, swap maliyeti düşülünce ne durumda?", ("yonetim", "strateji", "satis", "yatirimci"), "İş Yatırım (swapa göre düzeltilmiş marj)",
      (W("nim_with_swaps", "Swap ve kur sonucu dahil marj", -1), W("trading_loss_to_nii", "Ticari zararın net faiz gelirine oranı", 1, rank=True), W("spread_tl", "TL kredi getirisi ile mevduat maliyeti farkı", -1))),
    Q("one_offs", "Kârlılık", "Kârda tek seferlik gelir var mı?", ("yatirimci", "kredi_veren", "yonetim"), "OCC erken uyarı listesi; denetçi görüşündeki serbest karşılık notları",
      (W("other_income_share", "Diğer gelirlerin toplam gelirdeki payı", 1), W("oci_to_equity", "Kâra yazılmayan değer değişimleri", -1)), ("profit_from_released_provisions", "buffer_used_up", "profit_rests_on_other_income")),
    Q("costs", "Kârlılık", "Gider gelirden hızlı mı artıyor?", ("yonetim", "strateji", "yatirimci"), "EBA risk tablosu; McKinsey (gider/varlık)",
      (W("cost_income_ttm", "Gider/gelir oranı, son dört çeyrek", 1, rank=True, level=100.0, level_by="gider gelirin tamamını aşıyor"), W("opex_growth", "Giderin yıllık büyümesi", 1), W("opex_to_assets", "Giderin varlıklara oranı", 1), W("personnel_growth", "Personel giderinin yıllık büyümesi", 1, twin="opex_growth")), ("costs_outrun_income",)),
    Q("fees", "Kârlılık", "Ücret geliri gideri ne kadar karşılıyor?", ("yonetim", "strateji", "satis", "yatirimci"), "İş Yatırım (ücret/gider); McKinsey (ücret payı)",
      (W("fees_cover_costs", "Ücret gelirinin gideri karşılama oranı", -1), W("fees_to_assets", "Ücret gelirinin varlıklara oranı", -1))),
    # funding and liquidity
    Q("liquidity", "Fonlama ve likidite", "Likidite yasal sınırın ne kadar üstünde?", RISK, "Likidite Karşılama Oranı Yönetmeliği (toplam %100, yabancı para %80); NSFR %100",
      (W("lcr", "Likidite karşılama oranı", -1, rank=True, calm=200.0, floor=100.0, near=15.0, exempt=NO_LIQUIDITY_FLOOR), W("lcr_fc", "Döviz likidite karşılama oranı", -1, calm=160.0, floor=80.0, near=15.0, exempt=NO_LIQUIDITY_FLOOR),
       W("nsfr", "Net istikrarlı fonlama oranı", -1, rank=True, calm=200.0, floor=100.0, near=5.0, exempt=NO_LIQUIDITY_FLOOR), W("hqla_to_assets", "Hazır likit varlıkların payı", -1))),
    Q("funding_mix", "Fonlama ve likidite", "Mevduat dışı ve kısa vadeli paraya bağımlılığı artıyor mu?", RISK, "Correia, Luck ve Verner (mevduat dışı fonlama); Moody's (piyasa fonlaması); ECB WP1597",
      (W("market_funding_share", "Mevduat dışı fonlamanın payı", 1, rank=True), W("fc_borrowed_share", "Dövizle borçlanmanın fonlamadaki payı", 1), W("loan_to_deposit", "Kredi/mevduat oranı", 1, level=150.0, level_by="EBA risk tablosu", exempt=NO_LIQUIDITY_FLOOR), W("deposits_within_3m", "Üç ay içinde vadesi gelen mevduatın payı", 1),
       W("borrowings_short_share", "Bankalardan alınan kredide kısa vadelinin payı", 1, calm=25.0), W("wholesale_share", "Büyük müşteri ve bankalardan gelen paranın payı", 1, calm=40.0)),
      ("weak_profit_and_fragile_funding",)),
    Q("fx_funding", "Fonlama ve likidite", "Dövize ve altına kayış var mı?", RISK + ("strateji",), "Fitch Türkiye sektör notu (döviz mevduat payı)",
      (W("fc_deposit_share", "Mevduatta döviz ve altının payı", 1), W("gold_share", "Mevduatta altının payı", 0), W("fx_hedged_gap", "Bilanço içi döviz açığının varlıklara oranı", -1))),
    Q("rate_risk", "Fonlama ve likidite", "Faiz değişince kim kaybeder?", RISK, "Bankacılık hesaplarından kaynaklanan faiz riski yönetmeliği; CAMELS (piyasa riskine duyarlılık)",
      (W("repricing_gap_1m", "Bir ay içinde yeniden fiyatlanan açık", -1), W("hidden_loss", "Vadeye kadar tutulan tahvillerdeki gizli zarar", -1))),
    # market: the strategy team and the sales teams
    Q("share_loans", "Pazar", "Kredide pay mı kazanıyor, kaybediyor mu?", ("yonetim", "strateji", "satis", "yatirimci"), "McKinsey küresel bankacılık; rakip analizi kılavuzu (ICBA)",
      (W("share_loans_tl", "TL kredide pazar payı", 0), W("share_loans_fc", "Döviz kredide pazar payı", 0), W("share_guarantees", "Gayrinakdi kredide pazar payı", 0)), ("price_and_share_loans",)),
    Q("share_deposits", "Pazar", "Mevduatta pay mı kazanıyor, hangi fiyatla?", ("yonetim", "strateji", "satis", "yatirimci"), "McKinsey küresel bankacılık; rakip analizi kılavuzu (ICBA)",
      (W("share_deposits_tl", "TL mevduatta pazar payı", 0), W("share_deposits_demand", "Vadesiz mevduatta pazar payı", 0), W("share_deposits_savings", "Tasarruf mevduatında pazar payı", 0), W("demand_share", "Mevduatta vadesizin payı", -1)), ("price_and_share_deposits",)),
    Q("share_products", "Pazar", "Hangi üründe hızlanıyor, hangisinden çekiliyor?", ("strateji", "satis", "yonetim"), "Rakip analizi kılavuzu (ICBA); McKinsey (segment büyümesi)",
      tuple(W(f"share_{k}", f"{n} pazar payı", 0) for k, n in (("card_loans", "Kredi kartında"), ("general_purpose_loans", "İhtiyaç kredisinde"), ("housing_loans", "Konut kredisinde"), ("overdrafts", "Kredili mevduat hesabında"), ("instalment_commercial", "Taksitli ticari kredide"), ("export_loans", "İhracat kredisinde"))) +
      (W("card_limit_growth_year", "Kart limitlerinin yıllık büyümesi", 0),)),
    Q("share_fees", "Pazar", "Ücret gelirinde payı ne yönde?", ("strateji", "satis", "yatirimci"), "McKinsey (ücret payı)", (W("share_fees", "Ücret gelirinde pazar payı", 0),)),
    Q("pricing", "Pazar", "Rakiplerden ucuza mı pahalıya mı çalışıyor?", ("strateji", "satis", "yonetim"), "Rakip analizi kılavuzu (ICBA); McKinsey fiyatlama yazısı",
      (W("price_loans_tl", "TL kredi getirisinin benzerlerinden farkı", 0), W("price_deposits_tl", "TL mevduat maliyetinin benzerlerinden farkı", 1))),
)
BY_KEY = {q.key: q for q in QUESTIONS}
WATCHES = {w.measure: (q, w) for q in QUESTIONS for w in q.watch}

# Asked by the same sources, and not to be read from the reports we hold: said on the page, never guessed.
CANNOT_SEE = {
    "Büyük müşteriler": "İlk 20 ya da 100 müşterinin kredideki ve mevduattaki payı tabloda değil, dipnot cümlesinde geçer; her banka yazmaz. Yalnız büyük müşteri ve bankalardan gelen paranın toplam payı görünür.",
    "Yeni batan kredinin sahibi": "Ara dönem raporu takibe düşen kredinin bireysel mi, kart mı, ticari mi olduğunu söylemez; yatırımcı sunumu söyler.",
    "Hafta içi likidite": "Raporda çeyrek ortalaması ile en düşük ve en yüksek hafta vardır; ortalamayı alıyoruz, en düşük haftayı henüz okumuyoruz.",
    "Tek müşteriye uygulanan fiyat": "Yalnız ortalama faiz görünür; müşteri tipine ve ürüne göre fiyat görünmez.",
    "Bankanın kendi hedefi": "Yönetimin yıl başı hedefleri denetim raporunda yoktur, yatırımcı sunumundadır.",
    "Müşteri sayısı ve memnuniyeti": "Denetim raporunda yoktur.",
    "Yönetimin kalitesi": "Yalnız izi görünür: genel müdür, denetçi ve ortak değişimi, denetçinin şerhi.",
    "Piyasanın bakışı": "Hisse, tahvil ve swap fiyatı bu veri setinde yoktur.",
}
