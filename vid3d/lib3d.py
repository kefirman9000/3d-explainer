"""Your 3D model library: free CC0 models (.glb / .gltf / .obj) used in scenes next to the built-in kit.

- Drop model packs into the `models3d` folder (zips are unpacked automatically). Good CC0 sources (free for
  monetized videos, no credit needed): Kenney (kenney.nl/assets), Quaternius (quaternius.com),
  Poly Pizza (poly.pizza — filter by CC0).
- Optional: with a free Poly Pizza API key the app searches poly.pizza for anything a scene asks for that isn't in
  the kit or your folder, and downloads it (CC0 only, unless you also allow CC-BY, which is then credited).

Every model is normalised when loaded: centred, standing on the floor, about 1.7 units tall (buildings and vehicles
are sized by their tags), facing +z like the built-in people.
"""
import io
import json
import os
import re
import struct
import zipfile
from functools import lru_cache

import numpy as np

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOLDER = os.path.join(APP_DIR, "models3d")
INDEX = os.path.join(FOLDER, "_index.json")
EXTS = (".glb", ".gltf", ".obj")
BROKEN = os.path.join(FOLDER, "_broken.json")   # models that were checked and can't be drawn (left out)

# what may come out of a model pack's zip: models, their materials and textures, and license/readme text.
# Anything else (programs, scripts, shortcuts...) is never unpacked, so a pack can't bring anything that runs.
SAFE_EXTS = (".glb", ".gltf", ".bin", ".obj", ".mtl", ".png", ".jpg", ".jpeg", ".webp", ".tga", ".bmp",
             ".txt", ".md", ".json", ".url")
MAX_FILE = 200 * 1024 * 1024        # one unpacked file
MAX_TOTAL = 2 * 1024 * 1024 * 1024  # a whole pack unpacked
MAX_FILES = 20000
SETTINGS = {"key": "", "online": False, "allow_ccby": False}
CREDITS = {}   # path -> credit line (CC-BY models)
_STOP = {"packs", "model", "low", "poly", "lowpoly", "free", "cc0", "kenney", "quaternius", "pack", "glb", "obj", "fbx",
         "the", "and", "with", "of", "a", "an", "v1", "v2", "final", "export", "models", "assets", "asset"}
SIZES = [  # tags -> target height
    (("building", "house", "tower", "skyscraper", "castle", "church", "barn", "factory", "temple"), 2.6),
    (("tree", "pine", "palm"), 2.4), (("car", "truck", "bus", "van", "tractor", "boat", "ship"), 1.1),
    (("plane", "airplane", "jet", "helicopter", "rocket", "spaceship"), 1.4),
    (("chair", "table", "desk", "bench", "dog", "cat", "sheep", "pig", "fox", "chicken", "duck"), 0.9),
    (("cup", "mug", "bottle", "apple", "phone", "book", "coin", "key"), 0.6),
]


# ---------------------------------------------------------------- index
def _words(text):
    t = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    return [w for w in re.findall(r"[a-z]+", t.lower()) if w not in _STOP and len(w) > 1]


def safe_extract(zip_path, dest, log=print):
    """Unpack only model, texture and text files from a zip into dest. Paths that try to leave dest, programs,
    scripts and suspiciously huge files are skipped. Returns (files unpacked, files skipped)."""
    dest_abs = os.path.realpath(dest)
    done = skipped = 0
    total = 0
    with zipfile.ZipFile(zip_path) as z:
        infos = z.infolist()
        if len(infos) > MAX_FILES:
            raise ValueError(f"too many files in the zip ({len(infos)})")
        for info in infos:
            name = info.filename.replace("\\", "/")
            if info.is_dir():
                continue
            parts = [p for p in name.split("/") if p not in ("", ".")]
            if not parts or any(p == ".." for p in parts) or name.startswith("/") or ":" in parts[0]:
                skipped += 1
                continue
            if not parts[-1].lower().endswith(SAFE_EXTS) or parts[-1].startswith("."):
                skipped += 1
                continue
            if info.file_size > MAX_FILE or (info.compress_size and info.file_size / info.compress_size > 400):
                skipped += 1
                continue
            total += info.file_size
            if total > MAX_TOTAL:
                raise ValueError("the pack is too big once unpacked")
            out = os.path.realpath(os.path.join(dest_abs, *parts))
            if not out.startswith(dest_abs + os.sep):
                skipped += 1
                continue
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with z.open(info) as src, open(out, "wb") as dst:
                left = MAX_FILE
                while True:
                    chunk = src.read(1 << 20)
                    if not chunk:
                        break
                    left -= len(chunk)
                    if left < 0:
                        raise ValueError("a file in the zip is bigger than it says")
                    dst.write(chunk)
            done += 1
    return done, skipped


