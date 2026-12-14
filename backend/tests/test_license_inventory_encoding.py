from pathlib import Path

ROOT = Path(__file__).parents[2]


def test_licence_inventories_keep_single_utf8_bom_for_spreadsheet_compatibility() -> None:
    for name in (
        "backend-license-inventory.csv",
        "frontend-license-inventory.csv",
        "infrastructure-license-inventory.csv",
    ):
        content = (ROOT / "docs" / "ms3" / "legal" / name).read_bytes()
        assert content.startswith(b"\xef\xbb\xbf")
        assert content.count(b"\xef\xbb\xbf") == 1
        content.decode("utf-8-sig")
