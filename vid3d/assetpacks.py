"""Free 3D asset packs you can download from inside the app (all CC0: free for monetized videos, no credit needed).

Safety (and why antivirus programs have nothing to object to):
- Only https downloads, only from the packs' own sites (kenney.nl, opengameart.org), only .zip files.
- A pack is unpacked with lib3d.safe_extract: only models, textures and text come out; programs, scripts and
  shortcuts never do, and nothing can be written outside the models3d folder.
- Nothing downloaded is ever run. The app only reads the model files to draw them.

Each pack's download link is read from its page when you press Download, so it keeps working when the site
renames its files. If a site changes, "Open page" + "Install a zip I downloaded…" always works.
"""
import json
import os
import re
import shutil
import time
from urllib.parse import urljoin, urlparse

from . import lib3d

ALLOWED_HOSTS = {"kenney.nl", "www.kenney.nl", "opengameart.org", "www.opengameart.org"}
MAX_DOWNLOAD = 400 * 1024 * 1024
# a normal browser's headers: some sites turn away requests that don't look like a browser
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0 Safari/537.36 3DExplainer/1.0",
      "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/zip,*/*;q=0.8",
      "Accept-Language": "en-US,en;q=0.9"}
PACK_INFO = "_pack.json"

# (id, name, author, page, what's in it, rough model count, zip file name hint)
CATALOG = [
    ("kenney-city-commercial", "City Kit (Commercial)", "Kenney", "https://kenney.nl/assets/city-kit-commercial",
     "Shops, offices and city buildings", 50, "city-kit-commercial"),
    ("kenney-city-suburban", "City Kit (Suburban)", "Kenney", "https://kenney.nl/assets/city-kit-suburban",
     "Houses, fences, trees for neighbourhoods", 40, "city-kit-suburban"),
    ("kenney-city-roads", "City Kit (Roads)", "Kenney", "https://kenney.nl/assets/city-kit-roads",
     "Roads, crossings, bridges, lights", 60, "city-kit-roads"),
    ("kenney-car", "Car Kit", "Kenney", "https://kenney.nl/assets/car-kit",
     "Cars, trucks, buses, police, taxi, ambulance", 40, "car-kit"),
    ("kenney-furniture", "Furniture Kit", "Kenney", "https://kenney.nl/assets/furniture-kit",
     "Rooms: chairs, tables, beds, kitchen, bathroom", 140, "furniture-kit"),
    ("kenney-nature", "Nature Kit", "Kenney", "https://kenney.nl/assets/nature-kit",
     "Trees, rocks, plants, cliffs, paths", 330, "nature-kit"),
    ("kenney-food", "Food Kit", "Kenney", "https://kenney.nl/assets/food-kit",
     "Fruit, vegetables, meals, drinks, cutlery", 200, "food-kit"),
    ("kenney-space", "Space Kit", "Kenney", "https://kenney.nl/assets/space-kit",
     "Rockets, bases, rovers, astronauts, terrain", 150, "space-kit"),
    ("kenney-castle", "Castle Kit", "Kenney", "https://kenney.nl/assets/castle-kit",
     "Walls, towers, gates, siege weapons", 70, "castle-kit"),
    ("kenney-pirate", "Pirate Kit", "Kenney", "https://kenney.nl/assets/pirate-kit",
     "Ships, cannons, treasure, palm islands", 70, "pirate-kit"),
    ("kenney-survival", "Survival Kit", "Kenney", "https://kenney.nl/assets/survival-kit",
     "Tents, tools, campfire, crates, barrels", 80, "survival-kit"),
    ("kenney-holiday", "Holiday Kit", "Kenney", "https://kenney.nl/assets/holiday-kit",
     "Christmas trees, presents, snowmen, lights", 100, "holiday-kit"),
    ("kenney-city-industrial", "City Kit (Industrial)", "Kenney", "https://kenney.nl/assets/city-kit-industrial",
     "Factories, warehouses, chimneys, solar and wind power", 35, "city-kit-industrial"),
    ("kenney-train", "Train Kit", "Kenney", "https://kenney.nl/assets/train-kit",
     "Steam and modern trains, carriages, freight cars, tracks", 45, "train-kit"),
    ("kenney-watercraft", "Watercraft Kit", "Kenney", "https://kenney.nl/assets/watercraft-kit",
     "Boats, ships, sailboats, buoys, docks", 45, "watercraft"),
    ("kenney-factory", "Factory Kit", "Kenney", "https://kenney.nl/assets/factory-kit",
     "Conveyor belts, machines, robot arms, crates", 140, "factory-kit"),
    ("kenney-graveyard", "Graveyard Kit", "Kenney", "https://kenney.nl/assets/graveyard-kit",
     "Graves, coffins, crypts, pumpkins, spooky trees, ghosts", 90, "graveyard-kit"),
    ("kenney-fantasy-town", "Fantasy Town Kit", "Kenney", "https://kenney.nl/assets/fantasy-town-kit",
     "Old-town houses, walls, market stalls, a windmill", 160, "fantasy-town-kit"),
    ("kenney-mini-characters", "Mini Characters", "Kenney", "https://kenney.nl/assets/mini-characters",
     "Little people of all kinds, including wheelchair users", 25, "mini-characters"),
    ("quaternius-farm-animals", "Farm Animals", "Quaternius",
     "https://opengameart.org/content/lowpoly-animated-farm-animal-pack", "Cow, pig, horse, sheep, llama, dog", 6,
     ""),
    ("quaternius-food", "Low Poly Food Pack", "Quaternius", "https://opengameart.org/content/low-poly-food-pack",
     "100+ foods and drinks", 100, ""),
    ("quaternius-rpg", "Low Poly RPG Pack", "Quaternius", "https://opengameart.org/content/low-poly-rpg-pack",
     "Swords, shields, potions, gold, gems", 100, ""),
    ("quaternius-nature", "Stylized Nature MegaKit", "Quaternius",
     "https://opengameart.org/content/stylized-nature-megakit", "110+ trees, flowers, rocks, mushrooms", 110, ""),
    ("quaternius-fantasy-props", "Fantasy Props MegaKit", "Quaternius",
     "https://opengameart.org/content/fantasy-props-megakit", "Furniture, market stalls, barrels, weapons", 200, ""),
    ("quaternius-scifi", "Sci-Fi Essentials Kit", "Quaternius",
     "https://opengameart.org/content/sci-fi-essentials-kit", "Robots, aliens, guns, holograms, planets", 60, ""),
    ("kaykit-minigame", "Mini Game Variety Pack", "KayKit (Kay Lousberg)",
     "https://opengameart.org/content/kaykit-mini-game-variety-pack-10", "Hearts, stars, bombs, coins, props", 100,
     ""),
    ("kaykit-medieval", "Medieval Builder Pack", "KayKit (Kay Lousberg)",
     "https://opengameart.org/content/kaykit-medieval-builder-pack-10", "Castles, houses, walls, towers", 150, ""),
    ("kaykit-dungeon", "Dungeon Pack", "KayKit (Kay Lousberg)",
     "https://opengameart.org/content/kaykit-dungeon-pack-10", "Dungeon walls, chests, torches, furniture", 120,
     ""),
]
PACKS = {p[0]: dict(zip(("id", "name", "author", "page", "about", "models", "hint"), p)) for p in CATALOG}
# mirrors on opengameart.org whose name differs from the kenney.nl page
for _pid, _url in {"kenney-mini-characters": "https://opengameart.org/content/mini-character-1"}.items():
    PACKS[_pid]["mirror"] = _url


