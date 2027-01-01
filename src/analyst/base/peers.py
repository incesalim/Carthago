"""Who a bank is compared with. The licence classes are those of web/app/lib/bank_names.ts (a test holds the two together)."""

LICENCE = {
    **dict.fromkeys("ZIRAAT HALKB VAKBN ZIRAATD AKBNK ISCTR YKBNK SKBNK ANADOLU FIBA COLENDI GARAN DENIZ QNBFB TEB BURGAN ALNTF ODEA ATBANK HSBC ING ICBCT ENPARA".split(), "deposit"),
    **dict.fromkeys("ALBRK KUVEYT TFKB EMLAK VAKIFK ZIRAATK DUNYAK HAYATK TOMK".split(), "participation"),
    **dict.fromkeys("TSKB EXIM KLNMA AKTIF PASHA TAKAS".split(), "development and investment"),
}
NOT_A_PEER = {"TAKAS"}  # the clearing house: in the data, but no bank is compared with it
LARGE = {"ZIRAAT", "HALKB", "VAKBN", "AKBNK", "ISCTR", "YKBNK", "GARAN", "DENIZ", "QNBFB", "TEB"}


def group_of(bank: str) -> str:
    """The closest comparison: large and smaller deposit banks differ more from each other than licences do."""
    licence = LICENCE.get(bank, "other")
    if licence == "deposit":
        return "large deposit banks" if bank in LARGE else "smaller deposit banks"
    return {"participation": "participation banks", "development and investment": "development and investment banks"}.get(licence, "other")


GROUPS = ("large deposit banks", "smaller deposit banks", "participation banks", "development and investment banks")
