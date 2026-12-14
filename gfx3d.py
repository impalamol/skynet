"""gfx3d.py - a small low-poly toon 3D renderer for Skynet's village.

GPU rendering with moderngl in an off-screen context; every frame is read back into a pygame Surface,
so the rest of Skynet (pygame) stays exactly as it is.

- flat-shaded low-poly primitives (cube, cylinder, cone, ico sphere, smooth sphere, roof prism, disc)
  drawn with instancing: one draw call per primitive type
- toon lighting (two soft bands), sun shadows (shadow map with PCF), sky/ground ambient, rim light, fog
- night: windows and lamps glow, up to 12 warm point lights
- sky: gradient, real sun and moon discs (moon phase), stars, drifting toon clouds
- animated pond water with fresnel and sun glints

Needs: pip install moderngl   (numpy is already installed with OpenCV)
"""
import math

import numpy as np
import pygame

try:
    import moderngl
except Exception:                       # Skynet falls back to the 2D world
    moderngl = None


# ---------------------------------------------------------------- matrix helpers (row-major, column vectors)
def T(x, y, z):
    m = np.identity(4, "f4")
    m[0, 3], m[1, 3], m[2, 3] = x, y, z
    return m


def S(x, y=None, z=None):
    y = x if y is None else y
    z = x if z is None else z
    return np.diag(np.array([x, y, z, 1.0], "f4"))


def Rx(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0, 0], [0, c, -s, 0], [0, s, c, 0], [0, 0, 0, 1]], "f4")


def Ry(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s, 0], [0, 1, 0, 0], [-s, 0, c, 0], [0, 0, 0, 1]], "f4")


def Rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0, 0], [s, c, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], "f4")


def perspective(fovy, aspect, near, far):
    f = 1.0 / math.tan(fovy / 2)
    return np.array([[f / aspect, 0, 0, 0], [0, f, 0, 0],
                     [0, 0, (far + near) / (near - far), 2 * far * near / (near - far)], [0, 0, -1, 0]], "f4")


def ortho(l, r, b, t, n, f):
    return np.array([[2 / (r - l), 0, 0, -(r + l) / (r - l)], [0, 2 / (t - b), 0, -(t + b) / (t - b)],
                     [0, 0, -2 / (f - n), -(f + n) / (f - n)], [0, 0, 0, 1]], "f4")


def look_at(eye, target, up=(0, 1, 0)):
    eye, target, up = (np.array(v, "f4") for v in (eye, target, up))
    f = target - eye
    f /= np.linalg.norm(f)
    s = np.cross(f, up)
    s /= max(1e-6, np.linalg.norm(s))
    u = np.cross(s, f)
    m = np.identity(4, "f4")
    m[0, :3], m[1, :3], m[2, :3] = s, u, -f
    m[0, 3], m[1, 3], m[2, 3] = -s.dot(eye), -u.dot(eye), f.dot(eye)
    return m


def gl(m):
    """Row-major numpy matrix -> column-major bytes for GLSL."""
    return np.ascontiguousarray(m.T, "f4").tobytes()


# ---------------------------------------------------------------- low-poly meshes: (pos, normal, colour) per vertex
def _flat(tris, col=(1, 1, 1)):
    out = []
    for a, b, c in tris:
        a, b, c = np.array(a, "f4"), np.array(b, "f4"), np.array(c, "f4")
        n = np.cross(b - a, c - a)
        ln = np.linalg.norm(n)
        n = n / ln if ln > 1e-9 else np.array([0, 1, 0], "f4")
        for p in (a, b, c):
            out.append([*p, *n, *col])
    return np.array(out, "f4")


def mesh_cube():
    v = [(-.5, -.5, -.5), (.5, -.5, -.5), (.5, .5, -.5), (-.5, .5, -.5), (-.5, -.5, .5), (.5, -.5, .5), (.5, .5, .5), (-.5, .5, .5)]
    q = [(4, 5, 6, 7), (1, 0, 3, 2), (0, 4, 7, 3), (5, 1, 2, 6), (7, 6, 2, 3), (0, 1, 5, 4)]
    tris = []
    for a, b, c, d in q:
        tris += [(v[a], v[b], v[c]), (v[a], v[c], v[d])]
    return _flat(tris)


