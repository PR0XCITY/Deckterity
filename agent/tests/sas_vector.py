import base64
import hashlib
import json
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

SERVER_SCALAR = 0x1F2E3D4C5B6A79881F2E3D4C5B6A79881F2E3D4C5B6A79881F2E3D4C5B6A7988
CLIENT_SCALAR = 0x0A1B2C3D4E5F60710A1B2C3D4E5F60710A1B2C3D4E5F60710A1B2C3D4E5F6071
FIXED_TOKEN = bytes(range(16))
VECTOR_PATH = Path(__file__).parent / "fixtures" / "sas_vector.json"


def fixed_spki(sc: int) -> bytes:
    k = ec.derive_private_key(sc, ec.SECP256R1())
    return k.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )


def reference_sas(ss: bytes, cs: bytes, tk: bytes) -> str:
    h = hashlib.sha256(b"deckterity-sas-v1" + ss + cs + tk).digest()
    return f"{int.from_bytes(h[:4], 'big') % 1_000_000:06d}"


def build_vector() -> dict[str, str]:
    ss, cs = fixed_spki(SERVER_SCALAR), fixed_spki(CLIENT_SCALAR)
    return {
        "server_spki_b64": base64.b64encode(ss).decode("ascii"),
        "client_spki_b64": base64.b64encode(cs).decode("ascii"),
        "token_b64url": base64.urlsafe_b64encode(FIXED_TOKEN).rstrip(b"=").decode("ascii"),
        "sas": reference_sas(ss, cs, FIXED_TOKEN),
    }


if __name__ == "__main__":
    VECTOR_PATH.write_text(json.dumps(build_vector(), indent=2) + "\n", encoding="utf-8")
