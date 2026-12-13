import pytest

pytest.importorskip("PyQt6.QtWidgets", exc_type=ImportError)

from core.plugin_manager import PluginManager
from ui.tabs.crypto_tab import CryptoWorker


def _plugin_manager():
    return PluginManager({"enabled_plugins": {}})


def test_worker_encrypts_and_decrypts_a_file(tmp_path):
    source = tmp_path / "source.txt"
    encrypted_dir = tmp_path / "encrypted"
    decrypted_dir = tmp_path / "decrypted"
    source.write_bytes(b"secure file contents")

    encrypt_worker = CryptoWorker(
        _plugin_manager(),
        {
            "is_encrypt": True,
            "algorithm": "AES-256-GCM",
            "input_path": str(source),
            "output_path": str(encrypted_dir),
            "use_password": True,
            "password": "correct horse battery staple",
            "key_file_path": None,
            "checksum": True,
            "delete_original": False,
            "shredding_passes": 0,
        },
    )
    encrypt_worker.run()

    encrypted = encrypted_dir / "source.txt.enc"
    assert encrypted.is_file()
    assert (encrypted_dir / "source.txt.enc.sha256").is_file()

    decrypt_worker = CryptoWorker(
        _plugin_manager(),
        {
            "is_encrypt": False,
            "algorithm": "AES-256-GCM",
            "input_path": str(encrypted),
            "output_path": str(decrypted_dir),
            "use_password": True,
            "password": "correct horse battery staple",
            "key_file_path": None,
        },
    )
    decrypt_worker.run()

    assert (decrypted_dir / "source.txt").read_bytes() == source.read_bytes()


def test_worker_does_not_overwrite_existing_output(tmp_path):
    source = tmp_path / "source.txt"
    output_dir = tmp_path / "output"
    output_dir.mkdir()
    source.write_text("new data", encoding="utf-8")
    existing_output = output_dir / "source.txt.enc"
    existing_output.write_bytes(b"existing")

    worker = CryptoWorker(
        _plugin_manager(),
        {
            "is_encrypt": True,
            "algorithm": "AES-256-GCM",
            "input_path": str(source),
            "output_path": str(output_dir),
            "use_password": True,
            "password": "test password",
            "key_file_path": None,
            "checksum": False,
            "delete_original": False,
            "shredding_passes": 0,
        },
    )

    worker.run()

    assert existing_output.read_bytes() == b"existing"
