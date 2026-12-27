"""Make a key for the usage API (FS-111).

    python scripts/usage_key.py

Prints the key once and the line for the env file. Only the hash is kept on the
box, so a lost key cannot be recovered: make a new one. To replace a key without a
gap, put both hashes in USAGE_API_KEY_HASHES, comma separated, deploy, and take the
old one out later.
"""

from __future__ import annotations

import hashlib
import secrets


def main() -> None:
    key = "usage_" + secrets.token_urlsafe(32)
    print("\n  The key, shown once. Send it privately, never by chat or in a repository:\n")
    print("    " + key)
    print("\n  For the env file (this line is not the key):\n")
    print("    USAGE_API_KEY_HASHES=" + hashlib.sha256(key.encode()).hexdigest() + "\n")


if __name__ == "__main__":
    main()
