"""The reading pages of the CPI workbook: summary, items, scores, estimation, checks."""
from __future__ import annotations

from pathlib import Path

import cpi_detail_model as C
import cpi_excel_model as M
import numpy as np
import pandas as pd
from cpi_excel_model import AMBER, B, FILL_IN, GROUPS, ITEMS, KEYS, KG, MON, MUTE, NAVY, NB, NR, REG, TEAL, TR, L, font, head, put, title
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.drawing.line import LineProperties
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.formula import ArrayFormula

LEFT, CEN = Alignment(horizontal="left"), Alignment(horizontal="center")
WRAP = Alignment(wrap_text=True, vertical="top")
BOLD = font(bold=True)


def sub(ws, ref, t):
    put(ws, ref, t, font(bold=True, size=12, color=NAVY))


def line(ch, q, color, w=22000, dash=None):
    s = ch.series[q]
    s.graphicalProperties.line.solidFill = color
    s.graphicalProperties.line.width = w
    s.smooth = False
    s.marker.symbol = "none"
    if dash:
        s.graphicalProperties.line.dashStyle = dash


def tidy(ch, t, w, h, legend="b"):
    ch.title, ch.width, ch.height, ch.roundedCorners = t, w, h, False
    ch.title.overlay = False
    ch.x_axis.delete = ch.y_axis.delete = False
    ch.y_axis.majorGridlines.spPr = GraphicalProperties(ln=LineProperties(solidFill="E3E7EC", w=6350))
    ch.x_axis.graphicalProperties = GraphicalProperties(ln=LineProperties(solidFill="9AA5B1", w=9525))
    if legend:
        ch.legend.position, ch.legend.overlay = legend, False
    else:
        ch.legend = None


def wide(ws, first, n, w=10, a=34):
    ws.column_dimensions["A"].width = a
    for q in range(first, first + n):
        ws.column_dimensions[L(q)].width = w
    ws.sheet_view.showGridLines = False


