import stock_actions_pages as S


def test_exp1_prefix_skips_split_and_inputs():
    names = ["exp1_split_2026-12-31.json", "exp1_inputs_2026-12-31.json", "exp1_2026-12-31.json", "exp1_2026-12-30.json"]
    got = sorted([n for n in names if S.is_day_file(n, "exp1_")], reverse=True)
    assert got == ["exp1_2026-12-31.json", "exp1_2026-12-30.json"]


def test_other_prefixes_unchanged():
    assert S.is_day_file("stock_tasks_2026-12-31.json", "stock_tasks_")
    assert not S.is_day_file("stock_status_2026-12-31_2340.json", "stock_tasks_")
    assert S.is_day_file("vfl15_stock_2026-12-31.json", "vfl15_stock_")
    assert S.is_day_file("order_picks_2026-12-27.json", "order_picks_")