def mesh_cylinder(n=8):
    tris = []
    for i in range(n):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        p0, p1 = (.5 * math.cos(a0), .5 * math.sin(a0)), (.5 * math.cos(a1), .5 * math.sin(a1))
        b0, b1 = (p0[0], 0, p0[1]), (p1[0], 0, p1[1])
        t0, t1 = (p0[0], 1, p0[1]), (p1[0], 1, p1[1])
        tris += [(b0, t1, b1), (b0, t0, t1), ((0, 1, 0), t1, t0), ((0, 0, 0), b0, b1)]
    return _flat(tris)


def mesh_cone(n=8):
    tris = []
    for i in range(n):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        b0 = (.5 * math.cos(a0), 0, .5 * math.sin(a0))
        b1 = (.5 * math.cos(a1), 0, .5 * math.sin(a1))
        tris += [(b0, (0, 1, 0), b1), ((0, 0, 0), b0, b1)]
    return _flat(tris)


def mesh_ico(sub=1):
    t = (1 + 5 ** .5) / 2
    v = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
         (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    v = [np.array(p, "f4") / np.linalg.norm(p) for p in v]
    f = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6),
         (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10),
         (8, 6, 7), (9, 8, 1)]
    tris = [(v[a], v[b], v[c]) for a, b, c in f]
    for _ in range(sub):
        nt = []
        for a, b, c in tris:
            ab, bc, ca = [(x + y) / np.linalg.norm(x + y) for x, y in ((a, b), (b, c), (c, a))]
            nt += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        tris = nt
    return _flat([(a * .5, b * .5, c * .5) for a, b, c in tris])


def mesh_sphere(seg=14, rings=9):
    """Smooth-shaded sphere (heads)."""
    out = []

    def p(i, j):
        th, ph = 2 * math.pi * i / seg, math.pi * j / rings
        n = (math.sin(ph) * math.cos(th), math.cos(ph), math.sin(ph) * math.sin(th))
        return [n[0] * .5, n[1] * .5, n[2] * .5, *n, 1, 1, 1]
    for j in range(rings):
        for i in range(seg):
            a, b, c, d = p(i, j), p(i + 1, j), p(i + 1, j + 1), p(i, j + 1)
            out += [a, c, b, a, d, c]
    return np.array(out, "f4")


def mesh_prism():
    """Roof: ridge along x, y 0..1, z -0.5..0.5."""
    a, b, c = (-.5, 0, -.5), (-.5, 0, .5), (-.5, 1, 0)
    d, e, f = (.5, 0, -.5), (.5, 0, .5), (.5, 1, 0)
    tris = [(a, c, b), (d, e, f), (a, d, f), (a, f, c), (b, c, f), (b, f, e), (a, b, e), (a, e, d)]
    return _flat(tris)


def mesh_disc(n=16):
    tris = []
    for i in range(n):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        tris.append(((0, 0, 0), (.5 * math.cos(a1), 0, .5 * math.sin(a1)), (.5 * math.cos(a0), 0, .5 * math.sin(a0))))
    return _flat(tris)


MESHES = {"cube": mesh_cube, "cyl": mesh_cylinder, "cone": mesh_cone, "ico": mesh_ico, "sphere": mesh_sphere,
          "prism": mesh_prism, "disc": mesh_disc}

# ---------------------------------------------------------------- shaders
VS = """
#version 330
uniform mat4 vp; uniform mat4 light_vp;
in vec3 in_pos; in vec3 in_norm; in vec3 in_col;
in mat4 i_model; in vec4 i_color;
out vec3 v_pos; out vec3 v_norm; out vec3 v_col; out float v_emit; out vec4 v_lpos;
void main(){
  vec4 w = i_model * vec4(in_pos, 1.0);
  v_pos = w.xyz;
  v_norm = normalize(transpose(inverse(mat3(i_model))) * in_norm);
  v_col = in_col * i_color.rgb; v_emit = i_color.a; v_lpos = light_vp * w;
  gl_Position = vp * w;
}"""