def folder_of(pid):
    return os.path.join(lib3d.FOLDER, "packs", pid)


def _host_ok(url):
    u = urlparse(url)
    return u.scheme == "https" and u.hostname in ALLOWED_HOSTS


def _get(url, **kw):
    import requests
    if not _host_ok(url):
        raise ValueError(f"not an allowed download site: {url}")
    r = requests.get(url, headers=UA, timeout=kw.pop("timeout", 30), allow_redirects=False, **kw)
    hops = 0
    while r.is_redirect and hops < 5:          # follow redirects only within the allowed sites
        nxt = urljoin(url, r.headers.get("Location", ""))
        if not _host_ok(nxt):
            raise ValueError(f"the download tried to go to another site: {nxt}")
        url, hops = nxt, hops + 1
        r = requests.get(url, headers=UA, timeout=30, allow_redirects=False, **kw)
    r.raise_for_status()
    return r


def zip_links(html, base):
    """Every .zip link on a page, absolute, on the allowed sites: in href/data-* attributes, or written out in
    the page's text or scripts (some sites put the link in a donation pop-up)."""
    out = []
    html = (html or "").replace("\\/", "/").replace("&amp;", "&")
    pats = (r"""(?:href|data-href|data-url|data-download|content)\s*=\s*["']([^"']+?\.zip)(?:\?[^"']*)?["']""",
            r"""["'(\s](https?://[^"'()\s<>]+?\.zip)(?:\?[^"'()\s<>]*)?(?=["')\s<])""",
            r"""["'](/[^"'\s<>]+?\.zip)["']""")
    for pat in pats:
        for m in re.finditer(pat, html, re.I):
            u = urljoin(base, m.group(1))
            if _host_ok(u) and u not in out:
                out.append(u)
    return out


