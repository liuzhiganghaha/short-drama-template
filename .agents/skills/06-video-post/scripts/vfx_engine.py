"""Stylized VFX + optics engine. Pure numpy (+ OpenCV for drawing primitives).
Frames are HxWx3 uint8, BGR channel order (OpenCV convention).
Every warp is an inverse map: for each output pixel we compute where to sample the source.
Pixels sampled outside the source return black (no edge smearing)."""
import numpy as np

try:
    import cv2
except ImportError:  # optics part works without OpenCV
    cv2 = None


def hex2bgr(h):
    h = h.lstrip('#')
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return (b, g, r)

# ---------------------------------------------------------------- sampling
def remap_bilinear(img, mx, my):
    h, w = img.shape[:2]
    x0 = np.floor(mx).astype(np.int64); y0 = np.floor(my).astype(np.int64)
    fx = (mx - x0).astype(np.float32); fy = (my - y0).astype(np.float32)
    inside = (mx >= 0) & (mx <= w - 1) & (my >= 0) & (my <= h - 1)
    x0c = np.clip(x0, 0, w - 1); x1c = np.clip(x0 + 1, 0, w - 1)
    y0c = np.clip(y0, 0, h - 1); y1c = np.clip(y0 + 1, 0, h - 1)
    src = img.astype(np.float32)
    Ia, Ib, Ic, Id = src[y0c, x0c], src[y1c, x0c], src[y0c, x1c], src[y1c, x1c]
    if img.ndim == 3:
        fx, fy, inside = fx[..., None], fy[..., None], inside[..., None]
    out = Ia*(1-fx)*(1-fy) + Ib*(1-fx)*fy + Ic*fx*(1-fy) + Id*fx*fy
    return np.clip(out * inside, 0, 255).astype(np.uint8)


def _grid(f):
    h, w = f.shape[:2]; cx, cy = (w - 1) / 2, (h - 1) / 2; rmax = np.hypot(cx, cy)
    y, x = np.indices((h, w), dtype=np.float32)
    return (x - cx) / rmax, (y - cy) / rmax, rmax, cx, cy

# ---------------------------------------------------------------- optics
def brown_conrady(f, k1=-0.2, k2=0.0):
    """Radial lens distortion. k1<0 barrel (lines bow outward), k1>0 pincushion.
    Uses the first-order inverse s = 1 - k1 r^2 - k2 r^4 (accurate for |k1| <= ~0.3)."""
    dx, dy, rmax, cx, cy = _grid(f); r2 = dx*dx + dy*dy
    s = 1.0 - k1*r2 - k2*r2*r2
    return remap_bilinear(f, cx + dx*s*rmax, cy + dy*s*rmax)


def fisheye(f, fov_deg=150, strength=1.0):
    """Equidistant fisheye (r = f*theta) built from a rectilinear source.
    fov_deg is the diagonal field of view of the OUTPUT. The source frame is assumed to cover
    the same diagonal FOV clamped to 170 deg (a rectilinear lens cannot reach 180)."""
    dx, dy, rmax, cx, cy = _grid(f); r = np.sqrt(dx*dx + dy*dy)
    half = np.radians(min(fov_deg, 170.0) / 2)
    theta = r * half                                   # equidistant angle per output radius
    r_src = np.tan(theta) / np.tan(half)               # where that ray lands in the rectilinear source
    s = np.where(r > 1e-6, r_src / np.maximum(r, 1e-6), 1.0)
    s = 1 + (s - 1) * strength
    return remap_bilinear(f, cx + dx*s*rmax, cy + dy*s*rmax)


def shockwave(f, progress, center=(0.5, 0.5), thickness=0.12, disp=22):
    """Expanding refraction ring. progress 0..1; disp in px (positive pushes outward)."""
    h, w = f.shape[:2]; cx, cy = center[0]*w, center[1]*h
    y, x = np.indices((h, w), dtype=np.float32)
    dx, dy = x - cx, y - cy; r = np.sqrt(dx*dx + dy*dy) + 1e-6
    rmax = max(np.hypot(cx, cy), np.hypot(w - cx, h - cy))
    R = progress * rmax
    band = np.exp(-((r - R) / (thickness * rmax))**2)
    return remap_bilinear(f, x - dx/r*band*disp, y - dy/r*band*disp)


