"""TÜİK SDMX client: key order, observation reading, and no secret in an error."""

import pytest

from src.tuik import sdmx

FLOWS = b"""<m:Structure xmlns:m="m" xmlns:s="s" xmlns:c="c"><s:Dataflows>
<s:Dataflow id="DF_X" agencyID="TR" version="1.1">
<c:Name xml:lang="tr">Deneme</c:Name><c:Name xml:lang="en">Trial</c:Name>
<s:Structure><Ref id="DSD_X" version="1.5" agencyID="TR"/></s:Structure>
</s:Dataflow></s:Dataflows></m:Structure>"""

STRUCTURE = """<m:Structure xmlns:m="m" xmlns:s="s" xmlns:c="c">
<s:Codelists><s:Codelist id="CL_F"><s:Code id="M"><c:Name xml:lang="en">Monthly</c:Name>
<c:Name xml:lang="tr">Aylık</c:Name></s:Code></s:Codelist></s:Codelists>
<s:DataStructures><s:DimensionList>
<s:Dimension id="AREA" position="2"/>
<s:Dimension id="FREQ" position="1"><s:LocalRepresentation><s:Enumeration>
<Ref id="CL_F" version="1.0"/></s:Enumeration></s:LocalRepresentation></s:Dimension>
<s:TimeDimension id="TIME_PERIOD" position="3"/>
</s:DimensionList></s:DataStructures></m:Structure>""".encode()


class Reply:
    def __init__(self, status, body=None, text="", kind="application/vnd.sdmx.data+csv"):
        self.status_code, self._body, self.text = status, body, text
        self.content = text.encode()
        self.headers = {"content-type": kind}

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body


def client(monkeypatch, replies):
    api = sdmx.TuikSdmx("SECRET-KEY", pause=0)
    sent = []

    def request(method, url, **kw):
        sent.append((method, url, kw))
        return replies.pop(0)

    monkeypatch.setattr(api.s, "request", request)
    return api, sent


def test_catalogue():
    assert sdmx.parse_flows(FLOWS) == [sdmx.Flow("DF_X", "1.1", "Deneme", "Trial", "DSD_X", "1.5")]


def test_series_key_follows_position_not_document_order():
    st = sdmx.parse_structure(STRUCTURE)
    assert st.dimensions == ["FREQ", "AREA"]
    assert st.codelists == {"FREQ": {"M": "Aylık"}, "AREA": {}}


def test_empty_observation_stays_empty():
    rows = sdmx.parse_csv("\ufeffDATAFLOW,FREQ,TIME_PERIOD,OBS_VALUE\nX,M,2026-01,\nX,M,2026-02,0\n")
    assert [r["OBS_VALUE"] for r in rows] == ["", "0"]


def test_refused_key_is_not_quoted(monkeypatch):
    api, _ = client(monkeypatch, [Reply(401, {"error": "invalid_grant", "detail": "SECRET-KEY"})])
    with pytest.raises(sdmx.SdmxError) as e:
        api.login()
    assert "invalid_grant" in str(e.value) and "SECRET-KEY" not in str(e.value)


def test_expired_token_is_renewed_once(monkeypatch):
    ok = {"access_token": "T", "expires_in": 300}
    api, sent = client(
        monkeypatch, [Reply(200, ok), Reply(401), Reply(200, ok), Reply(200, text="A,B\n1,2\n")]
    )
    flow = sdmx.Flow("DF_X", "1.1", "", "", "", "")
    assert api.data(flow, "M.TR", start="2026-01") == [{"A": "1", "B": "2"}]
    method, url, kw = sent[-1]
    assert url.endswith("/data/TR,DF_X,1.1/M.TR")
    assert kw["params"] == {"startPeriod": "2026-01"}
    assert kw["headers"] == {"Authorization": "Bearer T", "Accept": sdmx.CSV}


def test_xml_answer_to_a_csv_request_is_an_error_not_an_empty_result(monkeypatch):
    ok = {"access_token": "T", "expires_in": 300}
    api, _ = client(monkeypatch, [
        Reply(200, ok), Reply(200, text="<m:GenericData/>", kind="application/xml")])
    with pytest.raises(sdmx.SdmxError, match="got application/xml"):
        api.data(sdmx.Flow("DF_X", "1.1", "", "", "", ""))