def pages(wb, x, a):
    ws, months, I0, N, row = x["ws"], x["months"], x["I0"], x["N"], x["row"]
    SC, YC, BC, HR, KR, yrow = x["SC"], x["YC"], x["BC"], x["HR"], x["KR"], x["yrow"]
    SE, KW, AS = x["SE"], x["KW"], x["AS"]
    IY, IM, gc, RC = x["IY"], x["IM"], x["gc"], x["RC"]
    eqs = x["eqs"]
    byw, lastb = x["byw"], x["lastb"]
    fm = range(I0, I0 + 13)
    scen = f'="Senaryo: "&{AS}$B$4'
    w26, w27 = yrow(2026), yrow(2027)
    wy = lambda j: w26 if months[j].year == 2026 else w27  # noqa: E731
    dec = lambda j: row(j - months[j].month)  # noqa: E731
    lv = lambda q: f"Endeks!$B${q}:${YC[B[-1]]}${q}"  # noqa: E731
    wl = lambda j: f"{KW}$B${wy(j)}:${lastb}${wy(j)}"  # noqa: E731

    def mhead(s, r, labels, js, col):
        head(s, r, labels + [None] * len(js))
        for q, j in enumerate(js):
            put(s, f"{L(col + q)}{r}", months[j].to_pydatetime(), font(bold=True, color="FFFFFF"), MON, PatternFill("solid", fgColor=NAVY), CEN)

    # ---------- items ----------
    s = ws["Kalemler"]
    title(s, "28 kalemin aylık artışı, yüzde", scen)
    show = list(range(I0 - 3, I0 + 13))
    mhead(s, 4, ["Kalem (sepet payına göre sıralı)", "Sepet payı, 2026"], show, 3)
    cy = 3 + len(show)
    for q, t in enumerate(["2026 sonu yıllık, %", "2027 sonu yıllık, %"]):
        put(s, f"{L(cy + q)}4", t, font(bold=True, color="FFFFFF"), fill=PatternFill("solid", fgColor=NAVY), al=Alignment(wrap_text=True, horizontal="center"))
    put(s, "A5", "TÜFE", BOLD)
    put(s, "B5", 1, BOLD, "0.0%")
    for q, j in enumerate(show):
        put(s, f"{L(3 + q)}5", f"=Endeks!{IM}{row(j)}", BOLD, "0.00")
    for q, j in enumerate((I0, I0 + 12)):
        put(s, f"{L(cy + q)}5", f"=Endeks!{IY}{row(j)}", BOLD, "0.0")
    for p, b in enumerate(byw):
        r = 6 + p
        put(s, f"A{r}", TR[b])
        put(s, f"B{r}", f"={KW}{BC[b]}{w26}", fmt="0.0%")
        for q, j in enumerate(show):
            put(s, f"{L(3 + q)}{r}", f"=100*(EXP({SE}{SC[b]}{row(j)}/100)-1)", fmt="0.00")
        for q, j in enumerate((I0, I0 + 12)):
            put(s, f"{L(cy + q)}{r}", f"=100*(Endeks!{YC[b]}{row(j)}/Endeks!{YC[b]}{row(j - 12)}-1)", fmt="0.0")
    put(s, f"A{7 + NB}", "İlk üç ay gerçekleşme, sonrası tahmin.", font(color=MUTE))
    rng = f"C6:{L(2 + len(show))}{5 + NB}"
    s.conditional_formatting.add(rng, FormulaRule(formula=["C6>=3"], fill=PatternFill("solid", bgColor="F6D9BF")))
    s.conditional_formatting.add(rng, FormulaRule(formula=["C6<0"], fill=PatternFill("solid", bgColor="D3E9EC")))
    wide(s, 2, len(show) + 3, 10)
    s.freeze_panes = "C6"

    # ---------- contributions ----------
    s = ws["Katkılar"]
    title(s, "Enflasyonu hangi kalem yapıyor", scen)
    mhead(s, 4, ["Aylık TÜFE'ye katkı, puan"], list(fm), 2)
    for q, t in enumerate(["2026 yıllık artışa katkı", "2027 yıllık artışa katkı"]):
        put(s, f"{L(15 + q)}4", t, font(bold=True, color="FFFFFF"), fill=PatternFill("solid", fgColor=NAVY), al=Alignment(wrap_text=True, horizontal="center"))
    for p, b in enumerate(byw):
        r = 5 + p
        put(s, f"A{r}", TR[b])
        for h, j in enumerate(fm):
            e, d = f"Endeks!{YC[b]}", dec(j)
            put(s, f"{L(2 + h)}{r}", f"=100*{KW}{BC[b]}{wy(j)}*({e}{row(j)}-{e}{row(j - 1)})/{e}{d}/SUMPRODUCT({wl(j)},{lv(row(j - 1))}/{lv(d)})", fmt="0.00")
        for q, j in enumerate((I0, I0 + 12)):
            e = f"Endeks!{YC[b]}"
            put(s, f"{L(15 + q)}{r}", f"=100*{KW}{BC[b]}{wy(j)}*({e}{row(j)}/{e}{dec(j)}-1)", fmt="0.00")
    rt = 5 + NB
    put(s, f"A{rt}", "Toplam", BOLD)
    put(s, f"A{rt + 1}", "TÜFE (Endeks sayfası)", font(color=MUTE))
    for q in range(15):
        c = L(2 + q)
        put(s, f"{c}{rt}", f"=SUM({c}5:{c}{rt - 1})", BOLD, "0.00")
        j = (list(fm) + [I0, I0 + 12])[q]
        put(s, f"{c}{rt + 1}", f"=Endeks!{IM if q < 13 else IY}{row(j)}", font(color=MUTE), "0.00")
    put(s, f"A{rt + 2}", "2026 yıllık toplamı resmî yıllık orandan çok az sapabilir: geçmiş aylar kalemlerden yeniden kurulduğu için yuvarlama farkı var.", font(color=MUTE))
    sub(s, "R3", "Seçilen ayda sıralama")
    put(s, "R4", "Ay")
    put(s, "S4", months[I0].to_pydatetime(), font(bold=True, color="0000FF"), MON, FILL_IN, CEN)
    dv = DataValidation(type="list", formula1="$B$4:$N$4", allow_blank=False)
    s.add_data_validation(dv)
    dv.add("S4")
    for p in range(NB):
        r = 5 + p
        put(s, f"Q{r}", f"=INDEX($B{r}:$N{r},MATCH($S$4,$B$4:$N$4,0))+ROW()*1E-9", font(color="BBBBBB"), "0.00")
        put(s, f"S{r}", f"=LARGE($Q$5:$Q${rt - 1},{p + 1})", fmt="0.00")
        put(s, f"R{r}", f"=INDEX($A$5:$A${rt - 1},MATCH(S{r},$Q$5:$Q${rt - 1},0))")
    wide(s, 2, 18, 10)
    s.column_dimensions["Q"].width = 7
    s.column_dimensions["R"].width = 34
    s.freeze_panes = "B5"
    ch = BarChart()
    ch.type = "bar"
    ch.add_data(Reference(s, min_col=19, min_row=5, max_row=16))
    ch.set_categories(Reference(s, min_col=18, min_row=5, max_row=16))
    tidy(ch, "En çok yükselten 12 kalem, puan", 17, 11, None)
    ch.series[0].graphicalProperties.solidFill = TEAL
    ch.x_axis.scaling.orientation = "maxMin"
    ch.gapWidth = 40
    s.add_chart(ch, "U4")

    # ---------- groups ----------
    s = ws["Gruplar"]
    title(s, "Ana gruplarda enflasyon", scen)
    put(s, "A3", "Gruplar 28 kalemden kuruldu; TÜİK'in özel kapsamlı göstergeleriyle birebir aynı değildir.", font(color=MUTE))
    gs = list(GROUPS)
    head(s, 5, ["Ay", *[f"{g}, aylık %" for g in gs], *[f"{g}, yıllık %" for g in gs], "TÜFE yıllık, %"], h=58)
    g0 = I0 - 35
    for p, j in enumerate(range(g0, N)):
        r, rj, d = 6 + p, row(j), dec(j)
        put(s, f"A{r}", months[j].to_pydatetime(), fmt=MON, al=LEFT, f=font(bold=j >= I0))
        wr = f"{KW}$B${yrow(months[j].year)}:${lastb}${yrow(months[j].year)}"
        for q, g in enumerate(gs):
            fl = f"$B${52 + q}:${lastb}${52 + q}"
            put(s, f"{L(2 + q)}{r}", f"=100*(SUMPRODUCT({fl},{wr},{lv(rj)}/{lv(d)})/SUMPRODUCT({fl},{wr},{lv(rj - 1)}/{lv(d)})-1)", fmt="0.00")
            if p >= 11:
                c = L(2 + q)
                put(s, f"{L(7 + q)}{r}", "=100*(" + "*".join(f"(1+{c}{r - z}/100)" for z in range(12)) + "-1)", fmt="0.0")
        put(s, f"L{r}", f"=Endeks!{IY}{rj}", BOLD, "0.0")
    assert 6 + N - g0 - 1 < 55
    wide(s, 2, 11, 13, 26)
    # membership table, below the data
    top = 51 + 8
    for q, g in enumerate(gs):
        pass
    # (moved out of the way of the monthly rows)
    for row_ in s.iter_rows(min_row=6, max_row=5 + N - g0):
        for c in row_:
            if isinstance(c.value, str) and c.value.startswith("=") and "$52" in c.value or isinstance(c.value, str) and any(f"${52 + z}:" in c.value for z in range(5)):
                v = c.value
                for z in range(4, -1, -1):
                    v = v.replace(f"$B${52 + z}:${lastb}${52 + z}", f"$B${top + 1 + z}:${lastb}${top + 1 + z}")
                c.value = v
    head(s, top, ["Hangi kalem hangi grupta", *[TR[b] for b in B]], h=58)
    for q, g in enumerate(gs):
        put(s, f"A{top + 1 + q}", g)
        for p, b in enumerate(B):
            put(s, f"{L(2 + p)}{top + 1 + q}", int(b in GROUPS[g]), font(color="0000FF"), "0", al=CEN)
    s.freeze_panes = "B6"
    ch = LineChart()
    rl = 5 + N - g0
    for q in range(5):
        ch.add_data(Reference(s, min_col=7 + q, min_row=17, max_row=rl), titles_from_data=False)
        from openpyxl.chart.series import SeriesLabel
        ch.series[q].tx = SeriesLabel(v=gs[q])
        line(ch, q, [TEAL, AMBER, "8C5A9E", NAVY, "8A949E"][q])
    ch.set_categories(Reference(s, min_col=1, min_row=17, max_row=rl))
    tidy(ch, "Ana gruplarda yıllık enflasyon, %", 24, 12)
    ch.x_axis.number_format = M.MON2
    ch.x_axis.tickLblSkip = 3
    s.add_chart(ch, "N5")

    # ---------- reasons ----------
    s = ws["Nedenler"]
    title(s, "Tahmini ne sürüklüyor", scen)
    put(s, "A3", "Katkılar modelin denkleminden gelir: sebep-sonuç kanıtı değil, modelin hesabının açılımıdır.", font(color=MUTE))
    mhead(s, 5, ["Aylık TÜFE'ye katkı, puan (log)"], list(fm), 2)
    hs = lambda c, h: f"Hesap!${c}${HR[h, B[0]]}:${c}${HR[h, B[-1]]}"  # noqa: E731
    lab = [n for _, n in KG] + ["Sizin yargınız", "Hal fiyatı düzeltmesi ve girilen gerçekleşmeler", "Toplam (aylık TÜFE, log x100)"]
    for p, n in enumerate(lab):
        put(s, f"A{6 + p}", n, BOLD if p == len(lab) - 1 else None)
    for h, j in enumerate(fm):
        c = L(2 + h)
        for p, (g, _) in enumerate(KG):
            put(s, f"{c}{6 + p}", f"=SUMPRODUCT({hs(x['cW'], h)},{hs(gc[g], h)})", fmt="0.00")
        k = 6 + len(KG)
        put(s, f"{c}{k}", f"=SUMPRODUCT({hs(x['cW'], h)},{hs(x['cJ'], h)})", fmt="0.00")
        put(s, f"{c}{k + 1}", f"={c}{k + 2}-SUM({c}6:{c}{k})", fmt="0.00")
        put(s, f"{c}{k + 2}", f"={SE}{SC['cpi']}{row(j)}", BOLD, "0.00")
    r0 = 6 + len(lab) + 2
    sub(s, f"A{r0}", "Tek kalemin açılımı")
    put(s, f"A{r0 + 1}", TR["fuel"], font(bold=True, color="0000FF"), fill=FILL_IN)
    put(s, f"B{r0 + 1}", "Sarı hücreden kalem seçin.", font(color=MUTE))
    dv = DataValidation(type="list", formula1=f"Katsayılar!$A${KR[ITEMS[0]]}:$A${KR[ITEMS[-1]]}", allow_blank=False)
    s.add_data_validation(dv)
    dv.add(f"A{r0 + 1}")
    mhead(s, r0 + 2, ["Aylık artışa katkı, log x100"], list(fm), 2)
    cols = [(n, gc[g]) for g, n in KG] + [("Yargı", x["cJ"]), ("Denklemin sonucu", x["cRes"])]
    for p, (n, c0) in enumerate(cols):
        put(s, f"A{r0 + 3 + p}", n, BOLD if p == len(cols) - 1 else None)
        for h in range(13):
            k = x["cKey"]
            put(s, f"{L(2 + h)}{r0 + 3 + p}", f"=INDEX(Hesap!${c0}$6:${c0}${x['LASTH']},MATCH($A${r0 + 1}&\"|{h}\",Hesap!${k}$6:${k}${x['LASTH']},0))", BOLD if p == len(cols) - 1 else None, "0.00")
    wide(s, 2, 14, 9, 46)
    s.freeze_panes = "B6"

    # ---------- sensitivities (numbers from the Python model) ----------
    s = ws["Duyarlılık"]
    title(s, "Hangi varsayım ne kadar değiştirir", "Nötr senaryoya göre fark, puan. Asıl modelle önceden hesaplandı; bu sayfadaki rakamlar formül değildir.")
    head(s, 4, ["Değişiklik", "Ocak 2027 aylık", "Mart 2027 yıllık", "Haziran 2027 yıllık", "Aralık 2027 yıllık"])
    for p, (n, v) in enumerate(sensitivities(x)):
        put(s, f"A{5 + p}", n)
        for q, z in enumerate(v):
            put(s, f"{L(2 + q)}{5 + p}", float(z), font(color="0000FF"), "+0.00;-0.00;0.00")
    wide(s, 2, 4, 15, 62)

    # ---------- scores ----------
    s = ws["İsabet"]
    title(s, "Model geçmişte ne kadar yanıldı", "Her ay, o ayın ortasında bilinenlerle yeniden tahmin edildi (2013'ten beri). Tahminler asıl modelden sayı olarak geldi; hatalar ve ortalamalar formüldür.")
    put(s, "A4", "Başlangıç")
    put(s, "B4", pd.Timestamp("2013-01-01").to_pydatetime(), font(bold=True, color="0000FF"), MON, FILL_IN, CEN)
    put(s, "A5", "Bitiş")
    put(s, "B5", pd.Timestamp("2026-11-01").to_pydatetime(), font(bold=True, color="0000FF"), MON, FILL_IN, CEN)
    put(s, "C4", "Dönemi değiştirirseniz bütün ortalamalar değişir. Örnek: Haziran 2023 sonrası için başlangıca 01.06.2023 yazın.", font(color=MUTE))
    fn = pd.read_csv(Path(a.scores) / "fresh_nowcast_day10.csv", index_col=0, parse_dates=True)
    df = pd.read_csv(Path(a.scores) / "detail_forecasts_day10.csv", parse_dates=["t"])
    y12 = df[df.h == 12].pivot(index="t", columns="model", values="f")
    T0 = 16
    R1, R2 = T0 + 2, T0 + 1 + len(fn)
    blocks_ = [("Bu ay", 0, [("Model (hal dahil)", fn.new0), ("Model (hal yok)", fn.old0), ("Anket", fn.survey0)]),
               ("Gelecek ay", 1, [("Model (hal dahil)", fn.new1), ("Model (hal yok)", fn.old1), ("Anket", fn.survey1)]),
               ("2 ay sonra", 2, [("Model (hal dahil)", fn.new2), ("Model (hal yok)", fn.old2), ("Anket", fn.survey2)]),
               ("12 ay sonra, yıllık", 12, [("Model", y12.equations.reindex(fn.index)), ("Üç model ortalaması", y12.detail.reindex(fn.index)), ("Anket", y12.survey.reindex(fn.index))])]
    head(s, 7, ["Ortalama mutlak hata, puan", "Model (hal dahil)", "Model (hal yok)", "Anket", "Model + anket ort.", "Ay sayısı"])
    put(s, "A12", "12 ay satırında ilk sütun kalem denklemleri, ikinci sütun üç modelin ortalamasıdır (hal verisi 12 ayı etkilemiyor).", font(color=MUTE))
    put(s, "A13", "Ankete karşı farkların hiçbiri istatistiksel olarak kesin değil. 12 ay sonrası için anket daha isabetli.", font(color=MUTE))
    put(s, f"A{T0 + 1}", "Tahminin yapıldığı ay", font(bold=True, color="FFFFFF"), fill=PatternFill("solid", fgColor=NAVY), al=WRAP)
    for p, t in enumerate(fn.index):
        put(s, f"A{R1 + p}", t.to_pydatetime(), fmt=MON, al=LEFT)
    col = 2
    crit = f'$A${R1}:$A${R2},">="&$B$4,$A${R1}:$A${R2},"<="&$B$5'
    for p, (n, h, models) in enumerate(blocks_):
        c0 = col
        labs = ["Gerçekleşen", *[z for z, _ in models], *[f"Hata: {z}" for z, _ in models], "Hata: model + anket ort."]
        put(s, f"{L(col)}{T0}", n, BOLD)
        for q, z in enumerate(labs):
            put(s, f"{L(col + q)}{T0 + 1}", z, font(bold=True, color="FFFFFF"), fill=PatternFill("solid", fgColor=NAVY), al=Alignment(wrap_text=True, horizontal="center", vertical="center"))
        for i, t in enumerate(fn.index):
            r, j = R1 + i, months.get_loc(t) + h
            if j < I0:
                put(s, f"{L(c0)}{r}", f"=Endeks!{IM if h < 12 else IY}{row(j)}", font(color="008000"), "0.00")
            for q, (_, v) in enumerate(models):
                z = v.get(t, np.nan)
                if np.isfinite(z):
                    put(s, f"{L(c0 + 1 + q)}{r}", float(z), font(color="0000FF"), "0.00")
                put(s, f"{L(c0 + 4 + q)}{r}", f'=IF(COUNT({L(c0)}{r},{L(c0 + 1 + q)}{r})=2,ABS({L(c0 + 1 + q)}{r}-{L(c0)}{r}),"")', fmt="0.00")
            put(s, f"{L(c0 + 7)}{r}", f'=IF(COUNT({L(c0)}{r},{L(c0 + 1)}{r},{L(c0 + 3)}{r})=3,ABS(({L(c0 + 1)}{r}+{L(c0 + 3)}{r})/2-{L(c0)}{r}),"")', fmt="0.00")
        put(s, f"A{8 + p}", n)
        for q in range(4):
            c = L(c0 + 4 + q)
            put(s, f"{L(2 + q)}{8 + p}", f'=IFERROR(AVERAGEIFS({c}${R1}:{c}${R2},{crit}),"")', BOLD if q == 0 else None, "0.00")
        c = L(c0 + 4)
        put(s, f"F{8 + p}", f'=COUNTIFS({crit},{c}${R1}:{c}${R2},">=0")', fmt="0")
        col += 9
    s.row_dimensions[T0 + 1].height = 44
    wide(s, 2, col, 13, 30)
    s.freeze_panes = "B8"

    # ---------- bands ----------
    s = ws["Bant"]
    title(s, "Hata bandı", "Haziran 2023'ten beri modelin ay sonu bilgisiyle yaptığı hatalar (gerçekleşen - tahmin, puan). Alt ve üst sınır: hataların yüzde 15 ve 85'lik noktaları, yani kabaca on hatadan yedisinin kaldığı aralık.")
    bm, by, mem = bands(x, Path(a.scores))
    head(s, 4, ["Aylık TÜFE", *[f"{h} ay sonra" if h else "Bu ay" for h in range(13)], "", "Yıllık TÜFE", *[f"{h} ay sonra" if h else "Bu ay" for h in range(13)]])
    for r, t, q in ((5, "Alt sınır", .15), (6, "Üst sınır", .85), (7, "Hata sayısı", None)):
        for c0, E in ((1, bm), (16, by)):
            put(s, f"{L(c0)}{r}", t, BOLD)
            for h in range(13):
                c = L(c0 + 1 + h)
                z = f"{c}$9:{c}${8 + len(mem)}"
                put(s, f"{c}{r}", f"=PERCENTILE({z},{q})" if q else f"=COUNT({z})", fmt="0.00" if q else "0")
    for c0, E in ((1, bm), (16, by)):
        for p, t in enumerate(mem):
            put(s, f"{L(c0)}{9 + p}", t.to_pydatetime(), fmt=MON, al=LEFT)
            for h in range(13):
                if p < len(E[h]):
                    put(s, f"{L(c0 + 1 + h)}{9 + p}", float(E[h][p]), font(color="0000FF"), "0.00")
    wide(s, 2, 30, 10, 14)
    s.column_dimensions["P"].width = 14
    s.freeze_panes = "B9"

    # ---------- priors and observation weights ----------
    s = ws["Önsel"]
    title(s, "Kestirim ayarları", "Her katsayının önsel hassasiyeti (1/varyans). Büyük sayı, katsayıyı önsel değerine daha güçlü çeker. Önsel değer: kendi son 12 ay ortalamasında 0,7, kendi son üç ayda 0,1, gerisinde 0.")
    head(s, 4, ["Kalem", "Kod", "Seçilen ayar (kendi; genel; mevsim; maliyet)", *[n for _, n, *_ in REG]], h=72)
    s2 = ws["Gözlem ağırlığı"]
    title(s2, "Her ayın kestirimdeki ağırlığı", "Eski aylar her ay yüzde 1 daha az sayılır; modelin çok saptığı aylar (vergi, kur şoku) ayrıca hafifletilir.")
    head(s2, 4, ["Ay", *[TR[k] for k in ITEMS]], h=58)
    for j in range(I0):
        put(s2, f"A{row(j)}", months[j].to_pydatetime(), fmt=MON, al=LEFT)
    for p, k in enumerate(ITEMS):
        e, r = eqs[k], KR[k]
        put(s, f"A{r}", TR[k])
        put(s, f"B{r}", k, font(color=MUTE))
        put(s, f"C{r}", "; ".join(f"{z:g}".replace(".", ",") for z in e.lam))
        for key, v in zip(M.used(k), e.P0):
            put(s, f"{RC[key]}{r}", float(v), font(color="0000FF"), "0.0000")
        for i, v in enumerate(e.w[::-1]):
            put(s2, f"{L(2 + p)}{row(I0 - 1 - i)}", float(v), font(color="0000FF"), "0.000")
    s.column_dimensions["A"].width = s.column_dimensions["C"].width = 30
    s.freeze_panes, s2.freeze_panes = "D5", "B6"
    s2.column_dimensions["A"].width = 12
    for p in range(len(ITEMS)):
        s2.column_dimensions[L(2 + p)].width = 12

    estimate(ws["Denklem kur"], x)
    sources(ws["Kaynaklar"])
    summary(ws["Özet"], x, scen)
    start(ws["Başla"])
    checks(ws["Kontrol"], x)
    for n in ("Başla", "Varsayımlar", "Duyarlılık", "Kaynaklar", "Kontrol", "Özet"):
        ws[n].sheet_view.showGridLines = False
    for s in wb:
        s.page_setup.orientation, s.page_setup.fitToWidth, s.page_setup.fitToHeight = "landscape", 1, 0
        s.sheet_properties.pageSetUpPr.fitToPage = True
        s.sheet_view.zoomScale = 90