def _smooth_noise(h, w, scale, seed):
    """Value noise: coarse random grid, bilinearly upsampled (no blocky steps)."""
    gh, gw = int(h*scale) + 3, int(w*scale) + 3
    g = np.random.RandomState(seed).rand(gh, gw).astype(np.float32)
    y, x = np.indices((h, w), dtype=np.float32)
    return remap_bilinear((g*255).astype(np.uint8), x*scale, y*scale).astype(np.float32) / 255


def heat_haze(f, amp=8, scale=0.03, speed=1.0, t=0.0, seed=0, mask=None):
    """Hot-air shimmer. One fixed noise field scrolled upward over time (temporally coherent).
    mask: optional HxW float 0..1 to keep the shimmer local (recommended)."""
    h, w = f.shape[:2]
    big = _smooth_noise(h*2, w, scale, seed)            # taller field so it can scroll
    off = int(t * 60 * speed) % h
    n1 = big[off:off+h]; n2 = np.roll(big, h//3, axis=1)[off:off+h]
    if mask is None:
        mask = 1.0
    y, x = np.indices((h, w), dtype=np.float32)
    return remap_bilinear(f, x + (n1 - 0.5)*amp*mask, y + (n2 - 0.5)*amp*mask)


def ca_radial(f, ca=0.01):
    """Lateral chromatic aberration: red scaled out, blue scaled in; split is 0 at centre, max at edge."""
    dx, dy, rmax, cx, cy = _grid(f)
    b, g, r = f[..., 0], f[..., 1], f[..., 2]
    r2 = remap_bilinear(r, cx + dx/(1+ca)*rmax, cy + dy/(1+ca)*rmax)
    b2 = remap_bilinear(b, cx + dx/(1-ca)*rmax, cy + dy/(1-ca)*rmax)
    return np.stack([b2, g, r2], axis=-1)


def rolling_skew(f, skew_deg=6):
    """Rolling-shutter shear: each row is read later, so it is displaced along the pan."""
    h, w = f.shape[:2]; y, x = np.indices((h, w), dtype=np.float32)
    sh = np.tan(np.radians(skew_deg)) * (y - h/2)
    return remap_bilinear(f, x + sh, y)


def anamorphic_breath(f, breath=0.02):
    """Focus breathing during a rack: slight uniform scale about the centre (+ = magnify)."""
    dx, dy, rmax, cx, cy = _grid(f); s = 1.0 / (1.0 + breath)
    return remap_bilinear(f, cx + dx*s*rmax, cy + dy*s*rmax)


def streak_flare(f, threshold=230, length=0.35, color='#6FB6FF', gain=0.8):
    """Horizontal anamorphic streak from bright highlights."""
    lum = f.max(axis=2).astype(np.float32)
    hi = np.clip((lum - threshold) / max(1, 255 - threshold), 0, 1)
    k = max(3, int(f.shape[1]*length) | 1)
    kern = np.exp(-np.abs(np.linspace(-3, 3, k)))
    kern /= kern.sum()
    streak = np.apply_along_axis(lambda row: np.convolve(row, kern, mode='same'), 1, hi)
    col = np.array(hex2bgr(color), np.float32)
    return np.clip(f.astype(np.float32) + streak[..., None]*col*gain*4, 0, 255).astype(np.uint8)


def keystone(f, tl=(0, 0), tr=(0, 0), br=(0, 0), bl=(0, 0)):
    """Corner-pin homography. Offsets are fractions of width/height."""
    h, w = f.shape[:2]
    src = np.float64([[0, 0], [w, 0], [w, h], [0, h]])
    dst = np.float64([[tl[0]*w, tl[1]*h], [w+tr[0]*w, tr[1]*h], [w+br[0]*w, h+br[1]*h], [bl[0]*w, h+bl[1]*h]])
    A, B = [], []
    for (x, y), (u, v) in zip(src, dst):
        A.append([x, y, 1, 0, 0, 0, -u*x, -u*y]); B.append(u)
        A.append([0, 0, 0, x, y, 1, -v*x, -v*y]); B.append(v)
    H = np.append(np.linalg.solve(np.array(A), np.array(B)), 1).reshape(3, 3)
    Hi = np.linalg.inv(H)
    y, x = np.indices((h, w), dtype=np.float64)
    den = Hi[2, 0]*x + Hi[2, 1]*y + Hi[2, 2]
    return remap_bilinear(f, (Hi[0, 0]*x + Hi[0, 1]*y + Hi[0, 2])/den, (Hi[1, 0]*x + Hi[1, 1]*y + Hi[1, 2])/den)


def multiplane(layers, alphas, depths, cam_dx):
    """2.5D parallax. layers: list of HxWx3 (far -> near); alphas: list of HxW float 0..1.
    Screen shift = cam_dx / depth, so near layers move more."""
    out = np.zeros_like(layers[0], dtype=np.float32)
    for L, a, d in zip(layers, alphas, depths):
        h, w = L.shape[:2]; y, x = np.indices((h, w), dtype=np.float32)
        sh = cam_dx / d
        Ls = remap_bilinear(L, x - sh, y).astype(np.float32)
        As = remap_bilinear((np.asarray(a)*255).astype(np.uint8), x - sh, y).astype(np.float32)[..., None] / 255
        out = out*(1 - As) + Ls*As
    return out.astype(np.uint8)


def osc_shake_offset(A=14, zeta=0.35, wn=40, t=0.0):
    """Damped oscillator x(t)=A e^(-zeta wn t) sin(wd t). Returns px offset at time t (s)."""
    wd = wn*np.sqrt(1 - zeta*zeta)
    return A*np.exp(-zeta*wn*t)*np.sin(wd*t)


def osc_shake(f, A=14, zeta=0.35, wn=40, t=0.0, vec=(1, 0)):
    a = osc_shake_offset(A, zeta, wn, t)
    n = np.hypot(*vec) or 1.0
    h, w = f.shape[:2]; y, x = np.indices((h, w), dtype=np.float32)
    return remap_bilinear(f, x - vec[0]/n*a, y - vec[1]/n*a)


def coc_mm(do, df, f_mm=50, N=2.0):
    """Thin-lens circle of confusion on the sensor, in mm. do, df in metres."""
    fm = f_mm/1000
    return np.abs(do - df)*fm*fm/(N*do*(df - fm))*1000


def coc_blur(f, depth, focus, N=2.0, f_mm=50, px_per_mm=8, max_r=12):
    """Depth-of-field: box-blur radius proportional to CoC. depth: HxW metres."""
    rad = np.clip(np.rint(coc_mm(depth, focus, f_mm, N)*px_per_mm), 0, max_r).astype(int)
    out = f.copy(); src = f.astype(np.float32); h, w = f.shape[:2]
    for r in range(1, max_r + 1):
        m = rad == r
        if not m.any():
            continue
        k = 2*r + 1
        pad = np.pad(src, ((r + 1, r), (r + 1, r), (0, 0)), mode='edge')
        cs = pad.cumsum(0).cumsum(1)
        blur = (cs[k:, k:] - cs[:-k, k:] - cs[k:, :-k] + cs[:-k, :-k]) / (k*k)
        out[m] = blur[:h, :w][m].astype(np.uint8)
    return out


def shutter_ms(angle_deg, fps=24):
    return angle_deg/360/fps*1000


def blur_px(velocity_px_s, angle_deg, fps=24):
    return velocity_px_s*shutter_ms(angle_deg, fps)/1000

# ---------------------------------------------------------------- compositing helpers
def screen(a, b):
    a = a.astype(np.float32); b = b.astype(np.float32)
    return (255 - (255 - a)*(255 - b)/255).astype(np.uint8)


def over(base, layer, alpha):
    """Normal (opaque) blend. alpha HxW 0..1."""
    a = np.asarray(alpha, np.float32)[..., None]
    return (base.astype(np.float32)*(1 - a) + layer.astype(np.float32)*a).astype(np.uint8)


def glow(layer, sigma=8):
    return cv2.GaussianBlur(layer, (0, 0), sigma)


def glow_composite(f, layer, core_sigma=2, halo_sigma=10, halo_gain=0.8):
    """Additive look: sharp core + soft halo, screen-blended."""
    halo = np.clip(glow(layer, halo_sigma).astype(np.float32)*halo_gain, 0, 255).astype(np.uint8)
    return screen(screen(f, glow(layer, core_sigma)), halo)

# ---------------------------------------------------------------- effect primitives (need OpenCV)
def _pt(p):
    return (int(round(p[0])), int(round(p[1])))


def beam(f, p0, p1, core='#FFFFFF', color='#39FF6A', width=14, t=0.0, pulse=0.6):
    layer = np.zeros_like(f); wmod = width*(1 + 0.25*pulse*np.sin(t*30))
    cv2.line(layer, _pt(p0), _pt(p1), hex2bgr(color), max(1, int(wmod*1.6)), cv2.LINE_AA)
    cv2.line(layer, _pt(p0), _pt(p1), hex2bgr(core), max(1, int(wmod*0.45)), cv2.LINE_AA)
    return glow_composite(f, layer)


def ribbon_trail(f, path, color='#FF3FA4', width=16, fade=0.5, edge=None):
    """Tapered trail along a list of (x,y) points, oldest first."""
    layer = np.zeros_like(f); n = len(path)
    for i in range(1, n):
        k = i/(n - 1)
        wid = max(1, int(width*k))
        c = np.array(hex2bgr(color), np.float32)*((1 - fade) + fade*k)
        cv2.line(layer, _pt(path[i-1]), _pt(path[i]), tuple(int(v) for v in c), wid, cv2.LINE_AA)
        if edge:
            cv2.line(layer, _pt(path[i-1]), _pt(path[i]), hex2bgr(edge), max(1, wid//4), cv2.LINE_AA)
    return glow_composite(f, layer, halo_gain=0.5)


def particles(f, center, color='#FFD34D', count=120, spread=120, rise=10, size=2, t=0.0, seed=0):
    rs = np.random.RandomState(seed); layer = np.zeros_like(f)
    ang = rs.uniform(0, 2*np.pi, count); rad = rs.uniform(0, spread, count)
    life = (rs.uniform(0, 1, count) + t*0.5) % 1.0
    for a, r, l in zip(ang, rad, life):
        p = (center[0] + r*np.cos(a), center[1] + r*np.sin(a)*0.6 - rise*l*10)
        c = tuple(int(v*(1 - l)) for v in hex2bgr(color))
        cv2.circle(layer, _pt(p), size, c, -1, cv2.LINE_AA)
    return glow_composite(f, layer, halo_sigma=6)


def aura(f, mask, color='#8A3FFF', intensity=1.2, t=0.0, height=2.0, seed=0):
    """Flame-like aura around a subject mask (HxW 0..1): dilate, push upward with noise, glow."""
    h, w = mask.shape
    m = cv2.dilate((mask*255).astype(np.uint8), np.ones((15, 15), np.uint8))
    n = _smooth_noise(h*2, w, 0.05, seed)[int(t*80) % h:][:h]
    y, x = np.indices((h, w), dtype=np.float32)
    flame = remap_bilinear(m, x + (n - 0.5)*20, y + n*12*height).astype(np.float32)/255
    flame = np.clip(flame - mask*0.6, 0, 1)*intensity
    layer = (flame[..., None]*np.array(hex2bgr(color), np.float32)).clip(0, 255).astype(np.uint8)
    return glow_composite(f, layer)


def magic_circle(f, center, color='#FFD34D', t=0.0, rings=3, radius=140, spin=0.4):
    layer = np.zeros_like(f); c = hex2bgr(color)
    for i in range(rings):
        cv2.circle(layer, _pt(center), int(radius*(0.4 + 0.6*i/max(1, rings - 1))), c, 2, cv2.LINE_AA)
    for a in np.linspace(0, 2*np.pi, 24, endpoint=False):
        ang = a + t*spin
        p1 = (center[0] + radius*0.9*np.cos(ang), center[1] + radius*0.9*np.sin(ang))
        p2 = (center[0] + radius*np.cos(ang), center[1] + radius*np.sin(ang))
        cv2.line(layer, _pt(p1), _pt(p2), c, 2, cv2.LINE_AA)
    return glow_composite(f, layer, halo_sigma=4)


def barrier_hex(f, center, color='#FFFFFF', radius=120, shatter=0.0, seed=0):
    """Hex lattice; shatter 0..1 pushes cells radially outward and fades them."""
    layer = np.zeros_like(f); s = radius/4; c = np.array(hex2bgr(color), np.float32)
    rs = np.random.RandomState(seed)
    for gy in range(-5, 6):
        for gx in range(-5, 6):
            cx = center[0] + gx*s*1.5
            cy = center[1] + gy*s*np.sqrt(3) + (gx % 2)*s*np.sqrt(3)/2
            d = np.hypot(cx - center[0], cy - center[1])
            if d > radius:
                continue
            push = shatter*(40 + 80*rs.rand())
            ux, uy = ((cx - center[0])/d, (cy - center[1])/d) if d > 0 else (0, 0)
            cx += ux*push; cy += uy*push
            pts = np.array([_pt((cx + s*np.cos(a), cy + s*np.sin(a))) for a in np.linspace(0, 2*np.pi, 7)], np.int32)
            cv2.polylines(layer, [pts], True, tuple(int(v) for v in c*(1 - shatter)), 1, cv2.LINE_AA)
    return glow_composite(f, layer, halo_sigma=3)


def orbs(f, center, color='#0A0A0A', rim='#3C3C3C', t=0.0, n=6, radius=90, orb_r=14):
    """Matte orbs: opaque NORMAL blend (an additive blend would make dark orbs invisible)."""
    layer = f.copy(); alpha = np.zeros(f.shape[:2], np.float32)
    for i in range(n):
        ang = t*0.8 + i*2*np.pi/n
        p = _pt((center[0] + radius*np.cos(ang), center[1] + radius*0.4*np.sin(ang)))
        cv2.circle(layer, p, orb_r, hex2bgr(color), -1, cv2.LINE_AA)
        cv2.circle(layer, p, orb_r, hex2bgr(rim), 1, cv2.LINE_AA)
        cv2.circle(alpha, p, orb_r + 1, 1.0, -1, cv2.LINE_AA)
    return over(f, layer, alpha)


def meteor(f, pos, size, body='#5A5046', rim='#FF7A1A'):
    layer = np.zeros_like(f)
    cv2.circle(layer, _pt(pos), size, hex2bgr(body), -1, cv2.LINE_AA)
    out = over(f, layer, (layer.max(axis=2) > 0).astype(np.float32))
    ring = np.zeros_like(f); cv2.circle(ring, _pt(pos), size, hex2bgr(rim), 3, cv2.LINE_AA)
    return glow_composite(out, ring, halo_sigma=6)


def speedlines(f, center, color='#FFFFFF', density=60, length=0.5, t=0.0):
    H, W = f.shape[:2]; layer = np.zeros_like(f); rs = np.random.RandomState(int(t*3))
    for _ in range(density):
        ang = rs.uniform(0, 2*np.pi); r0 = rs.uniform(0.3, 0.5)*max(H, W)
        r1 = r0 + length*max(H, W)*rs.uniform(0.3, 1)
        p0 = (center[0] + r0*np.cos(ang), center[1] + r0*np.sin(ang))
        p1 = (center[0] + r1*np.cos(ang), center[1] + r1*np.sin(ang))
        cv2.line(layer, _pt(p0), _pt(p1), hex2bgr(color), int(rs.randint(1, 3)), cv2.LINE_AA)
    return screen(f, layer)


def note_beads(f, path, color='#FF3FA4', spacing=20, size=4):
    layer = np.zeros_like(f)
    for i in range(0, len(path), spacing):
        cv2.circle(layer, _pt(path[i]), size, hex2bgr(color), -1, cv2.LINE_AA)
    return glow_composite(f, layer, halo_sigma=4)


def posterize_impact(f, c1='#000000', c2='#FFFFFF', threshold=128):
    """Two-colour impact frame."""
    lum = f.mean(axis=2)
    out = np.empty_like(f); out[lum < threshold] = hex2bgr(c1); out[lum >= threshold] = hex2bgr(c2)
    return out


def grain(f, amount=6, seed=0):
    n = np.random.RandomState(seed).normal(0, amount, f.shape[:2]).astype(np.float32)[..., None]
    return np.clip(f.astype(np.float32) + n, 0, 255).astype(np.uint8)
