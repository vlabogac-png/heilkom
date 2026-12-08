"""Hybrid E2E Encryption for HeilKom.

This module implements a hybrid encryption model:
- Client-side Channel Keys (AES-256-GCM) for message encryption
- Server-side Master Key for backup/compliance key escrow
- RSA-OAEP for key exchange between participants

Architecture:
1. Each user has an Identity Key Pair (RSA-OAEP 2048)
2. Each conversation has a Channel Key (AES-256-GCM)
3. Channel Keys are encrypted with:
   - Each participant's public key (for distribution)
   - Server's master key (for backup/compliance)
4. Messages are encrypted with Channel Key
5. Attachments have their own keys, encrypted with Channel Key
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.backends import default_backend

from heilkom.errors import ApiError


@dataclass(frozen=True)
class EncryptedData:
    """Container for encrypted data."""

    ciphertext: bytes
    iv: bytes
    tag: bytes | None = None

    def to_dict(self) -> dict[str, str]:
        return {
            "ciphertext": base64.b64encode(self.ciphertext).decode("utf-8"),
            "iv": base64.b64encode(self.iv).decode("utf-8"),
            "tag": base64.b64encode(self.tag).decode("utf-8") if self.tag else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, str]) -> EncryptedData:
        return cls(
            ciphertext=base64.b64decode(data["ciphertext"]),
            iv=base64.b64decode(data["iv"]),
            tag=base64.b64decode(data["tag"]) if data.get("tag") else None,
        )

    def to_bytes(self) -> bytes:
        parts = [
            len(self.iv).to_bytes(4, "big"),
            self.iv,
            len(self.ciphertext).to_bytes(8, "big"),
            self.ciphertext,
        ]
        if self.tag:
            parts.extend([len(self.tag).to_bytes(4, "big"), self.tag])
        return b"".join(parts)

    @classmethod
    def from_bytes(cls, data: bytes) -> EncryptedData:
        offset = 0
        iv_len = int.from_bytes(data[offset : offset + 4], "big")
        offset += 4
        iv = data[offset : offset + iv_len]
        offset += iv_len
        ct_len = int.from_bytes(data[offset : offset + 8], "big")
        offset += 8
        ciphertext = data[offset : offset + ct_len]
        offset += ct_len
        tag = None
        if offset < len(data):
            tag_len = int.from_bytes(data[offset : offset + 4], "big")
            offset += 4
            tag = data[offset : offset + tag_len]
        return cls(ciphertext=ciphertext, iv=iv, tag=tag)


@dataclass(frozen=True)
class IdentityKeyPair:
    """User's identity key pair for E2E encryption."""

    private_key_pem: str
    public_key_pem: str
    key_id: str
    created_at: str

    def to_dict(self) -> dict[str, str]:
        return {
            "private_key_pem": self.private_key_pem,
            "public_key_pem": self.public_key_pem,
            "key_id": self.key_id,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, str]) -> IdentityKeyPair:
        return cls(
            private_key_pem=data["private_key_pem"],
            public_key_pem=data["public_key_pem"],
            key_id=data["key_id"],
            created_at=data["created_at"],
        )


@dataclass(frozen=True)
class ChannelKey:
    """Conversation channel key."""

    key_id: str
    conversation_id: str
    key_bytes: bytes
    created_at: str
    version: int = 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "key_id": self.key_id,
            "conversation_id": self.conversation_id,
            "key_bytes": base64.b64encode(self.key_bytes).decode("utf-8"),
            "created_at": self.created_at,
            "version": self.version,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ChannelKey:
        return cls(
            key_id=data["key_id"],
            conversation_id=data["conversation_id"],
            key_bytes=base64.b64decode(data["key_bytes"]),
            created_at=data["created_at"],
            version=data.get("version", 1),
        )


@dataclass(frozen=True)
class EncryptedChannelKey:
    """Channel key encrypted for a specific recipient or server."""

    key_id: str
    conversation_id: str
    recipient_type: str
    recipient_id: str
    encrypted_key: EncryptedData
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "key_id": self.key_id,
            "conversation_id": self.conversation_id,
            "recipient_type": self.recipient_type,
            "recipient_id": self.recipient_id,
            "encrypted_key": self.encrypted_key.to_dict(),
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EncryptedChannelKey:
        return cls(
            key_id=data["key_id"],
            conversation_id=data["conversation_id"],
            recipient_type=data["recipient_type"],
            recipient_id=data["recipient_id"],
            encrypted_key=EncryptedData.from_dict(data["encrypted_key"]),
            created_at=data["created_at"],
        )