def neutral(x):
    """The reference run of the Python model, 31 Dec 2026 data."""
    m, mod, t = x["m"], x["mod"], M.ORIGIN
    p = C.assumptions(m, x["fx_d"], x["br_d"], x["usd_d"], t, 31)
    p[2][1] = 100 * np.log(M.WAGE_NEW / M.WAGE_OLD)
    i = mod.i
    c0 = mod.run(*p)
    X, k, _ = C.features(c0, mod.month, "fuel", np.array([i + 1]))
    q = [z for z in range(X.shape[1]) if k[z] == "cross"][-2]
    add = {"fuel": np.zeros(13), "fresh": np.zeros(13)}
    add["fuel"][1] = -float(X[0, q] * mod.eq["fuel"][q])
    add["fresh"][0] = x["hal_fc"] - c0["fresh"][i]
    return p, add


def annual(x, c, h):
    f = np.r_[x["m"].cpi.to_numpy()[:x["I0"]], c["cpi"][x["I0"]:]]
    j = x["I0"] + h
    return 100 * (np.exp(f[j - 11:j + 1].sum() / 100) - 1)


def sensitivities(x):
    p, add = neutral(x)
    mod, i = x["mod"], x["I0"]
    base = mod.run(*p, add=add)
    g = lambda z: 100 * np.log(z)  # noqa: E731

    def go(fx=None, br=None, wg=None, ad=None):
        q = [v.copy() for v in p]
        for v, d in zip(q, (fx, br, wg)):
            if d is not None:
                v += d
        b = {k: v.copy() for k, v in add.items()}
        for k, (h, v) in (ad or {}).items():
            b.setdefault(k, np.zeros(13))[h] += v
        c = mod.run(*q, add=b)
        mo = 100 * (np.exp(c["cpi"][i + 1] / 100) - np.exp(base["cpi"][i + 1] / 100))
        return [mo] + [annual(x, c, h) - annual(x, base, h) for h in (3, 6, 12)]

    one = lambda h, v: np.eye(13)[h] * v  # noqa: E731
    return [("Kur sepeti ocakta bir kerede yüzde 10 artar", go(fx=one(1, g(1.1)))),
            ("USD/TRY 12 ay sonra anketten yüzde 10 yüksek olur (yıla yayılır)", go(fx=np.r_[0, np.full(12, g(1.1) / 12)])),
            ("Brent ocaktan itibaren yüzde 10 artar", go(br=one(1, g(1.1)))),
            ("Asgari ücrete temmuzda yüzde 15 ara zam", go(wg=one(7, g(1.15)))),
            ("Elektriğe ocakta yüzde 20 ek zam", go(ad={"electricity": (1, g(1.2))})),
            ("Doğal gaza ocakta yüzde 20 ek zam", go(ad={"gas": (1, g(1.2))})),
            ("Sigaraya ocakta yüzde 20 ek zam", go(ad={"tobacco": (1, g(1.2))})),
            ("Akaryakıta ocakta yüzde 10 ek zam", go(ad={"fuel": (1, g(1.1))})),
            ("Taze meyve-sebze ocakta beklenenden yüzde 10 pahalı", go(ad={"fresh": (1, g(1.1))})),
            ("Kiralar ocakta yüzde 5 ek artar", go(ad={"rent": (1, g(1.05))}))]


