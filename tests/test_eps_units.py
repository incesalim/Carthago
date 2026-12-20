"""The EPS mint repairs a lost decimal comma even when the misread value
still divides at some factor, as long as the labels name the share unit."""
from __future__ import annotations

import importlib.util
from pathlib import Path

_P = Path(__file__).resolve().parents[1] / "scripts" / "graduations" / "build_eps_full.py"
_spec = importlib.util.spec_from_file_location("build_eps_full", _P)
eps_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(eps_mod)


def test_expected_factor_from_labels():
    ef = eps_mod.expected_factor
    assert ef("Çıkarılmış Adi Hisselerin Ağırlıklı Ortalama Adedi (Bin)", "Hisse Başına Kar (Tam TL)") == 1.0
    assert ef("Çıkarılmış Adi Hisselerin Ağırlıklı Ortalama Adedi (Milyon)", "Hisse Başına Kâr") == 0.001
    assert ef("Çıkarılmış Adi Hisselerin Ağırlıklı Ortalama Adedi (Milyon)",
              "Adi Hisse Başına Kâr/(Zarar) (1.000 Nominal için tam TL tutarı ile gösterilmiştir)") == 1.0
    assert ef("Çıkarılmış Adi Hisselerin Ağırlıklı Ortalama Adedi (Bin)",
              "Adi Hisse Başına Kâr/(Zarar) (1.000 Nominal için tam TL tutarı ile gösterilmiştir)") == 1000.0
    assert ef("Hisse Adedi", "Hisse Başına Kar/(Zarar) (*)") is None


def test_lost_comma_that_divides_at_the_wrong_factor_is_repaired():
    # ODEA 2025Q4: printed (0,414) with shares in thousands; read as -414 it
    # divides at 1,000 (as if shares were units)
    assert eps_mod.repair_eps(-1868165.0, 4510461.0, -414.0, 1.0) == (-0.414, 1.0)
    # AKTIF 2022Q4: printed 1,690
    assert eps_mod.repair_eps(2021038.0, 1193585.0, 1690.0, 1.0) == (1.69, 1.0)
    # BURGAN 2026Q2: per 1,000 nominal, shares in millions, printed 2,452
    assert eps_mod.repair_eps(748000.0, 305000.0, 2452.0, 1.0) == (2.452, 1.0)


def test_correct_reads_are_left_alone():
    # BURGAN 2026Q1: per 1,000 nominal with shares in thousands → factor 1,000
    assert eps_mod.repair_eps(500231.0, 305000000.0, 1.64, 1000.0) == (1.64, 1000.0)
    # HSBC: bare share count in units, no unit in the label → arithmetic only
    assert eps_mod.repair_eps(500349.0, 65229000000.0, 0.007671, None) == (0.007671, 1000.0)
    # AKBNK 2026Q2: shares in millions
    assert eps_mod.repair_eps(34350000.0, 520000.0, 0.06606, 0.001) == (0.06606, 0.001)
    # a label/arithmetic conflict with no integer to repair keeps the as-read result
    assert eps_mod.repair_eps(4127000.0, 135772.0, 0.0304, 1.0) == (0.0304, 0.001)
