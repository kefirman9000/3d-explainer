"""GPU renderer (OpenGL 3.3 through moderngl): smooth shading, a real depth buffer, shadow maps, 4x/8x
anti-aliasing, glow on lights and screens, and real pictures painted onto surfaces.

Used automatically when the PC has a working graphics driver. engine.render() falls back to the CPU renderer
if anything here fails, so a video never breaks because of the GPU.
"""
import math

import numpy as np
from PIL import Image, ImageFilter

import threading

_LOCAL = threading.local()  # OpenGL contexts belong to one thread: each thread gets its own


def _state():
    st = getattr(_LOCAL, "st", None)
    if st is None:
        st = _LOCAL.st = {"ctx": None, "res": {}, "tex": {}, "floor": {}}
    return st

VS = """
#version 330
uniform mat4 u_mvp;
uniform mat4 u_light;
in vec3 in_pos;
in vec3 in_norm;
in vec4 in_col;
in vec2 in_extra;
out vec3 v_pos;
out vec3 v_norm;
out vec4 v_col;
out vec2 v_extra;
out vec4 v_lpos;
void main() {
    v_pos = in_pos;
    v_norm = in_norm;
    v_col = in_col;
    v_extra = in_extra;
    v_lpos = u_light * vec4(in_pos, 1.0);
    gl_Position = u_mvp * vec4(in_pos, 1.0);
}
"""

FS = """
#version 330
uniform vec3 u_eye;
uniform vec3 u_light_dir;
uniform vec3 u_fill_dir;
uniform float u_ambient;
uniform vec3 u_fog_col;
uniform float u_fog;
uniform float u_shadow;
uniform int u_use_shadow;
uniform int u_glow_pass;
uniform sampler2DShadow u_smap;
in vec3 v_pos;
in vec3 v_norm;
in vec4 v_col;
in vec2 v_extra;
in vec4 v_lpos;
out vec4 f_color;

float shadow_at() {
    if (u_use_shadow == 0) return 1.0;
    vec3 p = v_lpos.xyz / v_lpos.w * 0.5 + 0.5;
    if (p.x <= 0.0 || p.x >= 1.0 || p.y <= 0.0 || p.y >= 1.0 || p.z >= 1.0) return 1.0;
    vec2 texel = 1.0 / vec2(textureSize(u_smap, 0));
    float s = 0.0;
    for (int i = -2; i <= 2; i++) {
        for (int j = -2; j <= 2; j++) {
            s += texture(u_smap, vec3(p.xy + vec2(float(i), float(j)) * texel * 1.5, p.z - 0.0025));
        }
    }
    return s / 25.0;
}

void main() {
    float emis = v_extra.x;
    float shine = v_extra.y;
    if (u_glow_pass == 1) {
        f_color = (emis > 0.5 && emis < 1.5) ? vec4(v_col.rgb, 1.0) : vec4(0.0, 0.0, 0.0, 1.0);
        return;
    }
    vec3 n = normalize(v_norm);
    if (!gl_FrontFacing) n = -n;
    vec3 V = normalize(u_eye - v_pos);
    vec3 col;
    if (emis > 0.5 && emis < 1.5) {
        col = v_col.rgb;
    } else if (emis > 1.5) {
        // the floor: keeps its colour, darkened where something casts a shadow
        float sh = shadow_at();
        col = v_col.rgb * (1.0 - u_shadow * 1.7 * (1.0 - sh));
    } else {
        float sh = shadow_at();
        float diff = max(dot(n, u_light_dir), 0.0);
        float fill = max(dot(n, u_fill_dir), 0.0);
        float sky = 0.5 + 0.5 * n.y;
        vec3 H = normalize(u_light_dir + V);
        float spec = pow(max(dot(n, H), 0.0), 40.0) * shine * 0.8 * sh;
        float rim = pow(1.0 - max(dot(n, V), 0.0), 3.0) * 0.16;
        float direct = 0.62 * diff * (1.0 - 0.75 * (1.0 - sh));
        col = v_col.rgb * (u_ambient + direct + 0.16 * fill + 0.12 * sky) + vec3(spec + rim);
    }
    float d = length(u_eye - v_pos);
    float fogk = clamp((d - 4.0) / 18.0, 0.0, 1.0) * u_fog;
    col = mix(col, u_fog_col, fogk);
    f_color = vec4(clamp(col, 0.0, 1.0), v_col.a);
}
"""