def bands(x, scores):
    h = x["m"].cpi
    P = pd.read_csv(scores / "paths_day31.csv", index_col=[0, 1]).loc["equations"]
    P.index = pd.to_datetime(P.index)
    pc = lambda v: 100 * (np.exp(v / 100) - 1)  # noqa: E731
    yoy = pc(h.rolling(12).sum())
    bm, by = [[] for _ in range(13)], [[] for _ in range(13)]
    mem = list(P.index[P.index >= "2023-06"])
    for s in mem:
        j, e = h.index.get_loc(s), P.loc[s]
        f = np.r_[h.to_numpy()[:j], e.to_numpy()]
        for z in range(13):
            if j + z < len(h) and np.isfinite(h.iloc[j + z]):
                bm[z].append(pc(h.iloc[j + z]) - pc(e.iloc[z]))
                by[z].append(yoy.iloc[j + z] - pc(f[j + z - 11:j + z + 1].sum()))
    fn = pd.read_csv(scores / "fresh_nowcast_day31.csv", index_col=0, parse_dates=True)["2023-06":]
    bm[0] = list(fn.act0 - fn.new0)
    by[0] = [yoy[t] - pc(h.iloc[h.index.get_loc(t) - 11:h.index.get_loc(t)].sum() + 100 * np.log(1 + b / 100)) for t, b in fn.new0.items()]
    return bm, by, mem


