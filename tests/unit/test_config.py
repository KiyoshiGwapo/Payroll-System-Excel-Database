from payroll import config


def test_paths_are_inside_project_root():
    for d in (config.DATA_DIR, config.BACKUP_DIR, config.EXPORT_DIR, config.TEMP_DIR):
        assert d.is_relative_to(config.PROJECT_ROOT)


def test_temp_dir_name():
    assert config.TEMP_DIR.name == "Temporary Files"


def test_project_root_contains_docs():
    assert (config.PROJECT_ROOT / "docs" / "RULES.md").exists()
