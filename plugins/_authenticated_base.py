"""Shared helpers for built-in authenticated encryption plugins."""

import base64
import json
import os
import struct
import tempfile

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


MAGIC = b"SFE1"
STREAM_MAGIC = b"SFE2"
SALT_SIZE = 16
NONCE_SIZE = 12
NONCE_BASE_SIZE = NONCE_SIZE
KEY_SIZE = 32
DEFAULT_ITERATIONS = 600_000
DEFAULT_CHUNK_SIZE = 1024 * 1024
MIN_CHUNK_SIZE = 64 * 1024
MAX_CHUNK_SIZE = 16 * 1024 * 1024
TAG_SIZE = 16
MAX_CHUNKS = 2**32
LEGACY_ITERATIONS = 100_000


class AuthenticatedPlugin:
    """Common file-envelope and key handling for AEAD plugins."""

    cipher_class = None
    name = ""
    description = ""
    key_length_bits = 256
    key_size = KEY_SIZE

    def _validate_key(self, key):
        if not isinstance(key, bytes) or len(key) != self.key_size:
            raise ValueError(
                f"Encryption keys must be exactly {self.key_size} bytes ({self.key_length_bits} bits)"
            )
        return key

    def _derive_key(self, password, salt, iterations):
        if not password:
            raise ValueError("A password is required")
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=self.key_size,
            salt=salt,
            iterations=iterations,
        )
        return kdf.derive(password.encode("utf-8"))

    def _load_key_file(self, key_file):
        with open(key_file, "rb") as handle:
            data = handle.read()
        if len(data) == self.key_size:
            return self._validate_key(data)
        data = data.strip()
        try:
            data = base64.b64decode(data, validate=True)
        except Exception:
            pass
        return self._validate_key(data)

    def _cipher(self, key):
        return self.cipher_class(self._validate_key(key))

    def encrypt(self, data, key):
        """Encrypt bytes and return (ciphertext, nonce)."""
        nonce = os.urandom(NONCE_SIZE)
        encrypted = self._cipher(key).encrypt(nonce, data, None)
        return encrypted, nonce

    def decrypt(self, encrypted_data, key, nonce_iv=None):
        """Decrypt bytes using the nonce supplied by the core engine."""
        if not nonce_iv:
            raise ValueError("A nonce is required for decryption")
        return self._cipher(key).decrypt(nonce_iv, encrypted_data, None)

    def generate_key(self):
        return os.urandom(self.key_size)

    def get_file_algorithm(self, input_filepath):
        """Read the algorithm identifier from either supported file envelope."""
        with open(input_filepath, "rb") as source:
            magic = source.read(4)
            if magic not in (MAGIC, STREAM_MAGIC):
                raise ValueError("Unsupported encrypted file format")
            header_size_bytes = source.read(2)
            if len(header_size_bytes) != 2:
                raise ValueError("Encrypted file has a truncated header")
            header_size = struct.unpack(">H", header_size_bytes)[0]
            if not header_size:
                raise ValueError("Encrypted file has an empty header")
            try:
                metadata = json.loads(source.read(header_size).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as error:
                raise ValueError("Encrypted file has an invalid header") from error
        if not isinstance(metadata, dict):
            raise ValueError("Encrypted file has an invalid header")
        algorithm = metadata.get("algorithm")
        if not isinstance(algorithm, str) or not algorithm:
            raise ValueError("Encrypted file does not identify its algorithm")
        return algorithm

    def _make_temporary_output(self, output_filepath):
        output_dir = os.path.dirname(os.path.abspath(output_filepath))
        os.makedirs(output_dir, exist_ok=True)
        descriptor, temporary_path = tempfile.mkstemp(
            prefix=".sf-encryptor-", suffix=".tmp", dir=output_dir
        )
        os.close(descriptor)
        return temporary_path

    def _validate_distinct_paths(self, input_filepath, output_filepath):
        if os.path.realpath(input_filepath) == os.path.realpath(output_filepath):
            raise ValueError("Input and output files must be different")

    def _report_progress(self, callback, completed, total):
        if callback:
            callback(100 if total == 0 else min(100, int(completed * 100 / total)))

    def encrypt_file(
        self,
        input_filepath,
        output_filepath,
        key=None,
        password=None,
        progress_callback=None,
        iterations=DEFAULT_ITERATIONS,
        compression="None",
        integrity_check="None",
    ):
        """Encrypt a file in bounded-memory chunks and atomically publish it."""
        if password and key:
            raise ValueError("Choose either a password or a key file, not both")
        if not password and not key:
            raise ValueError("A password or key file is required")
        if not 10_000 <= iterations <= 10_000_000:
            raise ValueError("PBKDF2 iterations must be between 10,000 and 10,000,000")
        self._validate_distinct_paths(input_filepath, output_filepath)

        file_size = os.path.getsize(input_filepath)
        chunk_size = DEFAULT_CHUNK_SIZE
        chunk_count = (file_size + chunk_size - 1) // chunk_size
        if chunk_count >= MAX_CHUNKS:
            raise ValueError("File is too large for the supported encrypted format")

        salt = os.urandom(SALT_SIZE) if password else b""
        actual_key = (
            self._derive_key(password, salt, iterations)
            if password
            else self._load_key_file(key)
        )
        nonce_base = os.urandom(NONCE_BASE_SIZE)
        nonce_base_value = int.from_bytes(nonce_base, "big")
        if nonce_base_value + chunk_count >= 2 ** (NONCE_SIZE * 8):
            raise ValueError("Could not allocate a safe nonce range for this file")
        metadata = {
            "algorithm": self.name,
            "chunk_size": chunk_size,
            "file_size": file_size,
            "format": 2,
            "iterations": iterations if password else None,
            "password_based": bool(password),
        }
        header = json.dumps(metadata, separators=(",", ":"), sort_keys=True).encode("utf-8")
        if len(header) > 65_535:
            raise ValueError("Encrypted file header is too large")

        cipher = self._cipher(actual_key)
        temporary_path = self._make_temporary_output(output_filepath)
        try:
            with open(input_filepath, "rb") as source, open(temporary_path, "wb") as target:
                target.write(STREAM_MAGIC)
                target.write(struct.pack(">H", len(header)))
                target.write(header)
                if password:
                    target.write(salt)
                target.write(nonce_base)

                remaining = file_size
                for index in range(chunk_count):
                    expected_size = min(chunk_size, remaining)
                    plaintext = source.read(expected_size)
                    if len(plaintext) != expected_size:
                        raise OSError("Input file changed while it was being encrypted")
                    nonce = (nonce_base_value + index).to_bytes(NONCE_SIZE, "big")
                    aad = header + struct.pack(">I", index) + b"D"
                    target.write(cipher.encrypt(nonce, plaintext, aad))
                    remaining -= expected_size
                    self._report_progress(progress_callback, file_size - remaining, file_size)

                if source.read(1):
                    raise OSError("Input file changed while it was being encrypted")

                final_nonce = (nonce_base_value + chunk_count).to_bytes(NONCE_SIZE, "big")
                final_aad = header + struct.pack(">I", chunk_count) + b"F"
                target.write(cipher.encrypt(final_nonce, b"", final_aad))
                target.flush()
                os.fsync(target.fileno())

            self._report_progress(progress_callback, file_size, file_size)
            os.replace(temporary_path, output_filepath)
        except Exception:
            if os.path.exists(temporary_path):
                os.remove(temporary_path)
            raise

    def _read_header(self, source, expected_magic):
        magic = source.read(4)
        if magic != expected_magic:
            raise ValueError("Unsupported encrypted file format")
        size_bytes = source.read(2)
        if len(size_bytes) != 2:
            raise ValueError("Encrypted file has a truncated header")
        header_size = struct.unpack(">H", size_bytes)[0]
        if not header_size:
            raise ValueError("Encrypted file has an empty header")
        header = source.read(header_size)
        if len(header) != header_size:
            raise ValueError("Encrypted file has a truncated header")
        try:
            metadata = json.loads(header.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError("Encrypted file has an invalid header") from error
        if not isinstance(metadata, dict) or metadata.get("algorithm") != self.name:
            raise ValueError("Encrypted file does not match the selected algorithm")
        return header, metadata

    def _decrypt_stream(
        self, source, target, header, metadata, password, key, progress_callback
    ):
        file_size = metadata.get("file_size")
        chunk_size = metadata.get("chunk_size")
        password_based = metadata.get("password_based")
        iterations = metadata.get("iterations")
        if (
            isinstance(file_size, bool)
            or not isinstance(file_size, int)
            or file_size < 0
        ):
            raise ValueError("Encrypted file has an invalid file size")
        if (
            isinstance(chunk_size, bool)
            or not isinstance(chunk_size, int)
            or not MIN_CHUNK_SIZE <= chunk_size <= MAX_CHUNK_SIZE
        ):
            raise ValueError("Encrypted file has an invalid chunk size")
        if not isinstance(password_based, bool):
            raise ValueError("Encrypted file has an invalid key type")
        if password_based:
            if (
                isinstance(iterations, bool)
                or not isinstance(iterations, int)
                or not 10_000 <= iterations <= 10_000_000
            ):
                raise ValueError("Encrypted file has invalid password derivation settings")
            if not password:
                raise ValueError("A password is required to decrypt this file")
        elif not key:
            raise ValueError("A key file is required to decrypt this file")

        salt = source.read(SALT_SIZE) if password_based else b""
        nonce_base = source.read(NONCE_BASE_SIZE)
        if (password_based and len(salt) != SALT_SIZE) or len(nonce_base) != NONCE_BASE_SIZE:
            raise ValueError("Encrypted file is truncated")
        nonce_base_value = int.from_bytes(nonce_base, "big")
        actual_key = (
            self._derive_key(password, salt, iterations)
            if password_based
            else self._load_key_file(key)
        )
        cipher = self._cipher(actual_key)
        chunk_count = (file_size + chunk_size - 1) // chunk_size
        if chunk_count >= MAX_CHUNKS:
            raise ValueError("Encrypted file is too large for the supported format")
        if nonce_base_value + chunk_count >= 2 ** (NONCE_SIZE * 8):
            raise ValueError("Encrypted file has an invalid nonce range")

        completed = 0
        for index in range(chunk_count):
            plaintext_size = min(chunk_size, file_size - completed)
            encrypted = source.read(plaintext_size + TAG_SIZE)
            if len(encrypted) != plaintext_size + TAG_SIZE:
                raise ValueError("Encrypted file is truncated")
            nonce = (nonce_base_value + index).to_bytes(NONCE_SIZE, "big")
            aad = header + struct.pack(">I", index) + b"D"
            plaintext = cipher.decrypt(nonce, encrypted, aad)
            if len(plaintext) != plaintext_size:
                raise ValueError("Encrypted file has an invalid chunk")
            target.write(plaintext)
            completed += plaintext_size
            self._report_progress(progress_callback, completed, file_size)

        final_nonce = (nonce_base_value + chunk_count).to_bytes(NONCE_SIZE, "big")
        final_aad = header + struct.pack(">I", chunk_count) + b"F"
        final_tag = source.read(TAG_SIZE)
        if len(final_tag) != TAG_SIZE:
            raise ValueError("Encrypted file is missing its final authentication tag")
        cipher.decrypt(final_nonce, final_tag, final_aad)
        if source.read(1):
            raise ValueError("Encrypted file contains unexpected trailing data")

    def _decrypt_legacy(self, source, target, password, key):
        payload = source.read()
        size = len(payload)
        if size < 6:
            raise ValueError("Encrypted file is truncated")
        header_size = struct.unpack(">H", payload[4:6])[0]
        header_end = 6 + header_size
        if not header_size or header_end > size:
            raise ValueError("Encrypted file has a truncated header")
        try:
            header = payload[6:header_end]
            metadata = json.loads(header.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError("Encrypted file has an invalid header") from error
        if not isinstance(metadata, dict) or metadata.get("algorithm") != self.name:
            raise ValueError("Encrypted file does not match the selected algorithm")

        password_based = metadata.get("password_based")
        cursor = header_end
        if password_based:
            salt = payload[cursor:cursor + SALT_SIZE]
            cursor += SALT_SIZE
            if len(salt) != SALT_SIZE:
                raise ValueError("Encrypted file is truncated")
            iterations = metadata.get("iterations", LEGACY_ITERATIONS)
            if (
                isinstance(iterations, bool)
                or not isinstance(iterations, int)
                or not 10_000 <= iterations <= 10_000_000
            ):
                raise ValueError("Encrypted file has invalid password derivation settings")
            actual_key = self._derive_key(password, salt, iterations)
        elif password_based is False:
            actual_key = self._load_key_file(key)
        else:
            raise ValueError("Encrypted file has an invalid key type")

        nonce = payload[cursor:cursor + NONCE_SIZE]
        ciphertext = payload[cursor + NONCE_SIZE:]
        if len(nonce) != NONCE_SIZE or len(ciphertext) < TAG_SIZE:
            raise ValueError("Encrypted file is truncated")
        plaintext = self._cipher(actual_key).decrypt(nonce, ciphertext, header)
        target.write(plaintext)
        self._report_progress(None, len(plaintext), len(plaintext))

    def decrypt_file(
        self,
        input_filepath,
        output_filepath,
        key=None,
        password=None,
        progress_callback=None,
        iterations=DEFAULT_ITERATIONS,
        decompression="None",
        integrity_check="None",
    ):
        """Decrypt a new or legacy encrypted file and atomically publish it."""
        if password and key:
            raise ValueError("Choose either a password or a key file, not both")
        if not password and not key:
            raise ValueError("A password or key file is required")
        self._validate_distinct_paths(input_filepath, output_filepath)

        temporary_path = self._make_temporary_output(output_filepath)
        try:
            with open(input_filepath, "rb") as source, open(temporary_path, "wb") as target:
                magic = source.read(4)
                source.seek(0)
                if magic == STREAM_MAGIC:
                    header, metadata = self._read_header(source, STREAM_MAGIC)
                    self._decrypt_stream(
                        source, target, header, metadata, password, key, progress_callback
                    )
                elif magic == MAGIC:
                    self._decrypt_legacy(source, target, password, key)
                else:
                    raise ValueError("Unsupported encrypted file format")
                target.flush()
                os.fsync(target.fileno())

            if progress_callback:
                progress_callback(100)
            os.replace(temporary_path, output_filepath)
        except Exception:
            if os.path.exists(temporary_path):
                os.remove(temporary_path)
            raise