SHADOW_VS = """
#version 330
uniform mat4 u_light;
in vec3 in_pos;
void main() { gl_Position = u_light * vec4(in_pos, 1.0); }
"""
SHADOW_FS = """
#version 330
void main() { }
"""

TEX_VS = """
#version 330
uniform mat4 u_mvp;
in vec3 in_pos;
in vec2 in_uv;
out vec2 v_uv;
void main() { v_uv = in_uv; gl_Position = u_mvp * vec4(in_pos, 1.0); }
"""
TEX_FS = """
#version 330
uniform sampler2D u_tex;
uniform float u_alpha;
in vec2 v_uv;
out vec4 f_color;
void main() { f_color = vec4(texture(u_tex, v_uv).rgb, u_alpha); }
"""

BG_VS = """
#version 330
in vec2 in_vert;
in vec2 in_uv;
out vec2 v_uv;
void main() { v_uv = in_uv; gl_Position = vec4(in_vert, 0.0, 1.0); }
"""
BG_FS = """
#version 330
uniform sampler2D u_tex;
in vec2 v_uv;
out vec4 f_color;
void main() { f_color = vec4(texture(u_tex, v_uv).rgb, 1.0); }
"""


def context():
    st = _state()
    if st["ctx"] is None:
        import moderngl
        try:
            ctx = moderngl.create_standalone_context(require=330)
        except Exception:
            ctx = moderngl.create_context(standalone=True, require=330)
        _RES = st["res"]
        _CTX = ctx
        _RES["prog"] = _CTX.program(vertex_shader=VS, fragment_shader=FS)
        _RES["shadow"] = _CTX.program(vertex_shader=SHADOW_VS, fragment_shader=SHADOW_FS)
        _RES["tex"] = _CTX.program(vertex_shader=TEX_VS, fragment_shader=TEX_FS)
        _RES["bg"] = _CTX.program(vertex_shader=BG_VS, fragment_shader=BG_FS)
        quad = np.array([-1, -1, 0, 0, 1, -1, 1, 0, -1, 1, 0, 1, 1, 1, 1, 1], np.float32)
        _RES["bg_vbo"] = _CTX.buffer(quad.tobytes())
        _RES["bg_vao"] = _CTX.vertex_array(_RES["bg"], [(_RES["bg_vbo"], "2f 2f", "in_vert", "in_uv")])
        st["ctx"] = ctx
    return st["ctx"]


def info():
    ctx = context()
    try:
        return f"{ctx.info.get('GL_RENDERER', '?')} (OpenGL {ctx.version_code})"
    except Exception:
        return "OpenGL"


