from pathlib import Path

import pytest

from scripts.register_official_fixture import register


def test_registration_rejects_path_outside_fixture_root(tmp_path: Path):
    outside = tmp_path / "outside.pdf"
    outside.write_bytes(b"%PDF-1.4")
    with pytest.raises(ValueError, match="escapes"):
        register("x", outside, fixture_root=tmp_path / "allowed")