class CryptoEngine:
    """Cryptographic operations for E2E encryption."""

    NONCE_SIZE = 12
    KEY_SIZE = 32

    @staticmethod
    def generate_key_id() -> str:
        return f"key_{secrets.token_hex(16)}"

    @staticmethod
    def generate_channel_key() -> bytes:
        return secrets.token_bytes(CryptoEngine.KEY_SIZE)

    @staticmethod
    def generate_nonce() -> bytes:
        return secrets.token_bytes(CryptoEngine.NONCE_SIZE)

    @staticmethod
    def generate_identity_key_pair() -> IdentityKeyPair:
        private_key = rsa.generate_private_key(
            public_exponent=65537, key_size=2048, backend=default_backend()
        )
        private_pem = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ).decode("utf-8")
        public_pem = (
            private_key.public_key()
            .public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
            .decode("utf-8")
        )
        key_id = CryptoEngine.generate_key_id()
        return IdentityKeyPair(
            private_key_pem=private_pem,
            public_key_pem=public_pem,
            key_id=key_id,
            created_at=datetime.now(timezone.utc).isoformat(),
        )

    @staticmethod
    def load_private_key(pem: str):
        return serialization.load_pem_private_key(
            pem.encode("utf-8"), password=None, backend=default_backend()
        )

    @staticmethod
    def load_public_key(pem: str):
        return serialization.load_pem_public_key(pem.encode("utf-8"), backend=default_backend())

    @staticmethod
    def encrypt_aes_gcm(plaintext: bytes, key: bytes) -> EncryptedData:
        nonce = CryptoEngine.generate_nonce()
        aesgcm = AESGCM(key)
        ciphertext = aesgcm.encrypt(nonce, plaintext, None)
        return EncryptedData(
            ciphertext=ciphertext,
            iv=nonce,
        )

    @staticmethod
    def decrypt_aes_gcm(encrypted: EncryptedData, key: bytes) -> bytes:
        aesgcm = AESGCM(key)
        return aesgcm.decrypt(encrypted.iv, encrypted.ciphertext, None)

    @staticmethod
    def encrypt_rsa_oaep(plaintext: bytes, public_key_pem: str) -> EncryptedData:
        public_key = CryptoEngine.load_public_key(public_key_pem)
        ciphertext = public_key.encrypt(
            plaintext,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None
            ),
        )
        return EncryptedData(
            ciphertext=ciphertext,
            iv=b"",
        )

    @staticmethod
    def decrypt_rsa_oaep(encrypted: EncryptedData, private_key_pem: str) -> bytes:
        private_key = CryptoEngine.load_private_key(private_key_pem)
        return private_key.decrypt(
            encrypted.ciphertext,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None
            ),
        )

    @staticmethod
    def encrypt_message(plaintext: str, channel_key: bytes) -> dict[str, str]:
        plaintext_bytes = plaintext.encode("utf-8")
        encrypted = CryptoEngine.encrypt_aes_gcm(plaintext_bytes, channel_key)
        return {
            "encrypted": True,
            "payload": base64.b64encode(encrypted.to_bytes()).decode("utf-8"),
        }

    @staticmethod
    def decrypt_message(encrypted_payload: str, channel_key: bytes) -> str:
        encrypted_bytes = base64.b64decode(encrypted_payload)
        encrypted = EncryptedData.from_bytes(encrypted_bytes)
        plaintext_bytes = CryptoEngine.decrypt_aes_gcm(encrypted, channel_key)
        return plaintext_bytes.decode("utf-8")

    @staticmethod
    def encrypt_channel_key_for_user(channel_key: bytes, user_public_key_pem: str) -> EncryptedData:
        return CryptoEngine.encrypt_rsa_oaep(channel_key, user_public_key_pem)

    @staticmethod
    def decrypt_channel_key_for_user(
        encrypted_key: EncryptedData, user_private_key_pem: str
    ) -> bytes:
        return CryptoEngine.decrypt_rsa_oaep(encrypted_key, user_private_key_pem)

    @staticmethod
    def derive_key_from_passphrase(passphrase: str, salt: bytes, iterations: int = 100000) -> bytes:
        return hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, iterations, dklen=32)

    @staticmethod
    def generate_salt() -> bytes:
        return secrets.token_bytes(16)


class ServerKeyManager:
    """Manages server-side master key for backup/compliance."""

    def __init__(self, master_key: bytes | None = None):
        if master_key is None:
            env_key = os.getenv("HEILKOM_ENCRYPTION_MASTER_KEY")
            if env_key:
                master_key = base64.b64decode(env_key)
            else:
                master_key = self._load_or_create_persisted_master_key()
        self._master_key = master_key

    @staticmethod
    def _load_or_create_persisted_master_key() -> bytes:
        path_value = os.getenv(
            "HEILKOM_ENCRYPTION_MASTER_KEY_PATH", ".heilkom_encryption_master_key"
        )
        path = Path(path_value)
        try:
            if path.exists():
                return base64.b64decode(path.read_text(encoding="utf-8").strip())
            path.parent.mkdir(parents=True, exist_ok=True)
            generated = secrets.token_bytes(32)
            path.write_text(base64.b64encode(generated).decode("utf-8"), encoding="utf-8")
            return generated
        except Exception as exc:  # pragma: no cover - defensive runtime guard
            raise RuntimeError("unable_to_initialize_encryption_master_key") from exc

    def encrypt_channel_key_for_server(self, channel_key: bytes) -> EncryptedData:
        return CryptoEngine.encrypt_aes_gcm(channel_key, self._master_key)

    def decrypt_channel_key_for_server(self, encrypted: EncryptedData) -> bytes:
        return CryptoEngine.decrypt_aes_gcm(encrypted, self._master_key)

    def get_master_key_b64(self) -> str:
        return base64.b64encode(self._master_key).decode("utf-8")


_server_key_manager: ServerKeyManager | None = None


def get_server_key_manager() -> ServerKeyManager:
    global _server_key_manager
    if _server_key_manager is None:
        _server_key_manager = ServerKeyManager()
    return _server_key_manager