FS = """
#version 330
uniform vec3 sun_dir; uniform vec3 sun_col; uniform vec3 amb_sky; uniform vec3 amb_ground;
uniform vec3 fog_col; uniform vec2 fog; uniform vec3 cam; uniform float night;
uniform sampler2DShadow shadow; uniform float shadow_on;
uniform int n_lights; uniform vec3 l_pos[16]; uniform vec3 l_col[16];
in vec3 v_pos; in vec3 v_norm; in vec3 v_col; in float v_emit; in vec4 v_lpos;
out vec4 f_color;
float sh(){
  vec3 p = v_lpos.xyz / v_lpos.w * 0.5 + 0.5;
  if (p.x < 0.0 || p.x > 1.0 || p.y < 0.0 || p.y > 1.0 || p.z > 1.0) return 1.0;
  vec2 ts = 1.0 / vec2(textureSize(shadow, 0));
  float s = 0.0;
  for (int x = -1; x <= 1; x++) for (int y = -1; y <= 1; y++)
    s += texture(shadow, vec3(p.xy + vec2(x, y) * ts * 1.3, p.z - 0.0018));
  return s / 9.0;
}
void main(){
  float dist = length(cam - v_pos);
  float fd = clamp((dist - fog.x) / (fog.y - fog.x), 0.0, 1.0);
  if (v_emit > 0.5 && v_emit < 1.5) {                   // always glowing (eyes, fire)
    f_color = vec4(mix(v_col * 1.25, fog_col, fd * 0.6), 1.0); return;
  }
  vec3 n = normalize(v_norm); if (dot(n, cam - v_pos) < 0.0) n = -n;
  float d = max(dot(n, sun_dir), 0.0);
  float s = shadow_on > 0.5 ? sh() : 1.0;
  float lit = d * s;
  float band = smoothstep(0.02, 0.10, lit) * 0.6 + smoothstep(0.40, 0.52, lit) * 0.4;
  vec3 amb = mix(amb_ground, amb_sky, n.y * 0.5 + 0.5);
  vec3 base = v_col;
  if (v_emit > 1.5 && v_emit < 2.5) base = vec3(0.30, 0.42, 0.52);   // window glass by day
  vec3 c = base * (amb + sun_col * band);
  for (int i = 0; i < 16; i++) {
    if (i >= n_lights) break;
    vec3 L = l_pos[i] - v_pos; float dl = length(L);
    float a = (max(dot(n, L / dl), 0.0) * 0.8 + 0.2) / (1.0 + dl * dl * 0.22);
    c += base * l_col[i] * a;
  }
  vec3 V = normalize(cam - v_pos);
  float rim = pow(1.0 - max(dot(n, V), 0.0), 3.0);
  c += rim * 0.10 * amb_sky;
  if (v_emit > 1.5 && v_emit < 2.5) c = mix(c, vec3(1.0, 0.78, 0.40) * 1.35, night);   // lit windows
  if (v_emit > 2.5) c = mix(c, v_col * 1.6, night);                                     // lamps
  f_color = vec4(mix(c, fog_col, fd), 1.0);
}"""

DEPTH_VS = """
#version 330
uniform mat4 light_vp; in vec3 in_pos; in mat4 i_model;
void main(){ gl_Position = light_vp * i_model * vec4(in_pos, 1.0); }"""
DEPTH_FS = """
#version 330
void main(){}"""