def estimate(s, x):
    """One equation, chosen from a list, estimated inside Excel."""
    row, I0, months, KR, RC = x["row"], x["I0"], x["months"], x["KR"], x["RC"]
    title(s, "Bir denklemi Excel'de kurun", "Sarı hücreden kalem seçin: katsayılar geçmiş veriden burada, formülle yeniden hesaplanır ve tahminde kullanılan değerle karşılaştırılır.")
    put(s, "A4", TR["cereals"], font(bold=True, size=12, color="0000FF"), fill=FILL_IN)
    dv = DataValidation(type="list", formula1=f"Katsayılar!$A${KR[ITEMS[0]]}:$A${KR[ITEMS[-1]]}", allow_blank=False)
    s.add_data_validation(dv)
    dv.add("A4")
    put(s, "A5", "Denklem no")
    put(s, "B5", f"=MATCH($A$4,Katsayılar!$A${KR[ITEMS[0]]}:$A${KR[ITEMS[-1]]},0)", fmt="0")
    put(s, "A6", "Sepette kaçıncı kalem (0: üretici fiyatı)")
    put(s, "B6", "=MAX(0,$B$5-5)", fmt="0")
    put(s, "A7", "En büyük katsayı farkı (Excel - asıl model)")
    put(s, "A8", "Açıklama gücü (ağırlıklı R²)")
    put(s, "A9", "Yöntem: b = önsel + (X'WX + P)^-1 X'W(y - X önsel). W: ay ağırlıkları, P: önsel hassasiyet (Önsel sayfası).", font(color=MUTE))
    a0, n = 12, NR
    head(s, a0 - 1, ["Açıklayıcı", "Denklemde var mı", "Önsel değer", "Önsel hassasiyet", "Excel'de kestirilen katsayı", "Tahminde kullanılan katsayı", "Fark"])
    k1, k2 = KR[ITEMS[0]], KR[ITEMS[-1]]
    prior = {"own1": .1, "own2": .1, "own3": .1, "own12": .7}
    X0 = 11                                 # first regressor column (K)
    XC = [L(X0 + q) for q in range(n)]
    cT, cY, cWt, cE, cF = "I", "J", L(X0 + n), L(X0 + n + 1), L(X0 + n + 2)
    o0 = 12                                 # observations start here
    rows = list(range(C.START, I0))
    o1 = o0 + len(rows) - 1
    Ax = [L(X0 + n + 4 + q) for q in range(n)]
    rh = L(X0 + 2 * n + 5)
    for q, (key, lab, *_) in enumerate(REG):
        r = a0 + q
        put(s, f"A{r}", lab)
        put(s, f"B{r}", f"=IF(INDEX(Önsel!{RC[key]}${k1}:{RC[key]}${k2},$B$5)>0,1,0)", fmt="0", al=CEN)
        put(s, f"C{r}", prior.get(key, 0), font(color="0000FF"), "0.0")
        put(s, f"D{r}", f"=IF(B{r}=1,INDEX(Önsel!{RC[key]}${k1}:{RC[key]}${k2},$B$5),1)", fmt="0.00")
        put(s, f"F{r}", f"=IF(B{r}=1,INDEX(Katsayılar!{RC[key]}${k1}:{RC[key]}${k2},$B$5),0)", fmt="0.0000")
        put(s, f"G{r}", f"=E{r}-F{r}", fmt="0.0E+00")
    z = f"E{a0}:E{a0 + n - 1}"
    s[f"E{a0}"] = ArrayFormula(z, f"=C{a0}:C{a0 + n - 1}+MMULT(MINVERSE({Ax[0]}{a0}:{Ax[-1]}{a0 + n - 1}),{rh}{a0}:{rh}{a0 + n - 1})")
    for q in range(n):
        s[f"E{a0 + q}"].number_format = "0.0000"
        s[f"E{a0 + q}"].font = BOLD
    put(s, "B7", f"=MAX(MAX(G{a0}:G{a0 + n - 1}),-MIN(G{a0}:G{a0 + n - 1}))", BOLD, "0.0E+00")
    head(s, a0 - 1, ["Ay", "Gerçekleşen artış", *[lab for _, lab, *_ in REG], "Ay ağırlığı", "Önselden kalan", "Denklemin değeri"], col=9, h=72)
    SCx, last = x["SC"], L(1 + len(x["scol"]))
    ser = lambda off, ci: f"INDEX(Seri!$B$1:${last}${row(I0)},{off},{ci})"  # noqa: E731
    col = {k: x["scol"].index(k) + 1 for k in x["scol"]}
    own = f"($B$5+{col['ppi'] - 1})"
    av = lambda r, lo, hi, ci: f"SUM({ser(r - hi, ci)}:{ser(r - lo, ci)})/{hi - lo + 1}"  # noqa: E731
    for i, j in enumerate(rows):
        r, rj, mo = o0 + i, row(j), months[j].month
        put(s, f"{cT}{r}", months[j].to_pydatetime(), fmt=MON, al=LEFT)
        put(s, f"{cY}{r}", f"=N({ser(rj, own)})", fmt="0.00")
        f = {"const": "1", **{f"m{q}": str(int(q == mo)) for q in range(1, 13)},
             **{f"own{q}": f"N({ser(rj - q, own)})" for q in (1, 2, 3)}, "own12": av(rj, 1, 12, own),
             "cpi3": av(rj, 1, 3, col["cpi"]), "cpi12": av(rj, 1, 12, col["cpi"]),
             **{f"pace{q}": av(rj, 1, 12, col["cpi"]) if q == mo else "0" for q in (1, 7, 9)},
             **{f"wage{q}": f"Seri!{SCx['wage']}{rj - q}" for q in range(3)}, **{f"fx{q}": f"Seri!{SCx['fx']}{rj - q}" for q in range(3)},
             "fx36": f"SUM(Seri!{SCx['fx']}{rj - 6}:{SCx['fx']}{rj - 3})/4", "fx712": f"SUM(Seri!{SCx['fx']}{rj - 12}:{SCx['fx']}{rj - 7})/6"}
        # lags that would fall before the second month are held at the second month, as in the script
        lo = max(j - 36, 1)
        cnt = 36 - (j - lo)
        g = lambda q: f"INDEX(Göreli!$B$1:${L(1 + NB)}${row(I0)},{q},$B$6)"  # noqa: E731
        f["rp"] = f"{g(rj - 1)}-(SUM({g(row(lo))}:{g(rj - 1)})+{cnt}*{g(row(1))})/36"
        for q in (1, 7):
            f[f"ex{q}"] = f"SUM(Seri!{SCx['ppi']}{rj - 6}:{SCx['ppi']}{rj - 1})" if q == mo else "0"
        for q in ("oil", "fuel", "food"):
            f |= {f"{q}{z_}": f"Seri!{SCx[q]}{rj - z_}" for z_ in range(3)}
        for q in ("ppi_c", "ppi_food", "ppi_energy", "farm"):
            f |= {f"{q}1": f"N(Seri!{SCx[q]}{rj - 1})", f"{q}2": f"N(Seri!{SCx[q]}{rj - 2})", f"{q}36": f"SUM(Seri!{SCx[q]}{rj - 6}:{SCx[q]}{rj - 3})/4"}
        for q, key in enumerate(KEYS):
            put(s, f"{XC[q]}{r}", f"=IF($B${a0 + q}=1,{f[key]},0)", fmt="0.00")
        put(s, f"{cWt}{r}", f"=N(INDEX('Gözlem ağırlığı'!$B$1:${L(1 + len(ITEMS))}${row(I0)},{rj},$B$5))", fmt="0.000")
        c1, c2 = a0 + KEYS.index("own1"), a0 + KEYS.index("own12")
        o = [XC[KEYS.index(z_)] for z_ in ("own1", "own2", "own3", "own12")]
        put(s, f"{cE}{r}", f"={cY}{r}-({o[0]}{r}*$C${c1}+{o[1]}{r}*$C${c1 + 1}+{o[2]}{r}*$C${c1 + 2}+{o[3]}{r}*$C${c2})", fmt="0.00")
    head(s, a0 - 1, ["X'WX + P", *[""] * (n - 1), "", "X'W(y - önsel)"], col=X0 + n + 4, h=72)
    rg = lambda c: f"${c}${o0}:${c}${o1}"  # noqa: E731
    for p in range(n):
        for q in range(n):
            f = f"=SUMPRODUCT({rg(XC[p])},{rg(XC[q])},{rg(cWt)})" + (f"+$D${a0 + p}" if p == q else "") if q >= p else f"={Ax[p]}{a0 + q}"
            put(s, f"{Ax[q]}{a0 + p}", f, fmt="0.0")
        put(s, f"{rh}{a0 + p}", f"=SUMPRODUCT({rg(XC[p])},{rg(cE)},{rg(cWt)})", fmt="0.0")
    fit = f"{cF}{o0}:{cF}{o1}"
    s[f"{cF}{o0}"] = ArrayFormula(fit, f"=MMULT({XC[0]}{o0}:{XC[-1]}{o1},E{a0}:E{a0 + n - 1})")
    for i in range(len(rows)):
        s[f"{cF}{o0 + i}"].number_format, s[f"{cF}{o0 + i}"].font = "0.00", font()
    mu = f"SUMPRODUCT({rg(cY)},{rg(cWt)})/SUM({rg(cWt)})"
    put(s, "B8", f"=1-SUMPRODUCT({rg(cWt)},({rg(cY)}-{rg(cF)})^2)/SUMPRODUCT({rg(cWt)},({rg(cY)}-{mu})^2)", BOLD, "0.00")
    for c, w in (("A", 46), ("B", 12), ("C", 10), ("D", 12), ("E", 14), ("F", 14), ("G", 10), ("H", 4), ("I", 11), ("J", 13)):
        s.column_dimensions[c].width = w
    s.freeze_panes = "B12"