def unpack_zips(log=print):
    """Zips you put in the models3d folder yourself are unpacked (safely) next to them."""
    if not os.path.isdir(FOLDER):
        return 0
    n = 0
    for f in os.listdir(FOLDER):
        if f.lower().endswith(".zip"):
            dest = os.path.join(FOLDER, os.path.splitext(f)[0])
            if os.path.isdir(dest):
                continue
            try:
                got, skipped = safe_extract(os.path.join(FOLDER, f), dest, log)
                n += 1
                log(f"  unpacked {f} ({got} files" + (f", {skipped} other files left out)" if skipped else ")"))
            except Exception as e:
                log(f"  couldn't unpack {f}: {e}")
    return n


def broken():
    try:
        with open(BROKEN, encoding="utf-8") as f:
            return set(json.load(f))
    except Exception:
        return set()


def build_index(log=print):
    os.makedirs(FOLDER, exist_ok=True)
    unpack_zips(log)
    items = []
    bad = broken()
    for root, _, files in os.walk(FOLDER):
        for f in files:
            if not f.lower().endswith(EXTS):
                continue
            p = os.path.join(root, f)
            rel = os.path.relpath(p, FOLDER)
            if rel.replace("\\", "/") in bad:
                continue
            parts = rel.replace("\\", "/").split("/")
            name_words = _words(os.path.splitext(f)[0])
            tags = sorted(set(_words(" ".join(parts[:-1]))) - set(name_words))
            meta = {}
            mp = os.path.splitext(p)[0] + ".json"
            if os.path.isfile(mp):
                try:
                    with open(mp, encoding="utf-8") as fh:
                        meta = json.load(fh)
                except Exception:
                    meta = {}
            items.append({"path": rel, "name": " ".join(name_words), "tags": tags, "credit": meta.get("credit", ""),
                          "license": meta.get("license", "")})
    # prefer .glb, then .gltf, then .obj of the same model (packs often ship all three)
    rank = {".glb": 0, ".gltf": 1, ".obj": 2}
    seen, out = {}, []
    for it in sorted(items, key=lambda x: (rank.get(os.path.splitext(x["path"])[1].lower(), 3), x["path"])):
        k = (it["name"], " ".join(it["tags"]))
        if k in seen:
            continue
        seen[k] = 1
        out.append(it)
    with open(INDEX, "w", encoding="utf-8") as f:
        json.dump(out, f)
    _index.cache_clear()
    return out