SKY_VS = """
#version 330
in vec2 in_xy; out vec2 v_xy;
void main(){ v_xy = in_xy; gl_Position = vec4(in_xy, 0.9999, 1.0); }"""
SKY_FS = """
#version 330
uniform mat4 inv_vp; uniform vec3 sun_dir; uniform vec3 moon_dir; uniform vec3 zenith; uniform vec3 horizon;
uniform vec3 sun_disc; uniform float stars; uniform float t; uniform float phase; uniform float moon_on;
uniform float clouds; uniform vec3 cloud_col;
in vec2 v_xy; out vec4 f_color;
float hash(vec3 p){ p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float noise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  float a = hash(vec3(i, 1.0)), b = hash(vec3(i + vec2(1, 0), 1.0)), c = hash(vec3(i + vec2(0, 1), 1.0)), d = hash(vec3(i + vec2(1, 1), 1.0));
  return mix(mix(a, b, f.x), mix(c, d, f.x), f.y); }
void main(){
  vec4 a = inv_vp * vec4(v_xy, -1.0, 1.0); vec4 b = inv_vp * vec4(v_xy, 1.0, 1.0);
  vec3 dir = normalize(b.xyz / b.w - a.xyz / a.w);
  float h = clamp(dir.y, -0.2, 1.0);
  vec3 c = mix(horizon, zenith, pow(max(h, 0.0), 0.55));
  float sd = dot(dir, sun_dir);
  c += sun_disc * (smoothstep(0.9990, 0.9994, sd) * 3.0 + pow(max(sd, 0.0), 60.0) * 0.35 + pow(max(sd, 0.0), 6.0) * 0.08);
  if (stars > 0.01 && dir.y > 0.0) {
    vec3 q = floor(dir * 260.0);
    float st = step(0.996, hash(q)) * (0.6 + 0.4 * sin(t * 2.0 + hash(q + 3.0) * 30.0));
    c += vec3(st) * stars;
  }
  if (moon_on > 0.01) {
    float md = dot(dir, moon_dir);
    float disc = smoothstep(0.99955, 0.99965, md);
    vec3 side = normalize(cross(moon_dir, vec3(0, 1, 0)));
    float lit = dot(normalize(dir - moon_dir * md), side) * (phase < 0.5 ? 1.0 : -1.0);
    float illum = 1.0 - abs(phase - 0.5) * 2.0;
    float show = step(1.0 - illum * 2.0, lit * 1.0 + 0.0);
    c = mix(c, vec3(0.93, 0.93, 0.86), disc * mix(0.12, 1.0, show) * moon_on);
    c += vec3(0.5, 0.55, 0.7) * pow(max(md, 0.0), 300.0) * 0.25 * moon_on;
  }
  if (clouds > 0.01 && dir.y > 0.02) {
    vec2 uv = dir.xz / (dir.y + 0.12) * 1.6 + vec2(t * 0.012, t * 0.004);
    float n = noise(uv) * 0.6 + noise(uv * 2.3) * 0.3 + noise(uv * 5.1) * 0.1;
    float m = smoothstep(0.62 - clouds * 0.25, 0.68 - clouds * 0.25, n) * smoothstep(0.02, 0.18, dir.y);
    c = mix(c, cloud_col, m * 0.92);
  }
  f_color = vec4(c, 1.0);
}"""

WATER_VS = """
#version 330
uniform mat4 vp; uniform float t; uniform vec3 origin; uniform float scale;
in vec2 in_xz; out vec3 v_pos; out vec3 v_norm;
void main(){
  vec2 p = origin.xz + in_xz * scale;
  float y = origin.y + 0.05 * sin(p.x * 1.4 + t * 1.6) + 0.04 * sin(p.y * 1.9 + t * 1.2);
  float dx = 0.07 * cos(p.x * 1.4 + t * 1.6), dz = 0.076 * cos(p.y * 1.9 + t * 1.2);
  v_norm = normalize(vec3(-dx, 1.0, -dz)); v_pos = vec3(p.x, y, p.y);
  gl_Position = vp * vec4(v_pos, 1.0);
}"""
WATER_FS = """
#version 330
uniform vec3 cam; uniform vec3 sun_dir; uniform vec3 sun_col; uniform vec3 amb_sky; uniform vec3 fog_col; uniform vec2 fog;
uniform vec3 deep; uniform vec3 shallow; uniform vec3 center; uniform float radius;
in vec3 v_pos; in vec3 v_norm; out vec4 f_color;
void main(){
  vec3 V = normalize(cam - v_pos); vec3 n = normalize(v_norm);
  float fres = pow(1.0 - max(dot(n, V), 0.0), 3.0);
  float r = length(v_pos.xz - center.xz) / radius;
  if (r > 1.0) discard;
  vec3 c = mix(deep, shallow, smoothstep(0.55, 1.0, r));
  c = c * (0.55 + 0.45 * max(dot(n, sun_dir), 0.0) * length(sun_col)) + amb_sky * fres * 0.5;
  vec3 H = normalize(sun_dir + V);
  c += sun_col * pow(max(dot(n, H), 0.0), 90.0) * 1.2;
  c = mix(c, vec3(0.92, 0.96, 1.0), smoothstep(0.93, 0.99, r) * 0.6);
  float fd = clamp((length(cam - v_pos) - fog.x) / (fog.y - fog.x), 0.0, 1.0);
  f_color = vec4(mix(c, fog_col, fd), 0.86);
}"""


