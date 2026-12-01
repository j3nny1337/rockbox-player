"""Read an Android binary AndroidManifest.xml (as packed in an APK).

    components(data) -> {"package": str, "activities": {name: info}}

info = {"exported": True/False/None (not set), "launcher": bool (has a
MAIN/LAUNCHER intent filter)}. Names are fully qualified. Enough for asking
"may another app start this activity?": exported="true", or not set and it
has an intent filter (Android's default then is exported).
"""
import struct

_NAME, _EXPORTED = 0x01010003, 0x01010010


def _elements(d):
    p, strings, resids = 8, [], []
    while p < len(d):
        t, h, sz = struct.unpack_from("<HHI", d, p)
        if t == 0x0001:                                    # string pool
            n, = struct.unpack_from("<I", d, p + 8)
            flags, so = struct.unpack_from("<I", d, p + 16)[0], struct.unpack_from("<I", d, p + 20)[0]
            offs, base = struct.unpack_from(f"<{n}I", d, p + h), p + so
            for o in offs:
                q = base + o
                if flags & 0x100:                          # UTF-8
                    q += 1; ln = d[q]; q += 1
                    strings.append(d[q:q + ln].decode("utf8", "replace"))
                else:
                    ln, = struct.unpack_from("<H", d, q)
                    strings.append(d[q + 2:q + 2 + 2 * ln].decode("utf-16le", "replace"))
        elif t == 0x0180:                                  # resource ids
            resids = list(struct.unpack_from(f"<{(sz - h) // 4}I", d, p + h))
        elif t == 0x0102:                                  # start element
            name, = struct.unpack_from("<i", d, p + 20)
            start, size, count = struct.unpack_from("<HHH", d, p + 24)
            attrs = {}
            for i in range(count):
                _, an, raw, _, _, dt, dv = struct.unpack_from("<iiiHBBI", d, p + 16 + start + i * size)
                key = resids[an] if an < len(resids) and resids[an] else strings[an]
                attrs[key] = strings[raw] if raw >= 0 else (bool(dv) if dt == 0x12 else dv)
            yield "start", strings[name], attrs
        elif t == 0x0103:
            yield "end", None, None
        p += sz


def components(d):
    pkg, acts, stack, cur = None, {}, [], None
    for kind, tag, attrs in _elements(d):
        if kind == "end":
            tag = stack.pop()
            if tag == "activity":
                cur = None
            continue
        stack.append(tag)
        if tag == "manifest":
            pkg = attrs.get("package")
        elif tag == "activity":
            name = attrs.get(_NAME, "")
            if name.startswith("."):
                name = pkg + name
            elif "." not in name:
                name = pkg + "." + name
            cur = acts[name] = {"exported": attrs.get(_EXPORTED), "filter": False,
                                "main": False, "launcher": False}
        elif cur is not None and tag == "intent-filter":
            cur["filter"] = True
        elif cur is not None and tag == "action" and attrs.get(_NAME) == "android.intent.action.MAIN":
            cur["main"] = True
        elif cur is not None and tag == "category" and attrs.get(_NAME) == "android.intent.category.LAUNCHER":
            cur["launcher"] = True
    return {"package": pkg, "activities": acts}


def startable_by_others(info):
    """exported="true", or not set and with an intent filter"""
    return info["exported"] is True or (info["exported"] is None and info["filter"])
