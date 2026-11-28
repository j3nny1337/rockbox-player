M = 0xFFFFFFFF
def pf_name_hash(name):
    """same as pf_name_hash() in pictureflow.c: FNV over UTF-8 bytes, ASCII lowercased"""
    x = 0x811C9DC5
    for b in name.encode('utf-8'):
        if 65 <= b <= 90: b += 32
        x = ((x ^ b) * 16777619) & M
    x = (x + (x << 13)) & M; x ^= x >> 7
    x = (x + (x << 3)) & M; x ^= x >> 17
    x = (x + (x << 5)) & M
    return x