@lru_cache(maxsize=1)
def _index():
    try:
        with open(INDEX, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return build_index(lambda m: None) if os.path.isdir(FOLDER) else []


def names(limit=300):
    """Names the AI writer can use (shortest, most distinct first)."""
    out, seen = [], set()
    for it in sorted(_index(), key=lambda x: (len(x["name"]), x["name"])):
        n = it["name"].replace(" ", "_")
        if n and n not in seen:
            seen.add(n)
            out.append(n)
        if len(out) >= limit:
            break
    return out


def count():
    return len(_index())


def find(query):
    """Best local model for a name like 'red_sports_car' -> absolute path, or None."""
    q = _words(query.replace("_", " "))
    if not q:
        return None
    best, score = None, 0.0
    for it in _index():
        nw = it["name"].split()
        tw = it["tags"]
        s = 0.0
        for w in q:
            if w in nw:
                s += 2.0
            elif any(x.startswith(w) or w.startswith(x) for x in nw if len(x) >= 3 and len(w) >= 3):
                s += 1.2
            elif w in tw:
                s += 0.6
        s -= 0.15 * max(0, len(nw) - len(q))  # 'car' prefers 'car' over 'car_wheel_front_left'
        if s > score:
            best, score = it, s
    if best is None or score < 1.4 or score < len(q) * 0.9:
        return None
    return os.path.join(FOLDER, best["path"])


# ---------------------------------------------------------------- Poly Pizza (optional, online)
def online_find(query, log=print):
    """Search poly.pizza for a CC0 model (CC-BY too if allowed) and download it. Returns a path or None."""
    if not (SETTINGS.get("online") and SETTINGS.get("key")):
        return None
    import requests
    q = " ".join(_words(query.replace("_", " "))) or query
    folder = os.path.join(FOLDER, "polypizza")
    os.makedirs(folder, exist_ok=True)
    slug = re.sub(r"\W+", "_", q.lower()).strip("_")[:40]
    miss = os.path.join(folder, slug + ".none")
    if os.path.isfile(miss):
        return None
    try:
        r = requests.get(f"https://api.poly.pizza/v1/search/{requests.utils.quote(q)}",
                         params={"limit": 12, "format": "glb"}, headers={"X-Auth-Token": SETTINGS["key"]},
                         timeout=20)
        if r.status_code in (401, 403):
            log("  Poly Pizza rejected the API key (Settings › 3D models)")
            return None
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        log(f"  Poly Pizza search failed for '{q}': {e.__class__.__name__}")
        return None
    results = data.get("results") if isinstance(data, dict) else data
    for m in results or []:
        lic = str(m.get("Licence") or m.get("License") or "")
        cc0 = "cc0" in lic.lower() or "public domain" in lic.lower()
        ccby = lic.upper().startswith("CC-BY") or lic.upper().startswith("CC BY")
        if not (cc0 or (ccby and SETTINGS.get("allow_ccby"))):
            continue
        if m.get("Animated"):
            continue
        url = m.get("Download")
        if not url or not str(url).lower().split("?")[0].endswith(".glb"):
            continue
        try:
            blob = requests.get(url, timeout=60).content
            if blob[:4] != b"glTF":
                continue
        except Exception:
            continue
        title = str(m.get("Title") or q)
        creator = (m.get("Creator") or {}).get("Username", "") if isinstance(m.get("Creator"), dict) else ""
        path = os.path.join(folder, f"{slug}.glb")
        with open(path, "wb") as f:
            f.write(blob)
        credit = "" if cc0 else f"\"{title}\" by {creator or 'unknown'} ({lic}) via Poly Pizza"
        with open(os.path.splitext(path)[0] + ".json", "w", encoding="utf-8") as f:
            json.dump({"title": title, "creator": creator, "license": lic, "credit": credit,
                       "page": f"https://poly.pizza/m/{m.get('ID', '')}"}, f)
        log(f"  downloaded 3D model '{title}' ({lic}) from Poly Pizza")
        build_index(lambda x: None)
        return path
    with open(miss, "w") as f:
        f.write("")
    return None


def credit_for(path):
    mp = os.path.splitext(path)[0] + ".json"
    try:
        with open(mp, encoding="utf-8") as f:
            return json.load(f).get("credit", "")
    except Exception:
        return ""


# ---------------------------------------------------------------- loading
def _quat_mat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]], np.float64)


def _node_matrix(n):
    if "matrix" in n:
        return np.array(n["matrix"], np.float64).reshape(4, 4).T
    M = np.eye(4)
    s = np.array(n.get("scale", [1, 1, 1]), np.float64)
    R = _quat_mat(n.get("rotation", [0, 0, 0, 1]))
    M[:3, :3] = R * s[None, :]
    M[:3, 3] = n.get("translation", [0, 0, 0])
    return M


_CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
_NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def _accessor(gl, bin_, i):
    a = gl["accessors"][i]
    bv = gl["bufferViews"][a["bufferView"]]
    if isinstance(bin_, (list, tuple)):   # .gltf: one or more separate buffers
        bin_ = bin_[bv.get("buffer", 0)]
    dt = np.dtype(_CT[a["componentType"]])
    nc = _NC[a["type"]]
    off = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
    stride = bv.get("byteStride", 0) or dt.itemsize * nc
    cnt = a["count"]
    if stride == dt.itemsize * nc:
        arr = np.frombuffer(bin_, dt, cnt * nc, off).reshape(cnt, nc)
    else:
        raw = np.frombuffer(bin_, np.uint8, stride * (cnt - 1) + dt.itemsize * nc, off)
        arr = np.stack([np.frombuffer(raw[k * stride:k * stride + dt.itemsize * nc].tobytes(), dt)
                        for k in range(cnt)])
    arr = arr.astype(np.float64)
    if a.get("normalized"):
        arr /= float(np.iinfo(dt).max) if np.issubdtype(dt, np.integer) else 1.0
    return arr


def _image(gl, bin_, tex_i, base_dir=None):
    from PIL import Image
    try:
        src = gl["textures"][tex_i]["source"]
        im = gl["images"][src]
        if "uri" in im:
            data = _uri_bytes(im["uri"], base_dir)
        else:
            bv = gl["bufferViews"][im["bufferView"]]
            buf = bin_[bv.get("buffer", 0)] if isinstance(bin_, (list, tuple)) else bin_
            data = buf[bv.get("byteOffset", 0): bv.get("byteOffset", 0) + bv["byteLength"]]
        return np.asarray(Image.open(io.BytesIO(data)).convert("RGB"), np.float64) / 255.0
    except Exception:
        return None


