from app.reader import count_words


def test_count_words_on_a_small_file(tmp_path):
    path = tmp_path / "a.txt"
    path.write_text("one two\n", encoding="utf-8")
    assert count_words(str(path)) == 2
