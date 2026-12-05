import hashlib

SAS_LABEL = b"deckterity-sas-v1"
SAS_MOD = 1_000_000
SAS_DIGITS = 6


def compute_sas(ss: bytes, cs: bytes, tk: bytes) -> str:
    h = hashlib.sha256(SAS_LABEL + ss + cs + tk).digest()
    return str(int.from_bytes(h[0:4], "big") % SAS_MOD).zfill(SAS_DIGITS)
