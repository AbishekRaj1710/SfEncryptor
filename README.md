# SF-Encryptor

SF-Encryptor is an offline desktop application for encrypting files and folders.
It is built with Python, PyQt6, and the open-source
[cryptography](https://cryptography.io/) library. It does not upload files or
passwords to a service.

## Features

- AES-128/192/256-GCM and ChaCha20-Poly1305 authenticated encryption.
- Password-derived keys using PBKDF2-HMAC-SHA256 with a random salt and
  600,000 iterations, or algorithm-sized key files.
- Chunked file encryption and decryption for bounded memory use, authenticated
  file headers, and atomic output replacement.
- Batch file/folder operations, progress reporting, cancellation, and automatic
  algorithm detection when decrypting built-in formats.
- Key generation and management, file hashes, settings, plugins, and logs.
- Decryption support for files created with the earlier SFE1 format.

New encrypted files use the SFE2 format and the `.enc` extension. Each data
chunk and the final file boundary are authenticated. An incorrect password,
altered data, or truncated file fails decryption; plaintext is not published
until authentication succeeds. Keep an independent backup of important files
and keys. If a password or key is lost, the encrypted data cannot be recovered.

File deletion and overwrite limitations vary by filesystem, SSD, backups, and
storage hardware. The optional overwrite feature cannot guarantee that all
copies of original data are erased.

## Run from source

Python 3.10 or later is recommended.

```shell
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
# macOS/Linux
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

Run the focused crypto tests with:

```shell
python -m pip install -r requirements-build.txt
python -m pytest
```

## Windows portable and installer builds

Builds are made on Windows with Python and NSIS installed. The portable
distribution is a zip containing the application folder. Place it in a
writable location and launch `SFEncryptor.exe`; its settings and logs are
stored in that folder's `data` directory. The NSIS setup is per-user, creates
Start Menu and desktop shortcuts, and stores settings in the user's local
application data directory.

```powershell
python -m pip install -r requirements-build.txt
choco install nsis --yes
.\build_windows.ps1
```

The outputs are created in `dist/`:

- `SFEncryptor-3.1.0-Portable.zip`
- `SFEncryptor-Setup.exe`

The GitHub Actions workflow runs tests and builds both Windows distributions.

## License and dependencies

This repository is licensed under the MIT License. `cryptography` is BSD/Apache
licensed. PyQt6 is offered under GPLv3 or a commercial license; distributing a
PyQt6 application requires complying with the applicable PyQt6 license. Review
all dependency notices before redistributing binaries.

## Security reports

Please report vulnerabilities privately using the contact method in
[SECURITY.md](SECURITY.md), rather than posting exploit details publicly.