def mirror_of(pack):
    """The same pack on opengameart.org (Kenney uploads his packs there too), used if the main site fails."""
    if pack.get("mirror"):
        return pack["mirror"]
    if "kenney.nl/assets/" in (pack.get("page") or ""):
        return "https://opengameart.org/content/" + pack["page"].rstrip("/").rsplit("/", 1)[-1]
    return ""


def candidates(pack, log=print):
    """Download links to try, best first: the pack's own page, then its mirror. Returns (links, problems)."""
    links, problems = [], []
    hint = (pack.get("hint") or "").lower()
    for page in [pack.get("page"), mirror_of(pack)]:
        if not page:
            continue
        try:
            found = zip_links(_get(page).text, page)
        except Exception as e:
            problems.append(f"{urlparse(page).hostname}: {_why(e)}")
            continue
        if not found:
            problems.append(f"{urlparse(page).hostname}: no download link on the page")
            continue
        found.sort(key=lambda u: (hint not in u.lower() if hint else False, "source" in u.lower(),
                                  "bundle" in u.lower() or "all-in" in u.lower(), len(u)))
        links += [u for u in found if u not in links]
    return links, problems


def _why(e):
    """A short reason for a failed request."""
    import requests
    if isinstance(e, requests.HTTPError) and e.response is not None:
        code = e.response.status_code
        return {403: "the site refused the download (403)", 404: "the page or file is gone (404)",
                429: "too many requests — try again in a minute (429)"}.get(code, f"error {code}")
    if isinstance(e, requests.ConnectionError):
        return "couldn't connect (offline, or a firewall/antivirus is blocking it)"
    if isinstance(e, requests.Timeout):
        return "the site took too long to answer"
    return str(e)[:120] or e.__class__.__name__


def resolve(pack):
    """The pack's best download link (its own page first, then its mirror)."""
    links, problems = candidates(pack)
    if not links:
        raise ValueError("no download link found (" + "; ".join(problems) + ") — use Open page and then "
                         "'Install a zip I downloaded…'")
    return links[0]


SIZES = os.path.join(lib3d.FOLDER, "_sizes.json")   # download sizes read from the sites (kept for a week)


def _head_size(url):
    """Content-Length of a download (following redirects only within the allowed sites), or 0."""
    import requests
    for _ in range(6):
        if not _host_ok(url):
            return 0
        r = requests.head(url, headers=UA, timeout=15, allow_redirects=False)
        if r.is_redirect:
            url = urljoin(url, r.headers.get("Location", ""))
            continue
        n = int(r.headers.get("Content-Length") or 0)
        if n:
            return n
        r = requests.get(url, headers=UA, timeout=15, stream=True)   # some servers only say it on GET
        n = int(r.headers.get("Content-Length") or 0)
        r.close()
        return n
    return 0


def download_size(pid, max_age_days=7):
    """Bytes the pack's zip takes to download (0 if the site doesn't say). Cached."""
    try:
        with open(SIZES, encoding="utf-8") as f:
            cache = json.load(f)
    except Exception:
        cache = {}
    hit = cache.get(pid)
    if hit and time.time() - hit[1] < max_age_days * 86400:
        return hit[0]
    n = _head_size(resolve(PACKS[pid]))
    cache[pid] = [n, time.time()]
    try:
        os.makedirs(lib3d.FOLDER, exist_ok=True)
        with open(SIZES, "w", encoding="utf-8") as f:
            json.dump(cache, f)
    except OSError:
        pass
    return n


