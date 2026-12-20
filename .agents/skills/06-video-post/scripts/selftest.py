"""Run: python selftest.py  -> prints PASS/FAIL per check, exit code 1 on any failure."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import vfx_engine as E

results = []
def check(name, cond, info=''):
    results.append(bool(cond)); print(('PASS ' if cond else 'FAIL ') + name + (f'  [{info}]' if info else ''))

# --- math
f1, d1, f2, d2, H = 100, 6.0, 25, 1.5, 1.0
check('dolly zoom: subject size constant', abs(f1*H/d1 - f2*H/d2) < 1e-9)
check('dolly zoom: background magnification = d2/d1', abs(f2/f1 - d2/d1) < 1e-9, f'{f2/f1}')
check('foreshortening depends on distance only', abs((0.5+3)/0.5 - 7.0) < 1e-9 and abs((6+3)/6 - 1.5) < 1e-9)
check('CoC = 0 at focus', E.coc_mm(2.0, 2.0) == 0)
c = E.coc_mm(1.0, 2.0, 50, 2.0); check('CoC 50mm f/2, focus 2m, subject 1m = 0.641mm', abs(c - 0.641) < 0.001, f'{c:.3f}')
env = [14*np.exp(-0.35*40*t) for t in (0.05, 0.1, 0.2, 0.3)]
check('shake envelope 14 -> 6.95/3.45/0.85/0.21 px', np.allclose(env, [6.95, 3.45, 0.85, 0.21], atol=0.01), str(np.round(env, 2)))
ts = np.linspace(0, 0.3, 30001); a = np.abs(E.osc_shake_offset(t=ts))
pk = [i for i in range(1, len(a)-1) if a[i] > a[i-1] and a[i] >= a[i+1]]
slope = np.polyfit(ts[pk], np.log(a[pk]), 1)[0]
check('shake decay fit = -zeta*wn = -14', abs(slope + 14) < 0.05, f'{slope:.3f}')
check('shutter 45/180/360 @24fps = 5.21/20.83/41.67ms', np.allclose([E.shutter_ms(x) for x in (45, 180, 360)], [5.208, 20.833, 41.667], atol=0.01))
check('parallax near > far', 100/0.5 > 100/1 > 100/3)

# --- implementation
h, w = 241, 321
grid = np.zeros((h, w, 3), np.uint8); grid[::20, :] = 255; grid[:, ::20] = 255
hline = np.zeros((h, w, 3), np.uint8); hline[40, :] = 255   # one horizontal line above centre
def row_at(img, x):
    rs = np.where(img[:h//2, x, 0] > 60)[0]; return rs.mean() if len(rs) else np.nan
b = E.brown_conrady(hline, -0.2); pc = E.brown_conrady(hline, 0.2)
rb_c, rb_e = row_at(b, w//2), row_at(b, 40); rp_c, rp_e = row_at(pc, w//2), row_at(pc, 40)
check('barrel k1<0: line bows outward (centre higher than ends)', rb_c < rb_e, f'centre={rb_c:.1f} end={rb_e:.1f}')
check('pincushion k1>0: line bows inward', rp_c > rp_e, f'centre={rp_c:.1f} end={rp_e:.1f}')
check('no edge smearing (out-of-bounds samples are black)', E.brown_conrady(grid, -0.2)[0, 0].max() == 0)
for fov in (90, 120, 150, 170, 200):
    o = E.fisheye(grid, fov)
    check(f'fisheye fov={fov} does not collapse', 10 < o.mean() < 120, f'mean={o.mean():.1f}')
ca = E.ca_radial(np.dstack([grid[..., 0]]*3), 0.01)
split_c = np.abs(ca[h//2-5:h//2+5, w//2-5:w//2+5, 2].astype(int) - ca[h//2-5:h//2+5, w//2-5:w//2+5, 0]).max()
split_e = np.abs(ca[:, :15, 2].astype(int) - ca[:, :15, 0]).max()
check('CA split ~0 at centre, larger at edge', split_c < split_e, f'centre={split_c} edge={split_e}')
depth = np.full((h, w), 3.0, np.float32); depth[:, :w//2] = 2.0
try:
    o = E.coc_blur(grid, depth, 2.0); check('coc_blur runs; in-focus half unchanged', np.array_equal(o[:, :w//2-12], grid[:, :w//2-12]))
except Exception as e:
    check('coc_blur runs', False, repr(e))
L = [np.full((h, w, 3), 50, np.uint8), np.full((h, w, 3), 200, np.uint8)]
A = [np.ones((h, w)), np.zeros((h, w))]; A[1][:, 100:120] = 1
o = E.multiplane(L, A, [3, 0.5], 20); cols = np.where(o[h//2, :, 0] > 150)[0]
check('multiplane near layer shifts by cam/depth', cols.min() == 140, f'start={cols.min()}')
s0 = E.osc_shake(grid, t=0.0); check('shake at t=0 is identity', np.array_equal(s0, grid))
if E.cv2 is not None:
    base = np.full((h, w, 3), 100, np.uint8)
    o = E.orbs(base, (160, 120), t=0); check('dark matte orbs are visible', (o < 40).sum() > 200)
    for n, fn in [('beam', lambda: E.beam(base, (10, 10), (300, 200))),
                  ('ribbon', lambda: E.ribbon_trail(base, [(i*10, 120 + 30*np.sin(i/3)) for i in range(30)])),
                  ('particles', lambda: E.particles(base, (160, 120))),
                  ('aura', lambda: E.aura(base, (np.indices((h, w))[1] > 140).astype(np.float32)*(np.indices((h, w))[1] < 180))),
                  ('circle', lambda: E.magic_circle(base, (160, 120))), ('hex', lambda: E.barrier_hex(base, (160, 120), shatter=0.5)),
                  ('meteor', lambda: E.meteor(base, (160, 120), 30)), ('speedlines', lambda: E.speedlines(base, (160, 120))),
                  ('beads', lambda: E.note_beads(base, [(i, 120) for i in range(300)])),
                  ('flare', lambda: E.streak_flare(E.beam(base, (150, 120), (170, 120))))]:
        try:
            o = fn(); check(f'{n} renders and changes the frame', o.shape == base.shape and np.abs(o.astype(int) - base).max() > 20)
        except Exception as e:
            check(f'{n} renders', False, repr(e))
print(f'\n{sum(results)}/{len(results)} passed')
sys.exit(0 if all(results) else 1)
