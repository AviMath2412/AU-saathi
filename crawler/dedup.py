import hashlib
import re


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def content_hash(text: str) -> str:
    return hashlib.sha256(normalize(text).encode()).hexdigest()


def simhash(text: str, shingle=3) -> int:
    words = re.findall(r"\w+", normalize(text), re.U)
    grams = [" ".join(words[i:i + shingle]) for i in range(max(1, len(words) - shingle + 1))]
    v = [0] * 64
    for g in grams:
        h = int.from_bytes(hashlib.blake2b(g.encode(), digest_size=8).digest(), "big")
        for b in range(64):
            v[b] += 1 if (h >> b) & 1 else -1
    return sum(1 << b for b in range(64) if v[b] > 0)


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")
