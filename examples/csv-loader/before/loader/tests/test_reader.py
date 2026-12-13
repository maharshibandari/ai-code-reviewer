from loader.reader import load_rows


def test_load_rows_reads_a_header_row(tmp_path):
    path = tmp_path / "sample.csv"
    path.write_text("month,amount\n2026-01,10\n", encoding="utf-8")
    rows = load_rows(str(path))
    assert rows[0]["amount"] == "10"
