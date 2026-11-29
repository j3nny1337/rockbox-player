#!/usr/bin/env python3
"""Android sparse image <-> raw image, for the Y2 system.img.

  sparse.py unsparse system.img system.raw [--map dontcare.json]
  sparse.py sparse   system.raw system.img --like original-system.img

`sparse --like` keeps the original image's block size and its DONT_CARE
regions, but only for blocks that are still all-zero in the new raw image;
every other block is written (RAW, or FILL for blocks of one repeated word),
so a flash never leaves stale data in a block we changed.
"""
import struct
import sys

MAGIC = 0xED26FF3A
RAW, FILL, DONT_CARE, CRC32 = 0xCAC1, 0xCAC2, 0xCAC3, 0xCAC4
HDR = struct.Struct("<IHHHHIIII")   # magic, major, minor, file_hdr_sz, chunk_hdr_sz, blk_sz, total_blks, total_chunks, csum
CHK = struct.Struct("<HHII")        # type, reserved, chunk_sz (blocks), total_sz (bytes incl. header)


def read_header(f):
    h = HDR.unpack(f.read(HDR.size))
    if h[0] != MAGIC:
        raise SystemExit("not an Android sparse image")
    f.seek(h[3])
    return h


def chunks(path):
    """Yield (type, first_block, n_blocks, payload_offset_or_fillword)."""
    with open(path, "rb") as f:
        _, major, _, _, chs, bs, total, nchunks, _ = read_header(f)
        if major != 1:
            raise SystemExit(f"unsupported sparse major version {major}")
        blk = 0
        for _ in range(nchunks):
            t, _, n, tot = CHK.unpack(f.read(CHK.size))
            f.seek(chs - CHK.size, 1)
            body = tot - chs
            if t == RAW:
                if body != n * bs:
                    raise SystemExit("bad RAW chunk size")
                yield t, blk, n, f.tell()
                f.seek(body, 1)
            elif t == FILL:
                yield t, blk, n, f.read(4)
            elif t == DONT_CARE:
                yield t, blk, n, None
            elif t == CRC32:
                f.seek(body, 1)
                continue
            else:
                raise SystemExit(f"unknown chunk type {t:#x}")
            blk += n
        if blk != total:
            raise SystemExit(f"chunks cover {blk} blocks, header says {total}")


def info(path):
    with open(path, "rb") as f:
        h = read_header(f)
    return {"block_size": h[5], "total_blocks": h[6], "chunks": h[7]}


def unsparse(src, dst):
    bs = info(src)["block_size"]
    dont_care = []
    with open(src, "rb") as fin, open(dst, "wb") as out:
        for t, blk, n, arg in chunks(src):
            out.seek(blk * bs)
            if t == RAW:
                fin.seek(arg)
                left = n * bs
                while left:
                    buf = fin.read(min(left, 1 << 20))
                    out.write(buf)
                    left -= len(buf)
            elif t == FILL:
                out.write(arg * (n * bs // 4))
            else:
                dont_care.append((blk, n))
        out.truncate(info(src)["total_blocks"] * bs)
    return dont_care


def sparse(raw, dst, like):
    meta = info(like)
    bs, total = meta["block_size"], meta["total_blocks"]
    dc = bytearray(total)
    for t, blk, n, _ in chunks(like):
        if t == DONT_CARE:
            dc[blk:blk + n] = b"\1" * n
    zero = bytes(bs)
    out_chunks = []          # (type, n, data)

    def add(t, data):
        if out_chunks and out_chunks[-1][0] == t and (t != FILL or out_chunks[-1][2] == data):
            prev = out_chunks[-1]
            if t == RAW:
                prev[2].append(data)
            out_chunks[-1] = (t, prev[1] + 1, prev[2])
        else:
            out_chunks.append((t, 1, [data] if t == RAW else data))

    with open(raw, "rb") as f:
        f.seek(0, 2)
        if f.tell() != total * bs:
            raise SystemExit(f"raw image is {f.tell()} bytes, expected {total * bs}")
        f.seek(0)
        for b in range(total):
            block = f.read(bs)
            if block == zero and dc[b]:
                add(DONT_CARE, None)
            elif block[:4] * (bs // 4) == block:
                add(FILL, block[:4])
            else:
                add(RAW, block)
    with open(dst, "wb") as out:
        out.write(HDR.pack(MAGIC, 1, 0, HDR.size, CHK.size, bs, total, len(out_chunks), 0))
        for t, n, data in out_chunks:
            if t == RAW:
                out.write(CHK.pack(t, 0, n, CHK.size + n * bs))
                for d in data:
                    out.write(d)
            elif t == FILL:
                out.write(CHK.pack(t, 0, n, CHK.size + 4))
                out.write(data)
            else:
                out.write(CHK.pack(t, 0, n, CHK.size))
    return len(out_chunks)


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) >= 3 and a[0] == "unsparse":
        dc = unsparse(a[1], a[2])
        print(f"unsparse: {info(a[1])}, {len(dc)} DONT_CARE runs")
    elif len(a) == 5 and a[0] == "sparse" and a[3] == "--like":
        n = sparse(a[1], a[2], a[4])
        print(f"sparse: {n} chunks")
    elif len(a) == 2 and a[0] == "info":
        print(info(a[1]))
    else:
        raise SystemExit(__doc__)
