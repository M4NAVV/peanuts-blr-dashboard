"""store_flows (11 Dec 2026): online orders + stock out at the end of the manager pack — made-up files, no Drive."""
import datetime as dt

import store_flows as FL

ADV = '''"Status","Destination","AdviceNo","AdviceDate","Remarks","DueDate","Barcode","ItemName","Division","Section","Cat1","Cat2","Cat4","RSP","OrderQty","PacketQty","CancelledQty","TransferredQty","OrderPendingQty","PacketPendingQty","BrownTape"
"Open","Vedant Fashions Limited","BT1","01-12-2026 00:00:00","x-BT-1","","1","a","","","","","","100","1.000","1.000","","1.000","0","0","Yes"
"Open","Vedant Fashions Limited","BT2","02-12-2026 00:00:00","x-BT-2","","2","b","","","","","","100","1.000","0.000","","0.000","1","1","Yes"
"Open","Vedant Fashions Limited","BT2","02-12-2026 00:00:00","x-BT-2","","3","c","","","","","","100","1.000","1.000","","1.000","0","0","Yes"
"Open","Vedant Fashions Limited","BT3","10-12-2026 00:00:00","x-BT-3","","4","d","","","","","","100","1.000","0.000","","0.000","1","1","Yes"
"Open","Tripac - Ranchi 4","STFGR/0001/26-27","01-12-2026 00:00:00","to Ranchi","08-12-2026 00:00:00","5","e","","","","","","100","1.000","0.000","","0.000","1","1","No"
"Open","Peanuts Retail Pvt. Ltd. - M.G. Road","STFGR/0002/26-27","05-12-2026 00:00:00","to MG","12-12-2026 00:00:00","7","g","","","","","","100","1.000","0.000","","0.000","1","1","No"
"Open","Peanuts Retail Pvt. Ltd. - M.G. Road","STFGR/0002/26-27","05-12-2026 00:00:00","to MG","12-12-2026 00:00:00","8","h","","","","","","100","1.000","1.000","","1.000","0","0","No"
"Open","Sugan Lifestyle - T.Nagar","STFGR/0003/26-27","20-11-2026 00:00:00","to Sugan","27-11-2026 00:00:00","9","i","","","","","","100","2.000","2.000","","2.000","0","0","No"
"Open","Vedant Fashions Limited","NONGR/0001/26-27","03-12-2026 00:00:00","to VFL","","10","j","","","","","","100","1.000","0.000","","0.000","1","1","No"
"Open","Vedant Fashions Limited","BT0","15-11-2026 00:00:00","x-BT-0","","6","f","","","","","","100","1.000","1.000","","1.000","0","0","Yes"
'''
GRT = '''"DocDate","GSTDOCno","DocNo","ReturnQty","TaxAmt","GrossAmt","CGSTAmt","SGSTAmt","IGSTAmt"
"10-12-2026 00:00:00","D1","GRT/1","2.000","0","1000.00","0","0","0"
"05-12-2026 00:00:00","D2","GRT/2","1.000","0","500.00","0","0","0"
"03-12-2026 00:00:00","D3","GRT/3","3.000","0","3000.00","0","0","0"
"20-11-2026 00:00:00","D4","GRT/4","1.000","0","200.00","0","0","0"
"02-12-2026 00:00:00","D5","GRT/5","1.000","0","50.00","0","0","0"
'''
EINV = '''"DOCUMENT_NUMBER","SHIPPING_LEGAL_NAME"
"D1",""
"D2","Peanuts Retail Pvt. Ltd. - M.G. Road"
"D3","MH Ventures Pvt.Ltd. - Jayanagar"
"D3","MH Ventures Pvt.Ltd. - Jayanagar"
"D4","Vedant Fashions Limited"
'''
ASOF = dt.date(2026, 12, 10)


def inp():
    return FL.parse({"GRT_Advice_FY": {112: ADV}, "GoodsReturn_FY": {112: GRT}, "GRT_EInvoice_FY": {112: EINV}})


def test_orders_count_browntape_only_and_packed_needs_every_item():
    rows = {r["p"].split(" ")[0]: r for r in FL.order_rows(inp(), 112, ASOF)}
    assert rows["DAY"]["n"] == 1 and rows["DAY"]["pk"] == 0 and rows["DAY"]["old"] == 0 and rows["DAY"]["op"] == 1
    m = rows["MTD"]                              # BT1 packed; BT2 half packed, 8 days old = not packed after 2 days;
    assert (m["n"], m["pk"], m["op"], m["old"]) == (3, 1, 1, 1)      # BT3 assigned today = open; STF rows not counted
    assert round(m["pct"], 1) == 33.3
    assert rows["YTD"]["n"] == 4 and rows["YTD"]["pk"] == 2


def test_no_orders_is_empty_not_zero_rows():
    assert FL.order_rows(inp(), 58, ASOF) == []


def test_grt_destinations_and_totals():
    rows, tot = FL.grt_rows(inp(), 112, ASOF)
    by = {r["d"]: r for r in rows}
    assert by["To VFL"]["DAYq"] == 2 and by["To VFL"]["MTDv"] == 1000 and by["To VFL"]["YTDv"] == 1200   # blank ship-to = VFL
    assert by["To our stores"]["MTDq"] == 1 and by["To other franchisees"]["MTDv"] == 3000
    assert by["Destination not known"]["MTDv"] == 50                 # a GRT with no e-invoice line is named, not dropped
    assert tot["MTDv"] == 4550 and tot["YTDq"] == 8 and tot["DAYv"] == 1000
    assert sum(r["YTDv"] or 0 for r in rows) == tot["YTDv"]
    assert round(by["To other franchisees"]["MTDp"], 1) == round(3 / 7 * 100, 1) and tot["MTDp"] == 100.0
    assert abs(sum(r["MTDp"] or 0 for r in rows) - 100) < 1e-9


def test_top_destinations_leave_out_vfl():
    top = FL.top_destinations(inp(), 112, ASOF)
    assert [n for n, _ in top] == ["MH Ventures Pvt.Ltd. - Jayanagar", "M.G. Road"]


def test_store_transfers_use_their_own_due_date_and_leave_out_returns_to_vfl():
    rows = {r["p"].split(" ")[0]: r for r in FL.order_rows(inp(), 112, ASOF, "stf")}
    m = rows["MTD"]          # STF1 due 8 Dec, not packed = late; STF2 half packed, due 12 Dec = open; NONGR not a transfer
    assert (m["n"], m["pk"], m["op"], m["old"]) == (2, 0, 1, 1)
    y = rows["YTD"]          # + STF3 from November, packed
    assert (y["n"], y["pk"], y["op"], y["old"]) == (3, 1, 1, 1)
    assert rows["DAY"]["n"] == 0 and rows["DAY"]["pct"] is None