def _uri_bytes(uri, base_dir):
    """A glTF file reference: embedded base64 data, or a file next to the .gltf (never outside its folder)."""
    import base64
    from urllib.parse import unquote
    if uri.startswith("data:"):
        return base64.b64decode(uri.split(",", 1)[1])
    base = os.path.realpath(base_dir or ".")
    p = os.path.realpath(os.path.join(base, unquote(uri)))
    if not (p == base or p.startswith(base + os.sep)) or not os.path.isfile(p):
        raise ValueError("missing or outside file: " + uri)
    with open(p, "rb") as f:
        return f.read()


def _sample(img, uv):
    h, w = img.shape[:2]
    u = np.mod(uv[:, 0], 1.0)
    v = np.mod(uv[:, 1], 1.0)
    x = np.clip((u * (w - 1)).astype(int), 0, w - 1)
    y = np.clip((v * (h - 1)).astype(int), 0, h - 1)  # glTF: v down from the top
    return img[y, x]


def load_glb(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"glTF":
        raise ValueError("not a .glb file")
    off = 12
    gl, bin_ = None, b""
    while off < len(data):
        ln, typ = struct.unpack_from("<II", data, off)
        chunk = data[off + 8: off + 8 + ln]
        if typ == 0x4E4F534A:
            gl = json.loads(chunk.decode("utf-8"))
        elif typ == 0x004E4942:
            bin_ = chunk
        off += 8 + ln
    if gl is None:
        raise ValueError("no glTF JSON")
    return _load_gl(gl, bin_, os.path.dirname(path))


def load_gltf(path):
    """A .gltf file (JSON) with its .bin buffers and textures next to it."""
    with open(path, encoding="utf-8") as f:
        gl = json.load(f)
    base = os.path.dirname(path)
    bufs = [_uri_bytes(b["uri"], base) if b.get("uri") else b"" for b in gl.get("buffers", [])]
    return _load_gl(gl, bufs, base)


def _load_gl(gl, bin_, base_dir):
    images = {}
    V, F, C = [], [], []
    base = 0

    def walk(ni, parent):
        nonlocal base
        n = gl["nodes"][ni]
        M = parent @ _node_matrix(n)
        if "mesh" in n:
            for prim in gl["meshes"][n["mesh"]].get("primitives", []):
                if prim.get("mode", 4) != 4 or "POSITION" not in prim["attributes"]:
                    continue
                pos = _accessor(gl, bin_, prim["attributes"]["POSITION"])
                pos = (np.c_[pos, np.ones(len(pos))] @ M.T)[:, :3]
                idx = (_accessor(gl, bin_, prim["indices"]).astype(np.int64).ravel() if "indices" in prim
                       else np.arange(len(pos)))
                tris = idx[: len(idx) // 3 * 3].reshape(-1, 3)
                mat = gl.get("materials", [{}])[prim["material"]] if "material" in prim else {}
                pbr = mat.get("pbrMetallicRoughness", {})
                factor = np.array(pbr.get("baseColorFactor", [0.8, 0.8, 0.8, 1.0])[:3], np.float64)
                cols = np.tile(factor, (len(tris), 1))
                if "COLOR_0" in prim["attributes"]:
                    vc = _accessor(gl, bin_, prim["attributes"]["COLOR_0"])[:, :3]
                    cols = vc[tris].mean(axis=1) * factor
                elif "baseColorTexture" in pbr and "TEXCOORD_0" in prim["attributes"]:
                    ti = pbr["baseColorTexture"]["index"]
                    if ti not in images:
                        images[ti] = _image(gl, bin_, ti, base_dir)
                    if images[ti] is not None:
                        uv = _accessor(gl, bin_, prim["attributes"]["TEXCOORD_0"])
                        cols = _sample(images[ti], uv[tris].mean(axis=1)) * factor
                V.append(pos)
                F.append(tris + base)
                C.append(cols)
                base += len(pos)
        for c in n.get("children", []):
            walk(c, M)

    scene = gl.get("scenes", [{}])[gl.get("scene", 0)] if gl.get("scenes") else {"nodes": list(range(len(
        gl.get("nodes", []))))}
    for ni in scene.get("nodes", []):
        walk(ni, np.eye(4))
    if not V:
        raise ValueError("no triangles")
    return np.concatenate(V), np.concatenate(F), np.concatenate(C)


def load_obj(path):
    from PIL import Image
    folder = os.path.dirname(path)
    mats, cur = {}, None
    V, VT, F, C, FT = [], [], [], [], []
    color = np.array([0.8, 0.8, 0.8])
    tex = None
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    for ln in lines:
        if ln.startswith("mtllib"):
            mp = os.path.join(folder, ln.split(None, 1)[1].strip())
            if os.path.isfile(mp):
                with open(mp, encoding="utf-8", errors="replace") as fm:
                    for ml in fm:
                        p = ml.split()
                        if not p:
                            continue
                        if p[0] == "newmtl":
                            cur = p[1]
                            mats[cur] = {"Kd": [0.8, 0.8, 0.8]}
                        elif p[0] == "Kd" and cur:
                            mats[cur]["Kd"] = [float(x) for x in p[1:4]]
                        elif p[0] == "map_Kd" and cur:
                            mats[cur]["map"] = os.path.join(folder, ml.split(None, 1)[1].strip())
    imgs = {}
    for ln in lines:
        p = ln.split()
        if not p:
            continue
        if p[0] == "v":
            V.append([float(x) for x in p[1:4]])
        elif p[0] == "vt":
            VT.append([float(x) for x in p[1:3]])
        elif p[0] == "usemtl":
            m = mats.get(p[1], {})
            color = np.array(m.get("Kd", [0.8, 0.8, 0.8]))
            tex = None
            if m.get("map") and os.path.isfile(m["map"]):
                if m["map"] not in imgs:
                    try:
                        imgs[m["map"]] = np.asarray(Image.open(m["map"]).convert("RGB"), np.float64) / 255.0
                    except Exception:
                        imgs[m["map"]] = None
                tex = imgs[m["map"]]
        elif p[0] == "f":
            vi, ti = [], []
            for tok in p[1:]:
                parts = tok.split("/")
                k = int(parts[0])
                vi.append(k - 1 if k > 0 else len(V) + k)
                if len(parts) > 1 and parts[1]:
                    k2 = int(parts[1])
                    ti.append(k2 - 1 if k2 > 0 else len(VT) + k2)
            for k in range(1, len(vi) - 1):
                F.append((vi[0], vi[k], vi[k + 1]))
                c = color
                if tex is not None and len(ti) == len(vi):
                    uv = np.array([VT[ti[0]], VT[ti[k]], VT[ti[k + 1]]]).mean(axis=0)
                    h, w = tex.shape[:2]
                    c = tex[int(np.clip((1 - uv[1] % 1.0) * (h - 1), 0, h - 1)),
                            int(np.clip((uv[0] % 1.0) * (w - 1), 0, w - 1))] * color
                C.append(c)
    if not F:
        raise ValueError("no faces")
    return np.array(V, np.float64), np.array(F, np.int64), np.array(C, np.float64)


@lru_cache(maxsize=48)
def load(path):
    """(vertices, faces, colours) normalised: centred, standing on y=0, a sensible height. Cached."""
    cache = os.path.splitext(path)[0] + ".npz"
    try:
        if os.path.isfile(cache) and os.path.getmtime(cache) >= os.path.getmtime(path):
            z = np.load(cache)
            return z["v"], z["f"], z["c"]
    except Exception:
        pass
    low = path.lower()
    v, f, c = load_glb(path) if low.endswith(".glb") else (load_gltf(path) if low.endswith(".gltf") else
                                                           load_obj(path))
    lo, hi = v.min(axis=0), v.max(axis=0)
    size = hi - lo
    words = set(_words(os.path.relpath(path, FOLDER) if path.startswith(FOLDER) else os.path.basename(path)))
    target = 1.7
    for keys, h in SIZES:
        if words & set(keys):
            target = h
            break
    s = target / max(size[1], 1e-6)
    if max(size[0], size[2]) * s > target * 2.2:  # long flat things: fit the longest side instead
        s = target * 2.2 / max(size[0], size[2])
    v = (v - [(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2]) * s
    v, f, c = v.astype(np.float32), f.astype(np.int32), np.clip(c, 0, 1).astype(np.float32)
    try:
        np.savez_compressed(cache, v=v, f=f, c=c)
    except Exception:
        pass
    return v, f, c


def meshes(path, color=None):
    from .engine import Mesh, rgb
    v, f, c = load(path)
    if color:
        c = np.tile(rgb(color), (len(f), 1)) * 0.6 + c * 0.4
    return [Mesh(v, f, c.copy(), shine=0.3)]
