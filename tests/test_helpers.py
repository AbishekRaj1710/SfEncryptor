import os

from utils import helpers
from core.key_manager import KeyManager


def test_portable_data_stays_beside_executable(monkeypatch, tmp_path):
    application_root = tmp_path / "portable"
    resource_root = application_root / "_internal"
    application_root.mkdir()
    resource_root.mkdir()
    (application_root / "portable.flag").touch()
    executable = application_root / "SFEncryptor.exe"

    monkeypatch.setattr(helpers.sys, "frozen", True, raising=False)
    monkeypatch.setattr(helpers.sys, "_MEIPASS", str(resource_root), raising=False)
    monkeypatch.setattr(helpers.sys, "executable", str(executable))

    directories = helpers.setup_directories()

    assert directories["base"] == str(resource_root)
    assert directories["app_data"] == str(application_root / "data")
    assert os.path.isdir(directories["keys"])


def test_existing_settings_and_key_index_are_migrated(monkeypatch, tmp_path):
    data_home = tmp_path / "user-data"
    legacy_directory = data_home / "SF FileManager"
    legacy_keys = legacy_directory / "keys"
    legacy_keys.mkdir(parents=True)
    (legacy_directory / "settings.json").write_text('{"theme": "dark"}', encoding="utf-8")
    (legacy_keys / "key_store.json").write_text("[]", encoding="utf-8")
    monkeypatch.setattr(helpers.sys, "frozen", False, raising=False)
    monkeypatch.setattr(helpers.sys, "platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(data_home))

    directories = helpers.setup_directories()

    assert directories["app_data"] == str(data_home / "SF-Encryptor")
    assert (data_home / "SF-Encryptor" / "settings.json").read_text(
        encoding="utf-8"
    ) == '{"theme": "dark"}'
    assert (data_home / "SF-Encryptor" / "keys" / "key_store.json").read_text(
        encoding="utf-8"
    ) == "[]"


def test_key_manager_records_the_actual_key_file_path(tmp_path):
    key_file = tmp_path / "generated.key"
    key_file.write_text("base64-key", encoding="ascii")
    key_store = tmp_path / "key_store.json"
    manager = KeyManager(str(key_store))

    manager.add_key(
        name=key_file.name,
        key_type="AES-256-GCM",
        path=str(key_file),
        metadata={"key_format": "base64"},
    )

    stored_key = manager.get_key_by_name(key_file.name)
    assert stored_key["path"] == str(key_file)
    assert stored_key["type"] == "AES-256-GCM"
    assert stored_key["metadata"]["key_format"] == "base64"
