from fmdesk.cli import main


def test_extract_command_prints_fields_with_sources_and_accuracy(tmp_path, capsys):
    assert main(["generate", "--scenario", "good_a", "--out", str(tmp_path)]) == 0
    capsys.readouterr()
    assert main(["extract", str(tmp_path / "good_a"), "--provider", "text"]) == 0
    out = capsys.readouterr().out
    assert "net_pay" in out and "p.1" in out and "text_layer" in out
    assert "field accuracy vs ground truth: 100.0%" in out


def test_extract_unknown_provider_and_off_provider_are_clean_errors(tmp_path, capsys):
    assert main(["generate", "--scenario", "good_a", "--out", str(tmp_path)]) == 0
    capsys.readouterr()
    assert main(["extract", str(tmp_path / "good_a"), "--provider", "anthropic"]) == 2
    assert "off" in capsys.readouterr().err