def sources(s):
    title(s, "Veri kaynakları ve yenileme")
    head(s, 3, ["Veri", "Kaynak", "Seri ya da tablo kodu", "Kitaptaki sayfa", "Dönem", "Son veri", "Ne sıklıkta"])
    t = [("TÜFE manşet ve 91 alt sınıf endeksi, meyve ve sebze", "TÜİK SDMX API", "DF_TUFE_SDMX_TT09 (COICOP 2018, 2025=100)", "TÜİK endeks", "2005-2026", "Kasım 2026", "Aylık, TÜFE günü"),
         ("Taze meyve ve sebze özel göstergesi", "TÜİK SDMX API", "DF_TUFE_SDMX_TT06, OKTG_2_2_1_1", "TÜİK endeks", "2005-2026", "Kasım 2026", "Aylık, TÜFE günü"),
         ("Sepet ağırlıkları, 2026 alt kalemler", "TÜİK SDMX API", "DF_TUFE_SDMX_TT04", "TÜİK ağırlık", "2026", "2026", "Yılda bir, şubat"),
         ("Sepet ağırlıkları, 2005-2025 alt kalemler", "Hesaplandı", "Zincir endekslerden çözüldü; ana gruplarda resmî ağırlıkla karşılaştırıldı", "TÜİK ağırlık", "2005-2025", "2025", "Sabit"),
         ("Tarım ürünleri üretici fiyatları", "TÜİK SDMX API", "DF_TARIM_URUNLERI_UFE_DEGISIM_V1, A", "TÜİK endeks", "2010-2026", "Kasım 2026", "Aylık"),
         ("Dolar ve euro kuru", "TCMB EVDS API", "TP.DK.USD.A, TP.DK.EUR.A", "EVDS günlük", "2004-2026", "31 Aralık 2026", "Her iş günü"),
         ("Brent petrol", "TCMB EVDS API", "TP.BRENTPETROL.EUBP", "EVDS günlük", "2004-2026", "29 Aralık 2026", "Günlük"),
         ("Yurt içi üretici fiyatları", "TCMB EVDS API", "TP.YURTICIUFE.BE36, .C, .C10, .D", "EVDS aylık", "2004-2026", "Kasım 2026", "Aylık, TÜFE günü"),
         ("Piyasa Katılımcıları Anketi", "TCMB EVDS API", "TP.PKAUO.S01.A/B/C/D/E.U, TP.PKAUO.S05.C.U", "EVDS aylık", "2005-2026", "Aralık 2026", "Aylık"),
         ("Hal fiyatları", "İzmir Büyükşehir Belediyesi açık veri", "openapi.izmir.bel.tr, sebzemeyve; acikveri.bizizmir.com", "Hal", "2006-2026", "31 Aralık 2026", "Günlük"),
         ("Asgari ücret", "Çalışma ve Sosyal Güvenlik Bakanlığı", "2027: 22 Aralık 2026 duyurusu, net 36.521 TL", "EVDS aylık, Varsayımlar", "2004-2027", "Ocak 2027", "Yılda bir")]
    for p, r in enumerate(t):
        for q, v in enumerate(r):
            put(s, f"{L(1 + q)}{4 + p}", v, al=Alignment(wrap_text=True, vertical="top"))
    r = 6 + len(t)
    sub(s, f"A{r}", "Yeni ay nasıl eklenir")
    for p, v in enumerate([
        "1. En kolayı: TÜFE açıklandıktan sonra Claude'dan dosyayı yenilemesini isteyin. Veriyi TÜİK ve EVDS API'lerinden çeker, denklemleri yeniden kestirir, dosyayı baştan kurar.",
        "2. Elle: 'TÜİK endeks' sayfasında o ayın sarı satırını doldurun (manşet, taze gösterge, sınıflar). 'EVDS aylık' sayfasında Yİ-ÜFE'leri girin. Model o ayı gerçekleşme sayar ve sonraki ayları ona göre yeniden hesaplar. Ayları sırayla girin.",
        "3. Kur ve petrol: 'EVDS günlük' tablosunun altına yeni gün ekleyebilirsiniz. Bu, 12 aylık yolun başlangıç kurunu günceller.",
        "4. Elle girişte katsayılar değişmez; yeniden kestirim için birinci yol gerekir.",
        "API anahtarları güvenlik için bu dosyada yoktur; dosya API'lere kendisi bağlanmaz."]):
        put(s, f"A{r + 1 + p}", v, al=Alignment(wrap_text=True, vertical="top"))
        s.merge_cells(f"A{r + 1 + p}:G{r + 1 + p}")
        s.row_dimensions[r + 1 + p].height = 30
    for c, w in zip("ABCDEFG", (46, 30, 48, 24, 13, 17, 20)):
        s.column_dimensions[c].width = w


