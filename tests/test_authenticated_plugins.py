import base64
import json
import os
import struct
import sys

import pytest
from cryptography.exceptions import InvalidTag

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "plugins"))

from aes_128_gcm_plugin import EncryptorPlugin as AES128Plugin
from aes_192_gcm_plugin import EncryptorPlugin as AES192Plugin
from aes_gcm_plugin import EncryptorPlugin as AES256Plugin
from chacha20_poly1305_plugin import EncryptorPlugin as ChaChaPlugin
from _authenticated_base import DEFAULT_CHUNK_SIZE, MAGIC, LEGACY_ITERATIONS


@pytest.mark.parametrize(
    "plugin_class",
    [AES128Plugin, AES192Plugin, AES256Plugin, ChaChaPlugin],
)
def test_streaming_password_round_trip_and_algorithm_detection(tmp_path, plugin_class):
    plugin = plugin_class()
    plaintext = os.urandom(DEFAULT_CHUNK_SIZE + 37)
    source = tmp_path / "source.bin"
    encrypted = tmp_path / "source.bin.enc"
    decrypted = tmp_path / "restored.bin"
    source.write_bytes(plaintext)

    plugin.encrypt_file(source, encrypted, password="correct horse battery staple")
    assert plugin.get_file_algorithm(encrypted) == plugin.name
    plugin.decrypt_file(encrypted, decrypted, password="correct horse battery staple")

    assert decrypted.read_bytes() == plaintext


def test_streaming_key_file_round_trip_and_empty_file(tmp_path):
    plugin = AES128Plugin()
    key_path = tmp_path / "key.key"
    key_path.write_bytes(base64.b64encode(plugin.generate_key()))
    source = tmp_path / "empty.bin"
    encrypted = tmp_path / "empty.bin.enc"
    decrypted = tmp_path / "restored.bin"
    source.write_bytes(b"")

    plugin.encrypt_file(source, encrypted, key=key_path)
    plugin.decrypt_file(encrypted, decrypted, key=key_path)

    assert decrypted.read_bytes() == b""


def test_raw_key_file_preserves_whitespace_bytes(tmp_path):
    plugin = AES256Plugin()
    key_path = tmp_path / "raw.key"
    key_path.write_bytes(b"\n" + b"k" * 30 + b"\n")
    source = tmp_path / "source.bin"
    encrypted = tmp_path / "source.bin.enc"
    decrypted = tmp_path / "restored.bin"
    source.write_bytes(b"raw key bytes")

    plugin.encrypt_file(source, encrypted, key=key_path)
    plugin.decrypt_file(encrypted, decrypted, key=key_path)

    assert decrypted.read_bytes() == b"raw key bytes"


def test_tampered_file_does_not_publish_partial_plaintext(tmp_path):
    plugin = AES256Plugin()
    source = tmp_path / "source.bin"
    encrypted = tmp_path / "source.bin.enc"
    output = tmp_path / "restored.bin"
    source.write_bytes(os.urandom(DEFAULT_CHUNK_SIZE + 10))
    plugin.encrypt_file(source, encrypted, password="test password")

    payload = bytearray(encrypted.read_bytes())
    payload[-20] ^= 0x01
    encrypted.write_bytes(payload)

    with pytest.raises(InvalidTag):
        plugin.decrypt_file(encrypted, output, password="test password")
    assert not output.exists()
    assert list(tmp_path.glob(".sf-encryptor-*.tmp")) == []


def test_truncated_file_is_rejected_without_overwriting_existing_output(tmp_path):
    plugin = ChaChaPlugin()
    source = tmp_path / "source.bin"
    encrypted = tmp_path / "source.bin.enc"
    output = tmp_path / "restored.bin"
    source.write_bytes(b"important")
    plugin.encrypt_file(source, encrypted, password="test password")
    encrypted.write_bytes(encrypted.read_bytes()[:-1])
    output.write_bytes(b"preserve existing file")

    with pytest.raises(ValueError, match="truncated|authentication tag"):
        plugin.decrypt_file(encrypted, output, password="test password")
    assert output.read_bytes() == b"preserve existing file"


def test_legacy_sfe1_password_file_remains_decryptable(tmp_path):
    plugin = AES256Plugin()
    password = "legacy password"
    salt = os.urandom(16)
    nonce = os.urandom(12)
    plaintext = b"data encrypted by the previous SFE1 file format"
    metadata = {
        "algorithm": plugin.name,
        "iterations": LEGACY_ITERATIONS,
        "password_based": True,
    }
    header = json.dumps(metadata, separators=(",", ":")).encode("utf-8")
    key = plugin._derive_key(password, salt, LEGACY_ITERATIONS)
    ciphertext = plugin._cipher(key).encrypt(nonce, plaintext, header)
    encrypted = tmp_path / "legacy.enc"
    output = tmp_path / "legacy.bin"
    encrypted.write_bytes(
        MAGIC
        + struct.pack(">H", len(header))
        + header
        + salt
        + nonce
        + ciphertext
    )

    assert plugin.get_file_algorithm(encrypted) == plugin.name
    plugin.decrypt_file(encrypted, output, password=password)

    assert output.read_bytes() == plaintext
