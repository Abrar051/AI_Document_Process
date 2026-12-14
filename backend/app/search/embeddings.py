import hashlib
import math
import re


def embed_text(text: str, dimensions: int = 256) -> list[float]:
    """Deterministic local feature hashing; replaceable with a hosted embedding provider."""
    vector = [0.0] * dimensions
    tokens = re.findall(r"[\w.-]+", text.casefold())
    for token in tokens:
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        number = int.from_bytes(digest, "little")
        vector[number % dimensions] += 1.0 if number & 1 else -1.0
    norm = math.sqrt(sum(value * value for value in vector))
    if norm:
        vector = [value / norm for value in vector]
    return vector