def cached_size(pid):
    try:
        with open(SIZES, encoding="utf-8") as f:
            return (json.load(f).get(pid) or [0])[0]
    except Exception:
        return 0


def disk_size(pid):
    """Bytes a pack takes in your library."""
    total = 0
    for root, _, files in os.walk(folder_of(pid)):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def human(n):
    if not n:
        return ""
    for unit, k in (("GB", 1 << 30), ("MB", 1 << 20), ("KB", 1 << 10)):
        if n >= k:
            v = n / k
            return f"{v:.1f} {unit}" if v < 10 else f"{v:.0f} {unit}"
    return f"{n} B"


def download(pid, log=print, progress=None, cancel=None):
    """Download and install a pack. Returns the install report (see check)."""
    import zipfile
    pack = PACKS[pid]
    log(f"Downloading {pack['name']} ({pack['author']})…")
    links, problems = candidates(pack, log)
    tmp_dir = os.path.join(lib3d.FOLDER, "_downloads")
    os.makedirs(tmp_dir, exist_ok=True)
    part = os.path.join(tmp_dir, pid + ".zip.part")
    zpath = os.path.join(tmp_dir, pid + ".zip")
    for url in links[:4]:
        try:
            _fetch(url, part, progress, cancel)
            if not zipfile.is_zipfile(part):
                raise ValueError("the site sent a web page instead of the zip")
            os.replace(part, zpath)
            if urlparse(url).hostname != urlparse(pack.get("page") or "").hostname:
                log(f"  (got it from {urlparse(url).hostname})")
            break
        except RuntimeError:
            raise
        except Exception as e:
            problems.append(f"{urlparse(url).hostname}: {_why(e)}")
            log(f"  {urlparse(url).hostname} didn't work ({_why(e)}), trying the next source…")
            try:
                os.remove(part)
            except OSError:
                pass
    else:
        raise ValueError("couldn't download it: " + ("; ".join(problems) or "no download link found") +
                         ". Press Open page, download the zip in your browser, then 'Install a zip I downloaded…'")
    try:   # the real size, for the window's Size column
        cache = {}
        if os.path.isfile(SIZES):
            with open(SIZES, encoding="utf-8") as f:
                cache = json.load(f)
        cache[pid] = [os.path.getsize(zpath), time.time()]
        with open(SIZES, "w", encoding="utf-8") as f:
            json.dump(cache, f)
    except Exception:
        pass
    try:
        return install_zip(zpath, pid, pack, log)
    finally:
        try:
            os.remove(zpath)
        except OSError:
            pass


def _fetch(url, part, progress=None, cancel=None):
    """Stream one download to `part` (size-capped, cancellable)."""
    r = _get(url, stream=True, timeout=60)
    if "text/html" in (r.headers.get("Content-Type") or "").lower():
        r.close()
        raise ValueError("the site sent a web page instead of the zip")
    total = int(r.headers.get("Content-Length") or 0)
    if total > MAX_DOWNLOAD:
        raise ValueError(f"the pack is unusually big ({total // 1048576} MB)")
    got = 0
    with open(part, "wb") as f:
        for chunk in r.iter_content(1 << 20):
            if cancel and cancel():
                f.close()
                os.remove(part)
                raise RuntimeError("Cancelled")
            got += len(chunk)
            if got > MAX_DOWNLOAD:
                raise ValueError("the download is bigger than any model pack should be")
            f.write(chunk)
            if progress and total:
                progress(got / total)


