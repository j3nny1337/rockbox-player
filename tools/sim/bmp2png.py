import sys
from PIL import Image
src, dst = sys.argv[1], sys.argv[2]
try:
    Image.open(src).convert("RGB").save(dst)
except Exception:
    # Rockbox 16-bit dumps use BI_BITFIELDS RGB565; decode by hand
    import struct
    d = open(src, "rb").read()
    off = struct.unpack_from("<I", d, 10)[0]
    w, h = struct.unpack_from("<ii", d, 18)
    bpp = struct.unpack_from("<H", d, 28)[0]
    assert bpp == 16, bpp
    stride = (w * 2 + 3) & ~3
    img = Image.new("RGB", (w, abs(h)))
    px = img.load()
    for y in range(abs(h)):
        row = off + y * stride
        yy = abs(h) - 1 - y if h > 0 else y
        for x in range(w):
            v = d[row + 2*x] | (d[row + 2*x + 1] << 8)
            px[x, yy] = (((v >> 11) & 31) * 255 // 31, ((v >> 5) & 63) * 255 // 63, (v & 31) * 255 // 31)
    img.save(dst)
