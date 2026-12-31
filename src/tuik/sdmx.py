"""TÜİK's official SDMX 2.1 web service (keyed REST API), read-only client.

Guide: https://veriportali.tuik.gov.tr/tr/sdmx-web-service-documentation
The key comes from the Veri Portalı account of a person who verified a phone
number. It buys a short-lived access token; every call carries that token.

Not used by the refresh pipeline yet: `scripts/probe_tuik_sdmx.py` reads the
catalogue and sample series with it so a move off EVDS can be decided on what
the service really returns. Error messages never carry a response body from the
token endpoint, the key or the token.
"""
from __future__ import annotations

import csv
import io
import time
from dataclasses import dataclass, field

import requests
from lxml import etree

TOKEN_URL = "https://giris.tuik.gov.tr/realms/web/protocol/openid-connect/token"
BASE = "https://nsiws.tuik.gov.tr/rest/"
CLIENT_ID = "nsi-ws-consumer"
# The guide says `?format=SDMX-CSV`; the service answers that with XML and a
# 200. It does honour this header (measured 2026-12-31).
CSV = "application/vnd.sdmx.data+csv;version=1.0.0"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"


class SdmxError(RuntimeError):
    """A request the service refused; `status` is the HTTP code."""

    def __init__(self, status: int, path: str, note: str = ""):
        self.status = status
        super().__init__(f"HTTP {status} for {path}{': ' + note if note else ''}")


@dataclass(frozen=True)
class Flow:
    id: str
    version: str
    name_tr: str
    name_en: str
    dsd_id: str
    dsd_version: str


@dataclass
class Structure:
    """A dataflow's series key, in key order, with each dimension's codes."""

    dimensions: list[str] = field(default_factory=list)
    codelists: dict[str, dict[str, str]] = field(default_factory=dict)  # dim → code → label


def _local(el, tag: str):
    return el.xpath(f".//*[local-name()='{tag}']")


def _names(el) -> dict[str, str]:
    return {
        n.get(XML_LANG, ""): (n.text or "").strip()
        for n in el.xpath("./*[local-name()='Name']")
    }


def _parse_xml(raw: bytes):
    # No DTD, entity or network resolution: the document is remote input.
    return etree.fromstring(
        raw, etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True)
    )


def parse_flows(raw: bytes) -> list[Flow]:
    flows = []
    for f in _local(_parse_xml(raw), "Dataflow"):
        ref = f.xpath("./*[local-name()='Structure']/*[local-name()='Ref']")
        names = _names(f)
        flows.append(
            Flow(
                id=f.get("id", ""),
                version=f.get("version", ""),
                name_tr=names.get("tr", ""),
                name_en=names.get("en", ""),
                dsd_id=ref[0].get("id", "") if ref else "",
                dsd_version=ref[0].get("version", "") if ref else "",
            )
        )
    return flows


def parse_structure(raw: bytes) -> Structure:
    root = _parse_xml(raw)
    lists: dict[str, dict[str, str]] = {}
    for cl in _local(root, "Codelist"):
        codes = {}
        for c in cl.xpath("./*[local-name()='Code']"):
            names = _names(c)
            codes[c.get("id", "")] = names.get("tr") or names.get("en") or ""
        lists[cl.get("id", "")] = codes
    out = Structure()
    dims = root.xpath("//*[local-name()='DimensionList']/*[local-name()='Dimension']")
    for d in sorted(dims, key=lambda d: int(d.get("position") or 0)):
        dim = d.get("id", "")
        out.dimensions.append(dim)
        ref = d.xpath(".//*[local-name()='Enumeration']/*[local-name()='Ref']")
        out.codelists[dim] = lists.get(ref[0].get("id", ""), {}) if ref else {}
    return out


def parse_csv(text: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(text.lstrip("\ufeff"))))


class TuikSdmx:
    def __init__(self, api_key: str, timeout: int = 40, attempts: int = 4, pause: float = 1.0):
        if not api_key.strip():
            raise ValueError("no TÜİK API key")
        self._key = api_key.strip()
        self._token = ""
        self._expires = 0.0
        self.token_ttl: int | None = None
        self.timeout = timeout
        self.attempts = attempts
        self.pause = pause
        self.s = requests.Session()

    def _send(self, method: str, url: str, **kw) -> requests.Response:
        """One request; what can pass on its own (no connection, 429, 5xx) is retried."""
        for i in range(self.attempts):
            last = i == self.attempts - 1
            try:
                r = self.s.request(method, url, timeout=self.timeout, **kw)
            except (requests.Timeout, requests.ConnectionError):
                if last:
                    raise
            else:
                if last or not (r.status_code == 429 or r.status_code >= 500):
                    return r
            time.sleep(self.pause * 5 * (i + 1))
        raise AssertionError("unreachable")

    def login(self) -> None:
        """Trade the key for a short-lived access token."""
        r = self._send(
            "POST",
            TOKEN_URL,
            data={"grant_type": "password", "client_id": CLIENT_ID, "api_key": self._key},
        )
        try:
            body = r.json()
        except ValueError:
            body = {}
        token = body.get("access_token") if isinstance(body, dict) else None
        if r.status_code != 200 or not token:
            # `error` is OAuth's fixed vocabulary (invalid_grant, …); nothing else is quoted.
            raise SdmxError(r.status_code, "token", str(body.get("error", "no token"))[:60])
        self._token = token
        self.token_ttl = int(body.get("expires_in") or 0) or None
        self._expires = time.time() + (self.token_ttl or 60) * 0.8

    def get(self, path: str, params: dict | None = None,
            accept: str | None = None) -> requests.Response:
        if time.time() >= self._expires:
            self.login()
        for retry in (False, True):
            r = self._send(
                "GET", BASE + path, params=params,
                headers={"Authorization": f"Bearer {self._token}"}
                | ({"Accept": accept} if accept else {}),
            )
            if r.status_code == 401 and not retry:
                self.login()
                continue
            break
        time.sleep(self.pause)
        if r.status_code >= 400:
            raise SdmxError(r.status_code, path, " ".join(r.text.split())[:200])
        return r

    def flows(self) -> list[Flow]:
        return parse_flows(self.get("dataflow/TR/all/latest", {"detail": "full"}).content)

    def structure(self, flow: Flow) -> Structure:
        return parse_structure(
            self.get(f"dataflow/TR/{flow.id}/{flow.version}", {"references": "descendants"}).content
        )

    def data(self, flow: Flow, key: str = "", start: str | None = None,
             end: str | None = None) -> list[dict[str, str]]:
        """Observations as dicts. `key` is the dotted series key; empty = every
        series. A key must not end in a dot: the web server drops it and answers 404."""
        params = {}
        if start:
            params["startPeriod"] = start
        if end:
            params["endPeriod"] = end
        path = f"data/TR,{flow.id},{flow.version}" + (f"/{key}" if key else "")
        r = self.get(path, params, accept=CSV)
        kind = r.headers.get("content-type", "")
        if "csv" not in kind:
            raise SdmxError(r.status_code, path, f"asked for CSV, got {kind[:80]}")
        return parse_csv(r.content.decode("utf-8"))
