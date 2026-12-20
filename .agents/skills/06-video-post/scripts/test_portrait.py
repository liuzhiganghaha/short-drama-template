import numpy as np
from portrait import (skin_mask, ellipse_mask, soft_glow, face_soft_glow,
                      FaceMasker, TemplateMasker, _auto_params)

skin = np.zeros((120, 200, 3), np.uint8); skin[:, :] = (120, 150, 200)
blue = np.zeros((120, 200, 3), np.uint8); blue[:, :] = (255, 60, 20)
assert skin_mask(skin).mean() > .8
assert skin_mask(blue).mean() < .1

m = ellipse_mask((100, 120), (40, 30, 20, 20), feather=0)
assert m[40, 50] > .9 and m[0, 0] < .1

img = np.full((100, 160, 3), 30, np.uint8); img[40:60, 70:90] = 240
out = soft_glow(img, .5, 'optical', threshold=180)
assert out[50, 80].mean() > img[50, 80].mean()
assert abs(int(out[5, 5].mean()) - 30) <= 1
assert np.array_equal(soft_glow(img, 0), img)
assert np.array_equal(out, soft_glow(img, .5, 'optical', threshold=180))
dark = np.full((100, 160, 3), 40, np.uint8)
for v in range(30, 70):
    dark[v, 50:110] = (70 + v, 90 + v, 120 + v)
auto = soft_glow(dark, .5, 'skin')
assert auto.mean() > dark.mean() and not np.array_equal(auto, dark)
lifted = soft_glow(dark, .5, 'skin', haze=.1, lift=.15)
assert lifted[50:70, 60:100].mean() > dark[50:70, 60:100].mean() + 4
for kw in ({'haze': .8}, {'lift': .5}, {'lift': -.1}):
    try:
        soft_glow(img, .5, 'optical', **kw); raise AssertionError('应报错')
    except ValueError:
        pass

img2 = np.full((100, 160, 3), (120, 150, 200), np.uint8); img2[10:16, 10:16] = 240
mask = np.zeros((100, 160), np.float32); mask[40:60, 70:90] = 1
out2 = soft_glow(img2, .6, 'face', mask=mask, threshold=180)
assert out2[12, 12].mean() <= img2[12, 12].mean() + 1
assert out2.shape == img2.shape and out2.dtype == img2.dtype

for bad in (np.zeros((10, 10), np.uint8), np.zeros((10, 10, 4), np.uint8)):
    try:
        skin_mask(bad); raise AssertionError('应报错')
    except ValueError:
        pass
try:
    soft_glow(img, .5, 'face'); raise AssertionError('应报错')
except ValueError:
    pass
try:
    face_soft_glow(img, .5, 'face'); raise AssertionError('应报错')
except ValueError:
    pass

tr = FaceMasker(every=2)
assert tr.update(np.zeros((64, 64, 3), np.uint8)) is None
assert face_soft_glow(np.full((64, 64, 3), (120, 150, 200), np.uint8), .4, 'face',
                      tracker=tr).shape == (64, 64, 3)
auto_img = np.full((64, 64, 3), (60, 75, 100), np.uint8)
auto_out = face_soft_glow(auto_img, mode='face', tracker=FaceMasker(every=2))
assert auto_out.shape == auto_img.shape and not np.array_equal(auto_out, auto_img)
assert _auto_params(49)['strength'] == 1.0 and _auto_params(200)['strength'] < .5

rng = np.random.default_rng(11)
bg = rng.integers(0, 256, (160, 220, 3), dtype=np.uint8)
patch = rng.integers(0, 256, (40, 40, 3), dtype=np.uint8)
def move(px, py):
    im = bg.copy(); im[py:py + 40, px:px + 40] = patch; return im
tm = TemplateMasker((17, 27, 46, 46), search=40, ema=.5)
for i in range(21):
    m = tm.update(move(20 + i * 2, 30 + i))
assert m is not None
cx, cy = tm.bbox[0] + tm.bbox[2] / 2, tm.bbox[1] + tm.bbox[3] / 2
assert abs(cx - 80) < 8 and abs(cy - 70) < 8, (cx, cy)
try:
    TemplateMasker((0, 0, 0, 10)); raise AssertionError('应报错')
except ValueError:
    pass
print('人像柔光：肤色遮罩、椭圆遮罩、高光扩散、局部限制、回退、模板跟踪与参数校验通过')
