from zipfile import ZipFile
from src.skills.packaging import package_runtime_skills

def test_packaging_one_top_level_and_no_code(tmp_path):
    archives=package_runtime_skills("skills",tmp_path)
    assert len(archives)==4
    for archive in archives:
        with ZipFile(archive) as bundle:
            names=bundle.namelist()
            assert len({name.split("/")[0] for name in names})==1
            assert not any("__pycache__" in name or name.endswith(".env") or "/src/" in name for name in names)