def start(s):
    title(s, "TÜFE tahmin modeli")
    put(s, "A2", "Veri 31 Aralık 2026 itibarıyla. Son resmî TÜFE: Kasım 2026.", font(color=MUTE))
    sub(s, "A4", "Ne işe yarar")
    put(s, "A5", "TÜFE'yi 28 kaleme ayırır, her kalemi kendi denklemiyle 12 ay ileriye tahmin eder ve TÜİK'in yöntemiyle toplar. Kur, petrol, ücret ve zam varsayımlarını siz değiştirirsiniz, bütün sonuçlar yeniden hesaplanır.")
    sub(s, "A7", "Nasıl kullanılır")
    for p, v in enumerate(["1. 'Varsayımlar' sayfasında senaryoyu seçin ya da 'Benim senaryom' sütununu doldurun. Yalnız sarı hücreler değiştirilir.",
                           "2. Bir kaleme zam bekliyorsanız aynı sayfanın altındaki tabloya puan olarak yazın.",
                           "3. Sonucu 'Özet' sayfasında okuyun; 31 Aralık nötr tahminiyle farkı yanında durur."]):
        put(s, f"A{8 + p}", v)
    sub(s, "A12", "Sayfalar")
    t = [("Özet", "Aylık ve yıllık tahmin, hata bandı, anketle karşılaştırma, grafikler"),
         ("Varsayımlar", "Senaryolar, aylık kur yolu, kalemlere zam eklemek için tablo"),
         ("Kalemler / Katkılar / Gruplar", "28 kalemin artışı, TÜFE'ye katkısı, beş ana grup"),
         ("Nedenler", "Tahminin ne kadarı mevsimden, kurdan, ücretten, kalemin kendi geçmişinden geliyor"),
         ("Duyarlılık", "Kur, petrol, ücret ve zamların etkisi, puan"),
         ("İsabet", "2013'ten beri geçmiş tahminler ve anketle karşılaştırma; dönemi siz seçersiniz"),
         ("Denklem kur", "Seçtiğiniz kalemin denklemini Excel içinde kestirir"),
         ("Seri / Endeks / Hesap / Katsayılar / Hal", "Modelin motoru: bütün adımlar formül olarak"),
         ("TÜİK endeks / TÜİK ağırlık / EVDS aylık / EVDS günlük", "Ham veri, seri kodlarıyla"),
         ("Kalem ağırlık / Taze ayrım / Yeni ay / Göreli / Bant / Önsel / Gözlem ağırlığı", "Ara hesaplar"),
         ("Kaynaklar / Kontrol", "Verinin nereden geldiği, yenileme adımları, doğruluk kontrolleri")]
    for p, (n, v) in enumerate(t):
        put(s, f"A{13 + p}", n, BOLD, al=WRAP)
        put(s, f"B{13 + p}", v, al=WRAP)
        s.row_dimensions[13 + p].height = 30 if len(n) > 52 else 17
    r = 14 + len(t)
    sub(s, f"A{r}", "Formül olmayanlar")
    for p, v in enumerate(["Tahminde kullanılan katsayılar sayıdır. Ayarları 108 seçenek arasından denklem başına tek tek arandığı için bu arama Excel'de yapılamıyor. Seçilmiş ayarla kestirimin kendisi 'Denklem kur' sayfasında formüldür.",
                           "Geçmiş tahminler (İsabet) sayıdır: her ay için model o günkü veriyle baştan kurulmuştu.",
                           "Hal sınıf değerleri sayıdır: 513 bin günlük fiyattan hesaplandı."]):
        put(s, f"A{r + 1 + p}", v)
    r += 5
    sub(s, f"A{r}", "Ne kadar güvenilir")
    for p, v in enumerate(["Bu ay ve sonraki iki ayda piyasa anketiyle başa baş. 12 ay sonrası için anket daha isabetli; oradaki sonucu senaryo karşılaştırması olarak okuyun.",
                           "Ocakta belirsizlik yüksek: yeni sigara vergisi ve elektrikte destekli tüketim sınırının düşmesi modelde ayrıca hesaplanmıyor."]):
        put(s, f"A{r + 1 + p}", v)
    r += 4
    sub(s, f"A{r}", "Renkler")
    put(s, f"A{r + 1}", "Sarı zemin: sizin değiştirebileceğiniz hücre", fill=FILL_IN)
    put(s, f"A{r + 2}", "Mavi yazı: veri ya da sabit sayı", font(color="0000FF"))
    put(s, f"A{r + 3}", "Siyah yazı: formül")
    put(s, f"A{r + 4}", "Yeşil yazı: başka sayfadan alınan değer", font(color="008000"))
    s.column_dimensions["A"].width, s.column_dimensions["B"].width = 58, 90


