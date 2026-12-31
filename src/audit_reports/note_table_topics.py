"""The subject of a printed table that stands in no layout of the catalogue.

A bank prints tables of its own, and pieces of the regulator's tables in its own
shape. Those are kept as printed; the subject says what they are about, so they
can be found and compared by eye. It is a name, not a claim that two banks'
tables have the same rows or columns.
"""

from __future__ import annotations

import collections
import re

from src.audit_reports.note_table_headers import low

# (subject, what the row names must say, what the headings and columns must say); the first that fits wins.
_RULES = [
    ("Bağlı ortaklık ve iştiraklerin finansal bilgileri", r"", r"^(?=.*ozkaynak)(?=.*sabit)(?=.*gelir)(?=.*(aktif|menkul))"),
    ("İçsel derecelendirme yaklaşımı: temerrüt ve kayıp oranları", r"", r"\bidd\b|ortalama (to|thk|kdo)\b|temerrut(e dusen| oran| olasilig)|ihtisas kredi.*agirlig"),
    ("İhtisas kredileri", r"^guclu|;guclu", r""),
    ("Döviz kurları", r"degerleme kur|alis kur|kapanis|is gunu", r""),
    ("Döviz kurları", r"", r"cari doviz alis kur|alis kurlar|doviz kurlar"),
    ("Düzeltme ve sınıflandırma etkileri", r"", r"duzeltme (oncesi|etkisi|sonrasi)|yeniden (yayin|duzenlen)|yayinlanan duzeltme|siniflama (oncesi|etkisi)|raporlanan.*duzelt"),
    ("Özkaynak kalemleri ile bilanço mutabakatı", r"", r"ozkaynak kalemleri ile bilanco|ozkaynak tutar.*duzeltme etkisi"),
    ("Konsolide edilen ortaklıkların özkaynakları", r"yedek|odenmis sermaye", r"a\.? ?s\b.*(a\.? ?s\b|ltd)|ana sermaye"),
    ("Şube, temsilcilik ve çalışan sayıları", r"sube|temsilcilik", r"calisan|sayi|ulke"),
    ("Faaliyet bölümlerine göre raporlama", r"gelir|kar|aktif|varlik|yukumluluk|pasif", r"(kurumsal|bireysel|ticari|perakende|yatirim|hazine).{0,40}bankacilig?|faaliyet bolum|bolumlere gore"),
    ("Faaliyet bölümlerine göre raporlama", r"bolum (varlik|yukumluluk|gelir)", r""),
    ("Yeniden yapılandırılan krediler", r"uzatilan|odeme plani", r""),
    ("Yeniden yapılandırılan krediler", r"", r"uzatilan sure|odeme plani degisik|yeniden yapilandir"),
    ("Gecikmiş ve değer kaybına uğramış alacaklar", r"gecikme", r""),
    ("Gecikmiş ve değer kaybına uğramış alacaklar", r"", r"deger kaybina|vadesi gecmis|gecikmeli"),
    ("Coğrafi dağılım", r"(marmara|ege|akdeniz) bolgesi|yurt ?disi subeler|avrupa birligi", r""),
    ("Türev finansal araçlar", r"", r"(swap|vadeli|opsiyon).{0,3} ?alim|future|korunma amacli"),
    ("Maddi duran varlıkların hareketi", r"amortisman|maliyet|defter degeri|iktisap|elden cikar", r"gayrimenkul|tasit|arac|menkul|mdv|kullanim hakki|maddi duran|kiralama"),
    ("Maddi olmayan duran varlıkların hareketi", r"amortisman|itfa|maliyet|defter degeri|iktisap", r"maddi olmayan|yazilim|gayrimaddi|serefiye"),
    ("Döngüsel sermaye tamponu: ülkelere göre risk", r"turkiye|almanya|ingiltere|hollanda|malta", r"rav|risk agirlik|ozel sektor|dongusel|alim satim hesap"),
    ("Beklenen zarar karşılığının aşamalar arası hareketi", r"donem basi|donem sonu|transfer|ilave|acilis|1\.? ?asama", r"asama|12 aylik|omur boyu|beklenen (kredi )?zarar"),
    ("Kredilerin aşamalara göre dağılımı", r"asama|standart nitelikli|yakin izleme|donuk", r""),
    ("Gerçeğe uygun değer seviyeleri", r"", r"(1|birinci|i)\.? ?seviye|seviye ?(1|i\b)"),
    ("Kur riskine duyarlılık", r"abd dolar|usd|avro|euro", r"degisim|deger (artis|kayb|kazan)|duyarl"),
    ("Faiz riskine duyarlılık", r"baz puan|faiz|bp|try|tl|avro|euro|usd", r"baz puan|ekonomik deger|duyarl|sok"),
    ("Taahhütler ve gayrinakdi krediler", r"kullandirma garantili|cekler icin|harcama limit|teminat mektup|akreditif", r""),
    ("Kredilerin sektörlere göre dağılımı", r"ormancilik|imalat|insaat", r""),
    ("Türev işlemlerin vadesi", r"swap|forward|vadeli|opsiyon", r"ay|vade|yil"),
    ("Türev finansal araçlar", r"swap|forward|vadeli|opsiyon|futures", r""),
    ("Sermaye benzeri borçlar ve ihraç edilen borçlanma araçları", r"", r"ihrac|itfa tarihi|kupon|nominal|sermaye benzeri"),
    ("Kâr dağıtımı ve yedekler", r"temettu|yedek akce|kar dagitim", r""),
    ("Vergi mutabakatı ve ertelenmiş vergi", r"ertelenmis vergi|vergi oran|kanunen kabul|vergi oncesi|matrah|cari vergi", r""),
    ("Çalışan hakları", r"kidem|izin karsilig|aktuer|iskonto orani|hizmet maliyeti|emekli", r""),
    ("Bağlı ortaklıklar ve iştirakler", r"a\.? ?s\.?\b|ltd|gmbh|s\.a|n\.v|b\.v", r"pay oran|adres|ortaklik|hisse|aktif toplam|ozkaynak"),
    ("Pay sahipleri ve sermaye yapısı", r"", r"pay tutar|pay oran|odenmis pay|hisse"),
    ("Üst yönetim", r"", r"ogrenim|gorev|unvan|mesle|tecrube"),
    ("İlişkili taraf işlemleri", r"iliskili|dahil oldugu risk grub|ust duzey yonetic", r""),
    ("Kaldıraç oranı", r"kaldirac", r""),
    ("Likidite", r"likidite|net nakit cikis|yuksek kaliteli", r""),
    ("Kredi derecelendirme notları", r"gorunum|uzun vadeli.*not|temerrut notu", r"moody|fitch|jcr|derece|not"),
    ("Dönem içi hareket", r"donem ?(ici|basi)|onceki donem sonu|aktiften silin|itfa|girisler|cikislar", r""),
    ("Kalan vadeye göre dağılım", r"", r"(1|bir) aya kadar|1 ?[-–] ?3 ay|3 ?[-–] ?12 ay|1 ?[-–] ?5 yil|kalan vade"),
    ("Menkul kıymetler", r"borclanma senet|hisse sened|menkul|tahvil|bono|kira sertifika", r""),
    ("Diğer aktifler ve yükümlülükler", r"pesin odenmis|muhtelif|aktiflerimiz|gecici hesap|borclu hesap|alacakli hesap", r""),
    ("Personel ve diğer faaliyet giderleri", r"personel gider|kira gider|reklam|bakim ve onarim|diger faaliyet gider|bagimsiz denetim", r""),
    ("Faiz oranları", r"", r"ortalama faiz|faiz oran"),
    ("Komisyon gelir ve giderleri", r"komisyon", r""),
    ("Teminatlar ve rehinler", r"teminat|rehin|ipotek", r""),
    ("Nakit ve bankalar", r"kasa|efektif|merkez bankasi|zorunlu karsilik", r""),
]  # fmt: skip
_COMPILED = [(name, re.compile(rows), re.compile(cols)) for name, rows, cols in _RULES]
_SHORT = re.compile(r"\b(toplam|diger|net|cari donem|onceki donem)\b|[^a-z ]")


def _key(label: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z ]", " ", low(label))).strip()


def layout_rows(T: list[dict]) -> list[tuple[str, set[str]]]:
    """The row names of each catalogue table, reduced to letters."""
    out = []
    for B in T:
        keys = {_key(label) for _, label in B["rows"]}
        out.append((B["name"], {k for k in keys if len(_SHORT.sub("", k).strip()) > 5}))
    return out


def topic(block: dict, layouts: list[tuple[str, set[str]]]) -> str | None:
    """The subject of one table kept as printed, or None where nothing on the page says it."""
    keys = {k for r in block["rows"] if len(_SHORT.sub("", k := _key(r["label"])).strip()) > 5}
    if len(keys) >= 2:
        shared = collections.Counter({name: len(keys & rows) for name, rows in layouts}).most_common(1)
        if shared and shared[0][1] >= max(2, 0.6 * len(keys)):
            return shared[0][0]
    rows = ";".join(low(r["label"]) for r in block["rows"])
    heads = " ".join([low(block.get("context") or "")[-200:], *(low(c["label"]) for c in block["columns"])])
    for name, in_rows, in_heads in _COMPILED:
        if in_rows.search(rows) and in_heads.search(heads):
            return name
    return None
