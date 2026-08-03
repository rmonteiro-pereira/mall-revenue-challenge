from shopping_ai.powerbi import verify_powerbi


def test_powerbi_project_is_readable_and_keeps_tmdl_line_endings() -> None:
    result = verify_powerbi()
    assert result["projects"] == 1
    assert result["json_files"] >= 40
    assert result["tmdl_files"] >= 1