def summary(s, x, scen):
    row, I0, months, EM, EC = x["row"], x["I0"], x["months"], x["EM"], x["EC"]
    IY, IM, RF = x["IY"], x["IM"], x["RF"]
    title(s, "TÜFE tahmini", scen)
    p, add = neutral(x)
    c = x["mod"].run(*p, add=add)
    ref = [(100 * (np.exp(c["cpi"][I0 + h] / 100) - 1), annual(x, c, h)) for h in range(13)]
    x["ref"] = ref
    k = [("Aralık 2026 aylık, %", f"=Endeks!{IM}{RF}", ref[0][0], f"={EM}{EC['s0']}{RF}", "0.00"),
         ("Ocak 2027 aylık, %", f"=Endeks!{IM}{RF + 1}", ref[1][0], f"={EM}{EC['s1']}{RF}", "0.00"),
         ("Şubat 2027 aylık, %", f"=Endeks!{IM}{RF + 2}", ref[2][0], f"={EM}{EC['s2']}{RF}", "0.00"),
         ("2026 sonu yıllık, %", f"=Endeks!{IY}{RF}", ref[0][1], f"={EM}{EC['sye']}{RF}", "0.0"),
         ("2027 sonu yıllık, %", f"=Endeks!{IY}{RF + 12}", ref[12][1], f"={EM}{EC['s12']}{RF}", "0.0")]
    head(s, 4, ["", "Bu senaryo", "31 Aralık nötr tahmini", "Fark", "Piyasa anketi, Aralık"])
    for q, (n, f, r0, sv, fmt) in enumerate(k):
        r = 5 + q
        put(s, f"A{r}", n, BOLD)
        put(s, f"B{r}", f, font(bold=True, size=13, color=NAVY), fmt, al=CEN)
        put(s, f"C{r}", float(r0), font(color="0000FF"), fmt, al=CEN)
        put(s, f"D{r}", f"=ROUND(B{r}-C{r},4)", None, "+0.00;-0.00;0.00", al=CEN)
        put(s, f"E{r}", sv, font(color="008000"), fmt, al=CEN)
        s.row_dimensions[r].height = 20
    put(s, "A10", "Anketin 12 aylık beklentisi Aralık 2027 içindir. Piyasa anketi: TCMB Piyasa Katılımcıları Anketi.", font(color=MUTE))
    head(s, 12, ["Ay", "Aylık, %", "Alt sınır", "Üst sınır", "Yıllık, %", "Alt sınır", "Üst sınır", "Nötr yıllık, 31 Aralık", "USD/TRY, ay ort.", "Durum"], h=44)
    for h in range(-24, 13):
        r, j = 13 + 24 + h, I0 + h
        fc = h >= 0
        bold = BOLD if fc else None
        put(s, f"A{r}", months[j].to_pydatetime(), bold, MON, al=LEFT)
        put(s, f"B{r}", f"=Endeks!{IM}{row(j)}", bold, "0.00")
        put(s, f"E{r}", f"=Endeks!{IY}{row(j)}", bold, "0.0")
        if fc:
            b, y, st = L(2 + h), L(17 + h), f"Seri!{x['ST']}{row(j)}=\"tahmin\""
            for c_, f, fm_ in (("C", f"B{r}+Bant!{b}5", "0.00"), ("D", f"B{r}+Bant!{b}6", "0.00"), ("F", f"E{r}+Bant!{y}5", "0.0"), ("G", f"E{r}+Bant!{y}6", "0.0")):
                put(s, f"{c_}{r}", f'=IF({st},{f},"")', font(color=MUTE), fm_)
            put(s, f"H{r}", float(ref[h][1]), font(color="0000FF"), "0.0")
            put(s, f"I{r}", f"=Varsayımlar!{b}25", font(color="008000"), "0.00")
        put(s, f"J{r}", f"=Seri!{x['ST']}{row(j)}", font(color=MUTE), al=CEN)
    put(s, "A51", "Sınırlar: Haziran 2023'ten beri hataların kabaca yüzde 70'inin kaldığı aralık. Uzak aylar az sayıda hatadan hesaplandı.", font(color=MUTE))
    for c_, w in zip("ABCDEFGHIJ", (26, 13, 13, 11, 14, 11, 11, 14, 13, 13)):
        s.column_dimensions[c_].width = w
    s.freeze_panes = "A4"
    ch = LineChart()
    from openpyxl.chart.series import SeriesLabel
    for q, (c_, n, clr, w, dash) in enumerate([(5, "Yıllık TÜFE, bu senaryo", NAVY, 30000, None), (6, "Alt sınır", "9AA5B1", 12000, "dash"), (7, "Üst sınır", "9AA5B1", 12000, "dash"), (8, "31 Aralık nötr", AMBER, 16000, "sysDot")]):
        ch.add_data(Reference(s, min_col=c_, min_row=13, max_row=49))
        ch.series[q].tx = SeriesLabel(v=n)
        line(ch, q, clr, w, dash)
    ch.set_categories(Reference(s, min_col=1, min_row=13, max_row=49))
    tidy(ch, "Yıllık TÜFE, %", 22, 10.5)
    ch.x_axis.number_format, ch.x_axis.tickLblSkip, ch.y_axis.number_format = M.MON2, 3, "0"
    s.add_chart(ch, "L4")
    ch = BarChart()
    ch.add_data(Reference(s, min_col=2, min_row=25, max_row=49))
    ch.set_categories(Reference(s, min_col=1, min_row=25, max_row=49))
    tidy(ch, "Aylık TÜFE, %: aralıktan itibaren tahmin", 22, 10.5, None)
    ch.series[0].graphicalProperties.solidFill = NAVY
    from openpyxl.chart.marker import DataPoint
    for q in range(12, 25):
        d = DataPoint(idx=q)
        d.graphicalProperties.solidFill = TEAL
        ch.series[0].dPt.append(d)
    ch.x_axis.number_format, ch.x_axis.tickLblSkip, ch.gapWidth, ch.y_axis.number_format = M.MON2, 3, 50, "0"
    s.add_chart(ch, "L27")


def checks(s, x):
    row, I0, months, TE, TC, SC, KW, colT, yrow, YC = (x[k] for k in ("row", "I0", "months", "TE", "TC", "SC", "KW", "colT", "yrow", "YC"))
    title(s, "Doğruluk kontrolleri", "Formülle hesaplanan kontroller. 'Tamam' yazmayan satır varsa sonucu kullanmadan önce bakın.")
    head(s, 4, ["Kontrol", "Değer", "Sınır", "Sonuç"])
    lastb = x["lastb"]
    # monthly reconstruction of the headline from the 28 items
    head(s, 4, ["Ay", "TÜİK manşet, log x100", "28 kalemden kurulan", "Fark"], col=7)
    for j in range(12, I0):
        r, d = 5 + j - 12, row(j - months[j].month)
        w = f"{KW}$B${yrow(months[j].year)}:${lastb}${yrow(months[j].year)}"
        lv = lambda q: f"Endeks!$B${q}:${YC[B[-1]]}${q}"  # noqa: E731
        put(s, f"G{r}", months[j].to_pydatetime(), fmt=MON, al=LEFT)
        put(s, f"H{r}", f"=Seri!{SC['cpi']}{row(j)}", font(color="008000"), "0.000")
        put(s, f"I{r}", f"=100*LN(SUMPRODUCT({w},{lv(row(j))}/{lv(d)})/SUMPRODUCT({w},{lv(row(j) - 1)}/{lv(d)}))", fmt="0.000")
        put(s, f"J{r}", f"=I{r}-H{r}", fmt="0.000")
    e = 4 + I0 - 12
    y26 = e - 10
    ref = x["ref"]
    t = [("28 kalemin toplamı ile TÜİK manşeti, en büyük aylık fark (2006-2026), puan", f"=MAX(MAX(J5:J{e}),-MIN(J5:J{e}))", 0.2, "0.000"),
         ("Aynı fark, yalnız 2026 (resmî ağırlıklarla), puan", f"=MAX(MAX(J{y26}:J{e}),-MIN(J{y26}:J{e}))", 0.03, "0.000"),
         ("Kalem ağırlıklarının toplamı, 1'den en büyük sapma", f"=MAX(MAX({KW}{colT}6:{colT}{yrow(2027)})-1,1-MIN({KW}{colT}6:{colT}{yrow(2027)}))", 1e-9, "0.0E+00"),
         ("Katkıların toplamı ile aylık TÜFE, en büyük fark, puan", f"=MAX(ABS(MAX(Katkılar!B{5 + NB}-Katkılar!B{6 + NB},Katkılar!N{5 + NB}-Katkılar!N{6 + NB})),ABS(Katkılar!H{5 + NB}-Katkılar!H{6 + NB}))", 0.01, "0.0E+00"),
         ("Nedenler toplamı ile TÜFE farkı (hal düzeltmesi hariç aylar), puan", f"=MAX(ABS(Nedenler!C{7 + len(KG)}),ABS(Nedenler!N{7 + len(KG)}))", 0.15, "0.000"),
         ("Seçili kalemin Excel'de kestirilen katsayıları ile kullanılanlar", "='Denklem kur'!B7", 1e-5, "0.0E+00"),
         ("Nötr senaryoda 2027 sonu tahmini ile asıl modelin farkı, puan", "=IF(AND(Varsayımlar!B4=\"Nötr\",COUNT(Varsayımlar!B23:N23)=0,COUNT(Varsayımlar!B32:N59)=0,'Taze ayrım'!G%d=0),ABS(Endeks!%s%d-%r),0)" % (x["RF"], x["IY"], x["RF"] + 12, float(ref[12][1])), 1e-4, "0.0E+00")]
    for p, (n, f, lim, fm) in enumerate(t):
        r = 5 + p
        put(s, f"A{r}", n, al=WRAP)
        put(s, f"B{r}", f, BOLD, fm)
        put(s, f"C{r}", lim, font(color="0000FF"), fm)
        put(s, f"D{r}", f'=IF(B{r}<=C{r},"Tamam","Bakın")', BOLD, al=CEN)
    s.conditional_formatting.add("D5:D11", FormulaRule(formula=['D5="Bakın"'], fill=PatternFill("solid", bgColor="F6C7B6")))
    put(s, "A13", "Son kontrol yalnız nötr senaryoda ve yargı eklenmemişken anlamlıdır; başka durumda 0 yazar.", font(color=MUTE))
    for c, w in zip("ABCDEFGHIJ", (76, 12, 11, 11, 3, 3, 11, 14, 14, 11)):
        s.column_dimensions[c].width = w
    s.freeze_panes = "A5"
