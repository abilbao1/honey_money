"""Form 4 parsing (open-market purchases and discretionary sales) and revenue by segment from XBRL."""
from src.deep import insiders, segments

FORM4 = b"""<?xml version="1.0"?>
<ownershipDocument>
 <reportingOwner><reportingOwnerId><rptOwnerName>Doe Jane</rptOwnerName></reportingOwnerId>
  <reportingOwnerRelationship><isDirector>0</isDirector><isOfficer>1</isOfficer><officerTitle>CFO</officerTitle></reportingOwnerRelationship>
 </reportingOwner>
 <aff10b5One>0</aff10b5One>
 <nonDerivativeTable>
  <nonDerivativeTransaction><transactionDate><value>2026-05-01</value></transactionDate>
   <transactionCoding><transactionCode>S</transactionCode></transactionCoding>
   <transactionAmounts><transactionShares><value>100</value><footnoteId id="F1"/></transactionShares>
    <transactionPricePerShare><value>50</value></transactionPricePerShare></transactionAmounts></nonDerivativeTransaction>
  <nonDerivativeTransaction><transactionDate><value>2026-05-02</value></transactionDate>
   <transactionCoding><transactionCode>S</transactionCode></transactionCoding>
   <transactionAmounts><transactionShares><value>10</value></transactionShares>
    <transactionPricePerShare><value>50</value></transactionPricePerShare></transactionAmounts></nonDerivativeTransaction>
  <nonDerivativeTransaction><transactionDate><value>2026-05-03</value></transactionDate>
   <transactionCoding><transactionCode>F</transactionCode></transactionCoding>
   <transactionAmounts><transactionShares><value>7</value></transactionShares>
    <transactionPricePerShare><value>50</value></transactionPricePerShare></transactionAmounts></nonDerivativeTransaction>
 </nonDerivativeTable>
 <footnotes><footnote id="F1">Sold under a Rule 10b5-1 trading plan adopted on March 1, 2026.</footnote></footnotes>
</ownershipDocument>"""


def test_form4_keeps_open_market_trades_and_spots_the_plan():
    tx = insiders.parse_form4(FORM4)
    assert [(t["code"], t["value"], t["planned"]) for t in tx] == [("S", 5000.0, True), ("S", 500.0, False)]
    assert tx[0]["title"] == "CFO"


XBRL = b"""<?xml version="1.0"?>
<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:xbrldi="http://xbrl.org/2006/xbrldi"
 xmlns:us-gaap="http://fasb.org/us-gaap/2025" xmlns:x="http://x.com">
 <xbrli:context id="a"><xbrli:entity><xbrli:segment>
   <xbrldi:explicitMember dimension="srt:ConsolidationItemsAxis">us-gaap:OperatingSegmentsMember</xbrldi:explicitMember>
   <xbrldi:explicitMember dimension="us-gaap:StatementBusinessSegmentsAxis">x:HokaBrandMember</xbrldi:explicitMember>
  </xbrli:segment></xbrli:entity><xbrli:period><xbrli:startDate>2026-07-01</xbrli:startDate><xbrli:endDate>2026-09-30</xbrli:endDate></xbrli:period></xbrli:context>
 <xbrli:context id="b"><xbrli:entity><xbrli:segment>
   <xbrldi:explicitMember dimension="us-gaap:StatementBusinessSegmentsAxis">x:HokaBrandMember</xbrldi:explicitMember>
  </xbrli:segment></xbrli:entity><xbrli:period><xbrli:startDate>2025-07-01</xbrli:startDate><xbrli:endDate>2025-09-30</xbrli:endDate></xbrli:period></xbrli:context>
 <xbrli:context id="c"><xbrli:entity><xbrli:segment>
   <xbrldi:explicitMember dimension="us-gaap:StatementBusinessSegmentsAxis">x:UggBrandMember</xbrldi:explicitMember>
  </xbrli:segment></xbrli:entity><xbrli:period><xbrli:startDate>2026-07-01</xbrli:startDate><xbrli:endDate>2026-09-30</xbrli:endDate></xbrli:period></xbrli:context>
 <us-gaap:Revenues contextRef="a" unitRef="usd">110</us-gaap:Revenues>
 <us-gaap:Revenues contextRef="b" unitRef="usd">100</us-gaap:Revenues>
 <us-gaap:Revenues contextRef="c" unitRef="usd">90</us-gaap:Revenues>
</xbrli:xbrl>"""


def test_segment_growth_within_one_report():
    rows = {r["label"]: r for r in segments.parse(XBRL, ["Revenues"], ["StatementBusinessSegmentsAxis"])}
    assert rows["Hoka Brand"]["value"] == 110 and rows["Hoka Brand"]["prior"] == 100
    assert abs(rows["Hoka Brand"]["share"] - 110 / 200) < 1e-9
    assert rows["Ugg Brand"]["prior"] is None


def test_news_after_the_cutoff_and_repeated_headlines_are_dropped(tmp_path, monkeypatch):
    import json
    from datetime import date, datetime

    from src.deep import news

    monkeypatch.setattr(news, "cache_dir", lambda: tmp_path)
    ts = lambda d: int(datetime.fromisoformat(d + "T12:00:00").timestamp())
    rows = [{"datetime": ts("2026-11-30"), "headline": "After the cutoff", "source": "x"},
            {"datetime": ts("2026-10-01"), "headline": "Hoka sales slow", "source": "x"},
            {"datetime": ts("2026-09-01"), "headline": "HOKA SALES SLOW", "source": "y"},
            {"datetime": ts("2026-08-01"), "headline": "New CEO named", "source": "z"}]
    monkeypatch.setattr(news, "_month", lambda t, a, b, k, o: [r for r in rows if a <= date.fromtimestamp(r["datetime"]).isoformat() <= b]
                        or ([r for r in rows if date.fromtimestamp(r["datetime"]).isoformat() > "2026-11-22"] if b == "2026-11-22" else []))
    got = news.headlines("DECK", "2026-11-22", online=False)
    assert [(h["id"], h["headline"]) for h in got] == [("N1", "Hoka sales slow"), ("N2", "New CEO named")]
    assert news.check({"themes": [{"tone": "negativo", "headlines": ["N1", "N9"]}]}, {"N1", "N2"})
