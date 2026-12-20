"""The deposit-maturity reader drops sentences the capture took for rows,
and keeps real rows whose cells slid into the label."""
from __future__ import annotations

import importlib.util
from pathlib import Path

_P = Path(__file__).resolve().parents[1] / "scripts" / "graduations" / "build_deposit_maturity_full.py"
_spec = importlib.util.spec_from_file_location("build_deposit_maturity_full", _P)
dm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dm)


def test_prose_rows_are_dropped():
    assert dm._is_prose("yabancı parada oluşacak kur değişimine karşı da korunmasını sağlayan kur korumalı "
                        "mevduat ürünü banka müşterilerine sunulmaktadır. 31 Mart 2024 tarihi itibarıyla TL "
                        "mevduat tutarı bu kapsamdaki 198.139.000 TL (31 Aralık 2023:")
    assert dm._is_prose("toplam mevduat tutarı bu kapsamdaki 1.859.093 TL (31 Aralık 2023: 9.462.207 TL) "
                        "mevduatı içermektedir.")
    assert dm._is_prose("Banka’nın 7 gün ihbarlı mevduata ödediği faiz gideri bulunmamaktadır.")


def test_real_rows_stay():
    assert not dm._is_prose("Tasarruf Mevduatı")
    assert not dm._is_prose("II. Real Persons Participation Accounts Non-Trade TL")
    # cells slid into the label: kept, so its row sum fails and it is quarantined
    assert not dm._is_prose("Döviz Tevdiat Hesabı (*) 102.468.211 -- 17.397.523 22.440.237 "
                            "11.657.806 12.637.550 5.149.373")
