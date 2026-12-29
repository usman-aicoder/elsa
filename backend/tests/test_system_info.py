from app.system_info import cpu_temp_c


def test_cpu_temp_reads_millidegrees(tmp_path):
    f = tmp_path / "temp"
    f.write_text("49875\n")
    assert cpu_temp_c(f) == 49.9


def test_cpu_temp_missing_file_is_none(tmp_path):
    assert cpu_temp_c(tmp_path / "nope") is None
