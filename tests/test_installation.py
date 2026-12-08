from pathlib import Path

from ses_mcp.config import Settings
from ses_mcp.installation import installation_info


def test_missing_installation_is_not_ready(tmp_path: Path) -> None:
    settings = Settings(tmp_path / "missing", tmp_path / "runs", (tmp_path,))
    result = installation_info(settings)
    assert result["mcp_server_version"] == "0.2.0"
    assert result["ready"] is False
    assert {issue["code"] for issue in result["issues"]} == {"missing_executable", "missing_printer_control"}


def test_import_string_is_advisory_not_a_readiness_failure(tmp_path: Path) -> None:
    installation = tmp_path / "ses"
    installation.mkdir()
    (installation / "SES41.exe").write_bytes(b"header DFORMSG.DLL footer")
    (installation / "Printer.ctl").write_text("test")
    settings = Settings(installation, tmp_path / "runs", (tmp_path,))
    result = installation_info(settings)
    assert result["ready"] is True
    assert result["issues"] == []
    assert result["notes"]


def test_third_party_files_are_inventoried_but_disabled(tmp_path: Path) -> None:
    installation = tmp_path / "ses"
    tools = installation / "in and output"
    tools.mkdir(parents=True)
    (installation / "SES41.exe").write_bytes(b"exe")
    (installation / "Printer.ctl").write_text("ctl")
    (tools / "Next-Out.exe").write_bytes(b"third party")
    (tools / "~$Next-In 4.3.xlsm").write_bytes(b"temporary lock")
    settings = Settings(installation, tmp_path / "runs", (tmp_path,), third_party_dir=tools)
    result = installation_info(settings)
    assert result["third_party_tools"]["available"] is True
    assert result["third_party_tools"]["execution_enabled"] is False
    assert result["third_party_tools"]["files"][0]["name"] == "Next-Out.exe"