def _targets(W, H, samples):
    _RES = _state()["res"]
    key = ("fbo", W, H, samples)
    if key not in _RES:
        ctx = context()
        for k in [k for k in _RES if isinstance(k, tuple) and k[0] == "fbo"]:
            for obj in _RES[k]:
                try:
                    obj.release()
                except Exception:
                    pass
            del _RES[k]
        s = min(samples, int(getattr(ctx, "max_samples", 4) or 4))
        col = ctx.renderbuffer((W, H), 4, samples=s)
        dep = ctx.depth_renderbuffer((W, H), samples=s)
        fbo = ctx.framebuffer(color_attachments=[col], depth_attachment=dep)
        out_col = ctx.renderbuffer((W, H), 4)
        out = ctx.framebuffer(color_attachments=[out_col])
        gW, gH = max(8, W // 4), max(8, H // 4)
        g_col = ctx.renderbuffer((gW, gH), 4)
        g_dep = ctx.depth_renderbuffer((gW, gH))
        glow = ctx.framebuffer(color_attachments=[g_col], depth_attachment=g_dep)
        _RES[key] = (fbo, out, glow, col, dep, out_col, g_col, g_dep)
    return _RES[key]


def _shadow_target(size=2048):
    _RES = _state()["res"]
    key = ("smap", size)
    if key not in _RES:
        ctx = context()
        tex = ctx.depth_texture((size, size))
        tex.compare_func = "<="
        import moderngl
        tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        tex.repeat_x = tex.repeat_y = False
        fbo = ctx.framebuffer(depth_attachment=tex)
        _RES[key] = (tex, fbo)
    return _RES[key]


def _bg_texture(img, key):
    _RES = _state()["res"]
    ctx = context()
    if _RES.get("bg_key") != key:
        old = _RES.get("bg_tex")
        if old is not None:
            old.release()
        data = img.convert("RGB").transpose(Image.FLIP_TOP_BOTTOM).tobytes()
        tex = ctx.texture(img.size, 3, data)
        import moderngl
        tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        _RES["bg_tex"], _RES["bg_key"] = tex, key
    return _RES["bg_tex"]


def _image_texture(key, img):
    _TEX = _state()["tex"]
    ctx = context()
    if key not in _TEX:
        if len(_TEX) > 12:
            for t in _TEX.values():
                t.release()
            _TEX.clear()
        im = img.convert("RGB")
        im.thumbnail((2048, 2048))
        tex = ctx.texture(im.size, 3, im.transpose(Image.FLIP_TOP_BOTTOM).tobytes())
        tex.build_mipmaps()
        import moderngl
        tex.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
        _TEX[key] = tex
    return _TEX[key]


# ---------------------------------------------------------------- matrices
def _perspective(cam, W, H, near=0.05, far=300.0):
    focal = (min(W, H) / 2) / math.tan(math.radians(cam.fov) / 2)
    P = np.zeros((4, 4), np.float64)
    P[0, 0] = 2 * focal / W
    P[1, 1] = 2 * focal / H
    P[2, 2] = (far + near) / (near - far)
    P[2, 3] = 2 * far * near / (near - far)
    P[3, 2] = -1.0
    return P


def _view(eye, r, u, f):
    V = np.eye(4)
    V[0, :3], V[1, :3], V[2, :3] = r, u, -f
    V[0, 3], V[1, 3], V[2, 3] = -np.dot(r, eye), -np.dot(u, eye), np.dot(f, eye)
    return V


def _mat(m):
    return np.asarray(m, np.float32).T.copy().tobytes()


def _light_matrix(L, center, radius):
    L = np.asarray(L, np.float64)
    L = L / np.linalg.norm(L)
    eye = np.asarray(center, np.float64) + L * radius * 2.5
    f = -L
    up = np.array([0, 1, 0], np.float64) if abs(L[1]) < 0.95 else np.array([1, 0, 0], np.float64)
    r = np.cross(f, up)
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    V = _view(eye, r, u, f)
    near, far = 0.1, radius * 5.5
    O = np.eye(4)
    O[0, 0] = O[1, 1] = 1.0 / radius
    O[2, 2] = -2.0 / (far - near)
    O[2, 3] = -(far + near) / (far - near)
    return O @ V


# ---------------------------------------------------------------- geometry
def corner_normals(v, f, crease_deg=38.0):
    """Smooth normals where a surface is curved, sharp ones at real edges (boxes stay crisp)."""
    tri = v[f]
    fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    vn = np.zeros_like(v, dtype=np.float64)
    for k in range(3):
        np.add.at(vn, f[:, k], fn)
    fnn = fn / (np.linalg.norm(fn, axis=1, keepdims=True) + 1e-12)
    vn /= np.linalg.norm(vn, axis=1, keepdims=True) + 1e-12
    cn = vn[f]
    sharp = (cn * fnn[:, None, :]).sum(axis=2) < math.cos(math.radians(crease_deg))
    cn = np.where(sharp[:, :, None], fnn[:, None, :], cn)
    return cn.astype(np.float32), fnn.astype(np.float32)


def _pack(meshes):
    """All triangles as interleaved float32: pos3 norm3 col4 extra2 (emissive, shine), split opaque/transparent."""
    opq, trn, casters = [], [], []
    for m in meshes:
        if m is None or not len(m.f):
            continue
        tri = m.v[m.f].astype(np.float32)
        cn, _ = corner_normals(m.v.astype(np.float64), m.f)
        n = len(m.f)
        col = np.concatenate([m.c.astype(np.float32), np.full((n, 1), m.alpha, np.float32)], axis=1)
        col = np.repeat(col[:, None, :], 3, axis=1)
        ext = np.tile(np.array([1.0 if m.emissive else 0.0, m.shine], np.float32), (n, 3, 1))
        arr = np.concatenate([tri, cn, col, ext], axis=2).reshape(-1, 12)
        (opq if m.alpha >= 0.99 else trn).append((arr, tri))
        if m.shadow and m.alpha > 0.3:
            casters.append(tri.reshape(-1, 3))
    return opq, trn, casters


def _floor_arrays(look, radius=14.0, rings=12, seg=96):
    from .engine import rgb
    fc, ec = rgb(look.floor), rgb(look.floor_edge)
    verts = []
    for i in range(rings):
        r0, r1 = radius * i / rings, radius * (i + 1) / rings
        k0, k1 = i / rings, (i + 1) / rings

        def cv(k):
            c = fc * (1 - k ** 1.6) + ec * (k ** 1.6)
            return np.array([c[0], c[1], c[2], 1 - 0.95 * k ** 3], np.float32)
        c0, c1 = cv(k0), cv(k1)
        for j in range(seg):
            a0, a1 = 2 * math.pi * j / seg, 2 * math.pi * (j + 1) / seg
            p = [(r0 * math.cos(a0), 0, r0 * math.sin(a0)), (r1 * math.cos(a0), 0, r1 * math.sin(a0)),
                 (r1 * math.cos(a1), 0, r1 * math.sin(a1)), (r0 * math.cos(a1), 0, r0 * math.sin(a1))]
            cs = [c0, c1, c1, c0]
            for idx in (0, 1, 2, 0, 2, 3):
                verts.append(list(p[idx]) + [0, 1, 0] + list(cs[idx]) + [2.0, 0.0])
    if look.grid:
        g = rgb(look.grid)
        for x in np.arange(-8, 8.01, 1.0):
            for horiz in (False, True):
                w = 0.015
                if horiz:
                    p = [(-8, 0.003, x - w), (8, 0.003, x - w), (8, 0.003, x + w), (-8, 0.003, x + w)]
                else:
                    p = [(x - w, 0.003, -8), (x + w, 0.003, -8), (x + w, 0.003, 8), (x - w, 0.003, 8)]
                for idx in (0, 1, 2, 0, 2, 3):
                    verts.append(list(p[idx]) + [0, 1, 0] + [g[0], g[1], g[2], 0.35] + [1.0, 0.0])
    return np.array(verts, np.float32)


# ---------------------------------------------------------------- the frame
def render(meshes, cam, W, H, look, background, bg_key, quads=None, samples=4, glow=True):
    """quads: [(corners (4,3) TL TR BR BL, PIL image, cache key, alpha)] — pictures painted onto the scene."""
    import moderngl
    ctx = context()
    _RES = _state()["res"]
    _FLOOR = _state()["floor"]
    fbo, out, glow_fbo = _targets(W, H, samples)[:3]
    prog = _RES["prog"]
    opq, trn, casters = _pack(meshes)

    r, u, f = cam.basis()
    eye = cam.eye.astype(np.float64)
    P = _perspective(cam, W, H)
    V = _view(eye, r.astype(np.float64), u.astype(np.float64), f.astype(np.float64))
    mvp = P @ V

    # ---- shadow map (always bound, so the shader's shadow sampler never points at a colour texture)
    use_shadow = 0
    lightm = np.eye(4)
    smap, sfbo = _shadow_target()
    if casters and look.shadow > 0:
        C = np.concatenate(casters)
        tgt = cam.target.astype(np.float64)
        d = np.linalg.norm(C - tgt, axis=1)
        near = C[d < 16]
        if len(near):
            lo, hi = near.min(axis=0), near.max(axis=0)
            center = (lo + hi) / 2
            center[1] = max(center[1] * 0.5, 0.0)
            radius = float(np.clip(np.linalg.norm(hi - lo) / 2 + 1.5, 3.0, 16.0))
            lightm = _light_matrix(look.light, center, radius)
            sfbo.use()
            sfbo.clear(depth=1.0)
            ctx.enable(moderngl.DEPTH_TEST)
            ctx.disable(moderngl.BLEND)
            sbuf = ctx.buffer(C.astype(np.float32).tobytes())
            svao = ctx.vertex_array(_RES["shadow"], [(sbuf, "3f", "in_pos")])
            _RES["shadow"]["u_light"].write(_mat(lightm))
            svao.render(moderngl.TRIANGLES)
            svao.release()
            sbuf.release()
            use_shadow = 1
    if not use_shadow:
        sfbo.use()
        sfbo.clear(depth=1.0)
    smap.use(location=1)

    # ---- main pass
    fbo.use()
    ctx.viewport = (0, 0, W, H)
    fbo.clear(0.0, 0.0, 0.0, 1.0, depth=1.0)
    ctx.disable(moderngl.DEPTH_TEST)
    bg = _bg_texture(background, bg_key)
    bg.use(location=0)
    _RES["bg"]["u_tex"].value = 0
    _RES["bg_vao"].render(moderngl.TRIANGLE_STRIP)

    ctx.enable(moderngl.DEPTH_TEST | moderngl.BLEND)
    ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
    from .engine import rgb
    L = np.asarray(look.light, np.float32)
    fill = np.array([0.6, 0.35, -0.7], np.float32)
    prog["u_mvp"].write(_mat(mvp))
    prog["u_light"].write(_mat(lightm))
    prog["u_eye"].value = tuple(float(x) for x in eye)
    prog["u_light_dir"].value = tuple(float(x) for x in L / np.linalg.norm(L))
    prog["u_fill_dir"].value = tuple(float(x) for x in fill / np.linalg.norm(fill))
    prog["u_ambient"].value = float(look.ambient)
    prog["u_fog_col"].value = tuple(float(x) for x in rgb(look.bg_bottom))
    prog["u_fog"].value = float(look.fog)
    prog["u_shadow"].value = float(look.shadow)
    prog["u_use_shadow"].value = use_shadow
    prog["u_glow_pass"].value = 0
    prog["u_smap"].value = 1

    def draw(arr):
        if arr is None or not len(arr):
            return
        buf = ctx.buffer(arr.astype(np.float32).tobytes())
        vao = ctx.vertex_array(prog, [(buf, "3f 3f 4f 2f", "in_pos", "in_norm", "in_col", "in_extra")])
        vao.render(moderngl.TRIANGLES)
        vao.release()
        buf.release()

    # floor first (it's transparent at its edge, so draw it without writing depth, then everything else)
    if look.floor_on:
        key = (look.floor, look.floor_edge, look.grid)
        if key not in _FLOOR:
            _FLOOR[key] = _floor_arrays(look)
        fbo.depth_mask = False
        draw(_FLOOR[key])
        fbo.depth_mask = True
    draw(np.concatenate([a for a, _ in opq]) if opq else None)

    # pictures on surfaces
    for corners, img, key, alpha in (quads or []):
        tex = _image_texture(key, img)
        c = np.asarray(corners, np.float32)
        data = np.array([list(c[0]) + [0, 1], list(c[1]) + [1, 1], list(c[2]) + [1, 0],
                         list(c[0]) + [0, 1], list(c[2]) + [1, 0], list(c[3]) + [0, 0]], np.float32)
        buf = ctx.buffer(data.tobytes())
        tprog = _RES["tex"]
        vao = ctx.vertex_array(tprog, [(buf, "3f 2f", "in_pos", "in_uv")])
        tex.use(location=2)
        tprog["u_tex"].value = 2
        tprog["u_mvp"].write(_mat(mvp))
        tprog["u_alpha"].value = float(alpha)
        vao.render(moderngl.TRIANGLES)
        vao.release()
        buf.release()

    # see-through things, far to near, without writing depth
    if trn:
        allt = np.concatenate([a for a, _ in trn]).reshape(-1, 3, 12)
        cen = allt[:, :, :3].mean(axis=1)
        dist = np.linalg.norm(cen - eye.astype(np.float32), axis=1)
        allt = allt[np.argsort(-dist)]
        fbo.depth_mask = False
        draw(allt.reshape(-1, 12))
        fbo.depth_mask = True

    ctx.copy_framebuffer(out, fbo)
    raw = out.read(components=3, alignment=1)
    img = Image.frombytes("RGB", (W, H), raw).transpose(Image.FLIP_TOP_BOTTOM)

    # ---- glow: emissive things bleed light softly
    if glow and any(a[:, 10].max() > 0.5 for a, _ in opq + trn):
        gW, gH = max(8, W // 4), max(8, H // 4)
        glow_fbo.use()
        ctx.viewport = (0, 0, gW, gH)
        glow_fbo.clear(0.0, 0.0, 0.0, 1.0, depth=1.0)
        ctx.enable(moderngl.DEPTH_TEST)
        ctx.disable(moderngl.BLEND)
        prog["u_glow_pass"].value = 1
        draw(np.concatenate([a for a, _ in opq + trn]))
        prog["u_glow_pass"].value = 0
        graw = glow_fbo.read(components=3, alignment=1)
        g = Image.frombytes("RGB", (gW, gH), graw).transpose(Image.FLIP_TOP_BOTTOM)
        g = g.filter(ImageFilter.GaussianBlur(max(1.5, gH / 70))).resize((W, H), Image.BILINEAR)
        a = np.asarray(img, np.float32) + np.asarray(g, np.float32) * 0.55
        img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
        ctx.viewport = (0, 0, W, H)
    return img


# ---------------------------------------------------------------- depth (for depth of field)
DEPTH_VS = """
#version 330
uniform mat4 u_mvp;
in vec3 in_pos;
out vec3 v_pos;
void main() { v_pos = in_pos; gl_Position = u_mvp * vec4(in_pos, 1.0); }
"""
DEPTH_FS = """
#version 330
uniform vec3 u_eye;
in vec3 v_pos;
out vec4 f_color;
void main() { f_color = vec4(length(v_pos - u_eye), 0.0, 0.0, 1.0); }
"""


def depth(meshes, cam, w, h):
    """(h, w) float32 distance from the camera to the nearest solid surface; 1e4 where there's nothing."""
    import moderngl
    ctx = context()
    res = _state()["res"]
    if "depth_prog" not in res:
        res["depth_prog"] = ctx.program(vertex_shader=DEPTH_VS, fragment_shader=DEPTH_FS)
    key = ("dfbo", w, h)
    if key not in res:
        for k in [k for k in res if isinstance(k, tuple) and k[0] == "dfbo"]:
            for obj in res[k]:
                obj.release()
            del res[k]
        tex = ctx.texture((w, h), 1, dtype="f4")
        dep = ctx.depth_renderbuffer((w, h))
        res[key] = (ctx.framebuffer(color_attachments=[tex], depth_attachment=dep), tex, dep)
    fbo = res[key][0]
    tris = [m.v[m.f].astype(np.float32).reshape(-1, 3) for m in meshes
            if m is not None and len(m.f) and m.alpha > 0.3]
    fbo.use()
    ctx.viewport = (0, 0, w, h)
    fbo.clear(1e4, 0.0, 0.0, 1.0, depth=1.0)
    if tris:
        r, u, f = cam.basis()
        eye = cam.eye.astype(np.float64)
        mvp = _perspective(cam, w, h) @ _view(eye, r.astype(np.float64), u.astype(np.float64), f.astype(np.float64))
        prog = res["depth_prog"]
        prog["u_mvp"].write(_mat(mvp))
        prog["u_eye"].value = tuple(float(x) for x in eye)
        ctx.enable(moderngl.DEPTH_TEST)
        ctx.disable(moderngl.BLEND)
        buf = ctx.buffer(np.concatenate(tris).tobytes())
        vao = ctx.vertex_array(prog, [(buf, "3f", "in_pos")])
        vao.render(moderngl.TRIANGLES)
        vao.release()
        buf.release()
    raw = fbo.read(components=1, dtype="f4", alignment=1)
    return np.frombuffer(raw, np.float32).reshape(h, w)[::-1].copy()