def install_zip(zip_path, pid=None, pack=None, log=print):
    """Install a pack from a zip (downloaded here, or one you downloaded yourself): safely unpacked into
    models3d/packs/<name>, then checked. Returns the check report."""
    import zipfile
    if not zipfile.is_zipfile(zip_path):
        raise ValueError("that file isn't a zip")
    if pid is None:
        base = re.sub(r"[^a-z0-9]+", "-", os.path.splitext(os.path.basename(zip_path))[0].lower()).strip("-")
        pid = "my-" + (base or "pack")
        pack = {"id": pid, "name": os.path.splitext(os.path.basename(zip_path))[0], "author": "your download",
                "page": "", "about": ""}
    dest = folder_of(pid)
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    os.makedirs(dest, exist_ok=True)
    got, skipped = lib3d.safe_extract(zip_path, dest, log)
    with zipfile.ZipFile(zip_path) as z:
        fbx = sum(1 for n in z.namelist() if n.lower().endswith(".fbx"))
    info = {k: pack.get(k, "") for k in ("id", "name", "author", "page", "about")}
    info.update(installed=time.strftime("%Y-%m-%d"), license="CC0" if pid in PACKS else "check the pack's license",
                files=got, skipped=skipped, fbx=fbx)
    with open(os.path.join(dest, PACK_INFO), "w", encoding="utf-8") as f:
        json.dump(info, f, indent=1)
    log(f"  unpacked {got} files" + (f" ({skipped} other files left out: not models or textures)" if skipped else ""))
    return check(pid, log)


def models_in(dest):
    """Model files in a folder, one per model (prefer .glb, then .gltf, then .obj when a pack ships several)."""
    rank = {".glb": 0, ".gltf": 1, ".obj": 2}
    best = {}
    for root, _, files in os.walk(dest):
        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if ext not in rank:
                continue
            key = re.sub(r"[^a-z0-9]", "", os.path.splitext(f)[0].lower())
            p = os.path.join(root, f)
            if key not in best or rank[ext] < rank[os.path.splitext(best[key])[1].lower()]:
                best[key] = p
    return sorted(best.values())


def check(pid, log=print, progress=None, cancel=None):
    """Try to load every model of a pack; the ones that can't be drawn are left out of the library.
    Returns {"usable", "broken", "unsupported" (e.g. FBX-only), "total"}."""
    dest = folder_of(pid)
    paths = models_in(dest)
    bad = lib3d.broken()
    usable, failed = 0, []
    for k, p in enumerate(paths):
        if cancel and cancel():
            break
        rel = os.path.relpath(p, lib3d.FOLDER).replace("\\", "/")
        try:
            v, f, c = lib3d.load(p)
            if len(f) == 0:
                raise ValueError("empty")
            usable += 1
            bad.discard(rel)
        except Exception:
            failed.append(rel)
            bad.add(rel)
        if progress:
            progress((k + 1) / max(1, len(paths)))
    try:
        with open(os.path.join(dest, PACK_INFO), encoding="utf-8") as fh:
            fbx = int(json.load(fh).get("fbx", 0))
    except Exception:
        fbx = 0
    with open(lib3d.BROKEN, "w", encoding="utf-8") as fh:
        json.dump(sorted(bad), fh)
    lib3d.build_index(lambda m: None)
    rep = {"usable": usable, "broken": len(failed), "unsupported": fbx, "total": len(paths)}
    info_p = os.path.join(dest, PACK_INFO)
    try:
        with open(info_p, encoding="utf-8") as fh:
            info = json.load(fh)
        info["check"] = rep
        with open(info_p, "w", encoding="utf-8") as fh:
            json.dump(info, fh, indent=1)
    except Exception:
        pass
    log(f"  {usable} model(s) ready to use" + (f", {len(failed)} couldn't be read" if failed else "") +
        (" (this pack only has FBX models, which the app can't read — get its glTF/OBJ version)"
         if not paths and fbx else ""))
    return rep


def installed():
    """{pack id: info} for every installed pack (catalog ones and your own zips)."""
    root = os.path.join(lib3d.FOLDER, "packs")
    out = {}
    if os.path.isdir(root):
        for d in sorted(os.listdir(root)):
            p = os.path.join(root, d, PACK_INFO)
            if os.path.isfile(p):
                try:
                    with open(p, encoding="utf-8") as f:
                        out[d] = json.load(f)
                except Exception:
                    out[d] = {"id": d, "name": d}
    return out


def remove(pid):
    dest = folder_of(pid)
    if os.path.isdir(dest) and os.path.realpath(dest).startswith(os.path.realpath(lib3d.FOLDER) + os.sep):
        shutil.rmtree(dest)
    lib3d.build_index(lambda m: None)
