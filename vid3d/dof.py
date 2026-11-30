"""Depth of field: on close-ups, what the camera looks at stays sharp and the background (and anything much nearer)
softly blurs, like a real camera lens.

depth_map() gives the distance from the camera at every pixel (at a low resolution: blur doesn't need more). On the
GPU it's one extra cheap pass; otherwise it's drawn on the CPU. The floor is worked out exactly from the camera ray.
"""
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

FAR = 1e4  # "nothing here" (sky / background): fully blurred


def _floor_depth(cam, w, h):
    """Distance along each pixel's ray to the floor (y = 0), FAR where the ray misses it."""
    r, u, f = cam.basis()
    focal = (min(w, h) / 2) / math.tan(math.radians(cam.fov) / 2)
    xs = (np.arange(w, dtype=np.float32) + 0.5 - w / 2) / focal
    ys = (h / 2 - (np.arange(h, dtype=np.float32) + 0.5)) / focal
    X, Y = np.meshgrid(xs, ys)
    d = f[None, None] + X[..., None] * r[None, None] + Y[..., None] * u[None, None]   # rays (z = 1 along f)
    dy = d[..., 1]
    eye_y = float(cam.eye[1])
    with np.errstate(divide="ignore", invalid="ignore"):
        k = np.where(dy < -1e-4, -eye_y / dy, np.inf)
    k = np.where((k > 0) & np.isfinite(k), k, np.inf)
    dist = k * np.linalg.norm(d, axis=-1)
    return np.where(np.isfinite(dist) & (dist < 60), dist, FAR).astype(np.float32)


def _cpu_depth(meshes, cam, w, h):
    """Nearest surface distance per pixel, drawn far to near (painter's order) into a float image."""
    img = Image.new("F", (w, h), FAR)
    tris = [m.v[m.f] for m in meshes if m is not None and len(m.f) and m.alpha > 0.3]
    if not tris:
        return np.asarray(img, np.float32).copy()
    T = np.concatenate(tris)
    P, z = cam.project(T.reshape(-1, 3), w, h)
    P = P.reshape(-1, 3, 2)
    z = z.reshape(-1, 3)
    ok = (z > 0.05).all(axis=1)
    pad = max(w, h)
    ok &= ~((P[:, :, 0] < -pad).all(axis=1) | (P[:, :, 0] > w + pad).all(axis=1) |
            (P[:, :, 1] < -pad).all(axis=1) | (P[:, :, 1] > h + pad).all(axis=1))
    dist = np.linalg.norm(T.mean(axis=1) - cam.eye[None], axis=1)
    # tiny triangles don't matter for a blur mask: skip them (they're most of a detailed model)
    area = np.abs((P[:, 1, 0] - P[:, 0, 0]) * (P[:, 2, 1] - P[:, 0, 1]) -
                  (P[:, 2, 0] - P[:, 0, 0]) * (P[:, 1, 1] - P[:, 0, 1]))
    ok &= area > 0.15
    idx = np.nonzero(ok)[0]
    idx = idx[np.argsort(-dist[idx])]
    d = ImageDraw.Draw(img)
    Pl = P.tolist()
    for i in idx:
        d.polygon([tuple(p) for p in Pl[i]], fill=float(dist[i]))
    return np.asarray(img, np.float32).copy()


def depth_map(meshes, cam, w, h, look=None):
    """(h, w) float32 distances from the camera."""
    dep = None
    from .engine import BACKEND
    if BACKEND.get("last") == "gpu":
        try:
            from . import gpu
            dep = gpu.depth(meshes, cam, w, h)
        except Exception:
            dep = None
    if dep is None:
        dep = _cpu_depth(meshes, cam, w, h)
    if look is None or getattr(look, "floor_on", True):
        dep = np.minimum(dep, _floor_depth(cam, w, h))
    return dep


def apply(img, depth, focus, strength=1.0):
    """Blur img by how far each pixel is from the focus distance. strength 0-1 (fades the effect in)."""
    if strength <= 0.01 or depth is None:
        return img
    W, H = img.size
    # sharp within ~15% of the focus distance, fully soft from ~60% further (or nearer)
    near_ok, span = focus * 0.15, focus * 0.55
    w = np.clip((np.abs(depth - focus) - near_ok) / span, 0.0, 1.0) * float(strength)
    wimg = Image.fromarray((w * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(1.0))
    wimg = wimg.resize((W, H), Image.BILINEAR)
    k = np.asarray(wimg, np.float32)[..., None] / 255.0
    # two blur strengths, blended by how out of focus a pixel is (cheap: blurred at half size)
    small = img.resize((max(8, W // 2), max(8, H // 2)), Image.BILINEAR)
    rad = max(1.0, H / 2 / 150)
    b1 = np.asarray(small.filter(ImageFilter.GaussianBlur(rad * 0.45)).resize((W, H), Image.BILINEAR), np.float32)
    b2 = np.asarray(small.filter(ImageFilter.GaussianBlur(rad)).resize((W, H), Image.BILINEAR), np.float32)
    a = np.asarray(img, np.float32)
    lo = np.clip(k * 2, 0, 1)
    hi = np.clip(k * 2 - 1, 0, 1)
    out = a * (1 - lo) + b1 * lo
    out = out * (1 - hi) + b2 * hi
    return Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8), "RGB")