class Renderer:
    """Off-screen toon renderer. Raises if moderngl / OpenGL 3.3 is not available."""

    MAX_LIGHTS = 16

    def __init__(self):
        if moderngl is None:
            raise RuntimeError("moderngl is not installed (pip install moderngl)")
        try:
            self.ctx = moderngl.create_standalone_context()
        except Exception:                    # Linux without a display: EGL
            self.ctx = moderngl.create_standalone_context(backend="egl")
        ctx = self.ctx
        self.prog = ctx.program(vertex_shader=VS, fragment_shader=FS)
        self.dprog = ctx.program(vertex_shader=DEPTH_VS, fragment_shader=DEPTH_FS)
        self.sprog = ctx.program(vertex_shader=SKY_VS, fragment_shader=SKY_FS)
        self.wprog = ctx.program(vertex_shader=WATER_VS, fragment_shader=WATER_FS)
        self.vbo = {k: ctx.buffer(f().tobytes()) for k, f in MESHES.items()}
        self.nverts = {k: len(f()) for k, f in MESHES.items()}
        self.static = {}                  # group -> {mesh: (buffer, count)}
        self.dyn_buf = {k: ctx.buffer(reserve=80 * 1024, dynamic=True) for k in MESHES}
        self.extra = []
        self.vaos = {}
        sky = np.array([-1, -1, 3, -1, -1, 3], "f4")
        self.sky_vao = ctx.vertex_array(self.sprog, [(ctx.buffer(sky.tobytes()), "2f", "in_xy")])
        n = 48
        g = []
        for i in range(n):
            for j in range(n):
                a, b = (i / n) * 2 - 1, (j / n) * 2 - 1
                a2, b2 = ((i + 1) / n) * 2 - 1, ((j + 1) / n) * 2 - 1
                g += [a, b, a2, b, a2, b2, a, b, a2, b2, a, b2]
        self.water_vao = ctx.vertex_array(self.wprog, [(ctx.buffer(np.array(g, "f4").tobytes()), "2f", "in_xz")])
        self.water_n = len(g) // 2
        self.shadow_size = 2048
        self.shadow_tex = ctx.depth_texture((self.shadow_size, self.shadow_size))
        self.shadow_tex.compare_func = "<="
        self.shadow_tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.shadow_fbo = ctx.framebuffer(depth_attachment=self.shadow_tex)
        self.size = None
        self.samples = min(4, getattr(ctx, "max_samples", 0) or 0)
        self.vp = np.identity(4, "f4")
        self.view_size = (1, 1)

    # -------- instance data
    @staticmethod
    def pack(items):
        """items: list of (matrix4x4, (r, g, b, emit)) -> bytes."""
        if not items:
            return b""
        arr = np.empty((len(items), 20), "f4")
        for i, (m, c) in enumerate(items):
            arr[i, :16] = m.T.reshape(16)
            arr[i, 16:] = c
        return arr.tobytes()

    def add_mesh(self, name, verts):
        """A custom mesh (e.g. the terrain with vertex colours), drawn like any primitive."""
        self.vbo[name] = self.ctx.buffer(np.ascontiguousarray(verts, "f4").tobytes())
        self.nverts[name] = len(verts)
        self.dyn_buf[name] = self.ctx.buffer(reserve=1024, dynamic=True)
        self.vaos = {}

    def set_static(self, by_mesh, group="world"):
        g = {}
        for k in self.vbo:
            items = by_mesh.get(k, [])
            if items:
                g[k] = (self.ctx.buffer(self.pack(items)), len(items))
        self.static[group] = g
        self.vaos = {}

    def _vao(self, prog, kind, buf, key):
        k = (key, kind, id(buf), id(prog))
        if k not in self.vaos:
            if prog is self.dprog:
                fmt = [(self.vbo[kind], "3f 24x", "in_pos"), (buf, "16f 16x/i", "i_model")]
            else:
                fmt = [(self.vbo[kind], "3f 3f 3f", "in_pos", "in_norm", "in_col"), (buf, "16f 4f/i", "i_model", "i_color")]
            self.vaos[k] = self.ctx.vertex_array(prog, fmt)
        return self.vaos[k]

    def _targets(self, w, h):
        if self.size == (w, h):
            return
        self.size = (w, h)
        ctx = self.ctx
        try:
            if self.samples:
                self.ms_fbo = ctx.framebuffer(color_attachments=[ctx.renderbuffer((w, h), samples=self.samples)],
                                              depth_attachment=ctx.depth_renderbuffer((w, h), samples=self.samples))
            else:
                raise RuntimeError
        except Exception:
            self.samples = 0
            self.ms_fbo = None
        self.out_fbo = ctx.framebuffer(color_attachments=[ctx.renderbuffer((w, h))],
                                       depth_attachment=ctx.depth_renderbuffer((w, h)))

    @staticmethod
    def _set(prog, name, value):
        try:
            u = prog[name]
        except KeyError:
            return
        if isinstance(value, (bytes, bytearray)):
            u.write(value)
        else:
            u.value = value

    # -------- one frame
    def render(self, w, h, cam, light, dynamic, water=None, t=0.0, groups=None):
        """cam: dict eye, target, fov. light: dict of lighting values. dynamic: {mesh: [(m, col)]}.
        Returns a pygame Surface (w x h)."""
        ctx = self.ctx
        self._targets(w, h)
        V = look_at(cam["eye"], cam["target"])
        P = perspective(math.radians(cam.get("fov", 45)), w / h, 0.3, 220.0)
        self.vp = P @ V
        self.view_size = (w, h)
        # dynamic instance buffers
        dyn_n = {}
        for k in self.vbo:
            items = dynamic.get(k, [])
            dyn_n[k] = len(items)
            if items:
                data = self.pack(items)
                if len(data) > self.dyn_buf[k].size:
                    self.dyn_buf[k] = ctx.buffer(reserve=len(data) * 2, dynamic=True)
                    self.vaos = {kk: v for kk, v in self.vaos.items() if kk[0] != "dyn"}
                self.dyn_buf[k].write(data)
        # shadow pass (sun or moon), centred on the camera target
        sd = np.array(light["sun_dir"], "f4")
        tgt = np.array(cam["target"], "f4")
        L = look_at(tgt + sd * 60.0, tgt, (0, 1, 0) if abs(sd[1]) < 0.98 else (0, 0, 1))
        R = 34.0
        LVP = ortho(-R, R, -R, R, 1.0, 140.0) @ L
        shadow_on = light.get("shadow", 1.0)
        if shadow_on > 0:
            self.shadow_fbo.use()
            self.shadow_fbo.clear(depth=1.0)
            ctx.enable(moderngl.DEPTH_TEST)
            self._set(self.dprog, "light_vp", gl(LVP))
            for g in groups or list(self.static):
                for k, (buf, cnt) in self.static.get(g, {}).items():
                    self._vao(self.dprog, k, buf, "st").render(moderngl.TRIANGLES, instances=cnt)
            for k in self.vbo:
                if dyn_n[k]:
                    self._vao(self.dprog, k, self.dyn_buf[k], "dyn").render(moderngl.TRIANGLES, instances=dyn_n[k])
        target = self.ms_fbo or self.out_fbo
        target.use()
        ctx.viewport = (0, 0, w, h)
        fog = light["fog_col"]
        target.clear(*fog, 1.0)
        # sky
        ctx.disable(moderngl.DEPTH_TEST)
        sp = self.sprog
        self._set(sp, "inv_vp", gl(np.linalg.inv(self.vp)))
        for name in ("sun_dir", "moon_dir", "zenith", "horizon", "sun_disc", "cloud_col"):
            self._set(sp, name, tuple(float(x) for x in light[name]))
        for name in ("stars", "phase", "moon_on", "clouds"):
            self._set(sp, name, float(light[name]))
        self._set(sp, "t", float(t))
        self.sky_vao.render(moderngl.TRIANGLES)
        # world
        ctx.enable(moderngl.DEPTH_TEST)
        p = self.prog
        self._set(p, "vp", gl(self.vp))
        self._set(p, "light_vp", gl(LVP))
        for name in ("sun_dir", "sun_col", "amb_sky", "amb_ground", "fog_col"):
            self._set(p, name, tuple(float(x) for x in light[name]))
        self._set(p, "fog", tuple(light["fog"]))
        self._set(p, "cam", tuple(float(x) for x in cam["eye"]))
        self._set(p, "night", float(light["night"]))
        self._set(p, "shadow_on", float(shadow_on))
        lights = light.get("points", [])[: self.MAX_LIGHTS]
        lp = [tuple(map(float, l[0])) for l in lights] + [(0.0, -99.0, 0.0)] * (self.MAX_LIGHTS - len(lights))
        lc = [tuple(map(float, l[1])) for l in lights] + [(0.0, 0.0, 0.0)] * (self.MAX_LIGHTS - len(lights))
        self._set(p, "n_lights", len(lights))
        self._set(p, "l_pos", lp)
        self._set(p, "l_col", lc)
        self._set(p, "shadow", 0)
        self.shadow_tex.use(location=0)
        for g in groups or list(self.static):
            for k, (buf, cnt) in self.static.get(g, {}).items():
                self._vao(p, k, buf, "st").render(moderngl.TRIANGLES, instances=cnt)
        for k in self.vbo:
            if dyn_n[k]:
                self._vao(p, k, self.dyn_buf[k], "dyn").render(moderngl.TRIANGLES, instances=dyn_n[k])
        # water
        if water:
            ctx.enable(moderngl.BLEND)
            ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
            wp = self.wprog
            self._set(wp, "vp", gl(self.vp))
            self._set(wp, "t", float(t))
            self._set(wp, "origin", tuple(map(float, water["center"])))
            self._set(wp, "center", tuple(map(float, water["center"])))
            self._set(wp, "scale", float(water["radius"]))
            self._set(wp, "radius", float(water["radius"]))
            for name in ("sun_dir", "sun_col", "amb_sky", "fog_col"):
                self._set(wp, name, tuple(float(x) for x in light[name]))
            self._set(wp, "fog", tuple(light["fog"]))
            self._set(wp, "cam", tuple(float(x) for x in cam["eye"]))
            self._set(wp, "deep", tuple(water["deep"]))
            self._set(wp, "shallow", tuple(water["shallow"]))
            self.water_vao.render(moderngl.TRIANGLES)
            ctx.disable(moderngl.BLEND)
        if self.ms_fbo is not None:
            ctx.copy_framebuffer(self.out_fbo, self.ms_fbo)
        data = self.out_fbo.read(components=3)
        surf = pygame.image.frombuffer(data, (w, h), "RGB")
        return pygame.transform.flip(surf, False, True)

    # -------- screen <-> world
    def project(self, p):
        """World point -> (x, y) in the last rendered frame's pixels, or None if behind the camera."""
        v = self.vp @ np.array([p[0], p[1], p[2], 1.0], "f4")
        if v[3] <= 0.01:
            return None
        x, y = v[0] / v[3], v[1] / v[3]
        w, h = self.view_size
        return (float((x * 0.5 + 0.5) * w), float((1 - (y * 0.5 + 0.5)) * h), float(v[3]))

    def ground_hit(self, fx, fy, y0=0.0):
        """Fractions of the frame -> point where the view ray meets the plane y = y0."""
        inv = np.linalg.inv(self.vp)
        nx, ny = fx * 2 - 1, 1 - fy * 2
        a = inv @ np.array([nx, ny, -1, 1], "f4")
        b = inv @ np.array([nx, ny, 1, 1], "f4")
        a, b = a[:3] / a[3], b[:3] / b[3]
        d = b - a
        if abs(d[1]) < 1e-6:
            return None
        k = (y0 - a[1]) / d[1]
        if k < 0:
            return None
        return a + d * k
