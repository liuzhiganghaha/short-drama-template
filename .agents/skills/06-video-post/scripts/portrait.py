"""人像柔光：全画面黑柔、肤色加权、人脸定位三种模式。输入输出 uint8 BGR。"""
import numpy as np
import cv2


def _check(frame):
    if frame.dtype != np.uint8 or frame.ndim != 3 or frame.shape[2] != 3:
        raise ValueError('需要 uint8 BGR 三通道画面')


def _blur(mask, feather):
    if feather and feather > 0:
        return cv2.GaussianBlur(mask, (0, 0), float(feather))
    return mask


def skin_mask(frame, y_min=0.12, feather=0.0):
    """按 YCrCb 肤色范围生成 0~1 遮罩。y_min 以下视为暗部，不参与。"""
    _check(frame)
    if not 0 <= y_min < 1:
        raise ValueError('y_min 范围为 0 到 1')
    x = frame.astype(np.float32) / 255
    ycc = cv2.cvtColor(x, cv2.COLOR_BGR2YCrCb)
    y, cr, cb = ycc[..., 0], ycc[..., 1], ycc[..., 2]
    m = np.exp(-((cr - .59) / .085) ** 2 - ((cb - .43) / .08) ** 2)
    m *= np.clip((y - y_min) / .2, 0, 1)
    m = np.clip(m, 0, 1).astype(np.float32)
    return _blur(m, feather)


def ellipse_mask(shape, bbox, feather=0.0, expand=(0.58, 0.66)):
    """bbox=(x,y,w,h) 像素。expand 为半轴相对 bbox 宽高的比例。"""
    h, w = shape[:2]
    x, y, bw, bh = bbox
    if bw <= 0 or bh <= 0:
        raise ValueError('bbox 宽高必须大于 0')
    m = np.zeros((h, w), np.float32)
    center = (int(round(x + bw / 2)), int(round(y + bh / 2)))
    axes = (max(1, int(round(bw * expand[0]))), max(1, int(round(bh * expand[1]))))
    cv2.ellipse(m, center, axes, 0, 0, 360, 1.0, -1)
    return _blur(m, feather)


class FaceMasker:
    """Haar 正面检测，逐间隔检测、EMA 平滑 bbox；连续漏检后返回 None。"""

    def __init__(self, every=8, scale=0.5, min_size=40, feather_ratio=0.06,
                 ema=0.7, max_misses=3):
        if every < 1 or max_misses < 1:
            raise ValueError('every 和 max_misses 至少为 1')
        if not 0 < scale <= 1:
            raise ValueError('scale 范围为 0 到 1')
        if not 0 <= ema <= 1:
            raise ValueError('ema 范围为 0 到 1')
        path = cv2.data.haarcascades + 'haarcascade_frontalface_alt2.xml'
        self.cascade = cv2.CascadeClassifier(path)
        if self.cascade.empty():
            raise RuntimeError('Haar 人脸模型不可用')
        self.every = int(every)
        self.scale = float(scale)
        self.min_size = int(min_size)
        self.feather_ratio = float(feather_ratio)
        self.ema = float(ema)
        self.max_misses = int(max_misses)
        self.bbox = None
        self.frames = 0
        self.misses = 0

    def _detect(self, frame):
        h, w = frame.shape[:2]
        s = self.scale
        small = cv2.resize(frame, (max(1, int(w * s)), max(1, int(h * s))),
                           interpolation=cv2.INTER_AREA)
        gray = cv2.equalizeHist(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY))
        ms = max(12, int(self.min_size * s))
        faces = self.cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5,
                                              minSize=(ms, ms))
        if len(faces) == 0:
            return None
        fx, fy, fw, fh = max(faces, key=lambda f: f[2] * f[3])
        return (fx / s, fy / s, fw / s, fh / s)

    def update(self, frame, force=False):
        """返回 H×W 的 0~1 遮罩；从未检出过则返回 None。"""
        if force or self.frames % self.every == 0:
            d = self._detect(frame)
            if d is not None:
                if self.bbox is None:
                    self.bbox = d
                else:
                    e = self.ema
                    self.bbox = tuple(e * a + (1 - e) * b for a, b in zip(d, self.bbox))
                self.misses = 0
            else:
                self.misses += 1
                if self.misses >= self.max_misses:
                    self.bbox = None
        self.frames += 1
        if self.bbox is None:
            return None
        feather = max(1.0, min(frame.shape[:2]) * self.feather_ratio)
        return ellipse_mask(frame.shape[:2], self.bbox, feather)


class TemplateMasker:
    """模板匹配跟踪一个框，适用于低头、侧脸等 Haar 检不到的镜头。

    首帧用给定 bbox 截取内部模板，之后每帧在上一位置附近搜索并 EMA 平滑。
    """

    def __init__(self, bbox, search=60, ema=0.7, feather_ratio=0.06,
                 expand=(0.58, 0.66), min_score=0.45, max_misses=8):
        x, y, w, h = bbox
        if w <= 0 or h <= 0:
            raise ValueError('bbox 宽高必须大于 0')
        if search < 0 or max_misses < 1:
            raise ValueError('search 不能为负，max_misses 至少为 1')
        if not 0 <= ema <= 1:
            raise ValueError('ema 范围为 0 到 1')
        self.bbox = (float(x), float(y), float(w), float(h))
        self.search = int(search)
        self.ema = float(ema)
        self.feather_ratio = float(feather_ratio)
        self.expand = expand
        self.min_score = float(min_score)
        self.max_misses = int(max_misses)
        self.template = None
        self.score = 0.0
        self.misses = 0

    def _init_template(self, frame):
        x, y, w, h = self.bbox
        cx, cy = x + w / 2, y + h / 2
        tw, th = max(8, int(w * .5)), max(8, int(h * .55))
        x0, y0 = int(cx - tw / 2), int(cy - th / 2)
        x1, y1 = min(frame.shape[1], x0 + tw), min(frame.shape[0], y0 + th)
        if x1 - x0 < 8 or y1 - y0 < 8:
            raise ValueError('bbox 超出画面')
        self.template = cv2.cvtColor(frame[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
        self.tpl_center = (x0 + (x1 - x0) / 2, y0 + (y1 - y0) / 2)

    def update(self, frame):
        _check(frame)
        if self.template is None:
            self._init_template(frame)
            return ellipse_mask(frame.shape[:2], self.bbox,
                                max(1.0, min(frame.shape[:2]) * self.feather_ratio))
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        th, tw = self.template.shape[:2]
        cx, cy = self.tpl_center
        sx0 = max(0, int(cx - self.search - tw / 2))
        sy0 = max(0, int(cy - self.search - th / 2))
        sx1 = min(gray.shape[1], int(cx + self.search + tw / 2))
        sy1 = min(gray.shape[0], int(cy + self.search + th / 2))
        region = gray[sy0:sy1, sx0:sx1]
        if region.shape[0] < th or region.shape[1] < tw:
            return None
        res = cv2.matchTemplate(region, self.template, cv2.TM_CCOEFF_NORMED)
        _, score, _, loc = cv2.minMaxLoc(res)
        self.score = float(score)
        if score >= self.min_score:
            ncx = sx0 + loc[0] + tw / 2
            ncy = sy0 + loc[1] + th / 2
            dx, dy = ncx - cx, ncy - cy
            e = self.ema
            self.tpl_center = (cx + (1 - e) * dx, cy + (1 - e) * dy)
            x, y, w, h = self.bbox
            self.bbox = (x + (1 - e) * dx, y + (1 - e) * dy, w, h)
            self.misses = 0
        else:
            self.misses += 1
            if self.misses >= self.max_misses:
                return None
        return ellipse_mask(frame.shape[:2], self.bbox,
                            max(1.0, min(frame.shape[:2]) * self.feather_ratio))


def soft_glow(frame, strength=.3, mode='optical', mask=None, threshold=None,
              gain=1.0, smooth=0.0, haze=0.0, lift=0.0, feather=None):
    """高光扩散。mode: optical 全画面 / skin 肤色加权 / face 指定人脸遮罩。

    threshold 为 None 时自动取遮罩内亮度 70 分位并限制在 40~190，暗调素材也能出效果。
    smooth 为柔和磨皮混合量，haze 为柔焦混合量，lift 为肤色提亮量，默认都关闭。
    """
    _check(frame)
    if not 0 <= strength <= 1:
        raise ValueError('strength 范围为 0 到 1')
    if mode not in ('optical', 'skin', 'face'):
        raise ValueError('mode 只支持 optical、skin、face')
    if threshold is not None and not 0 <= threshold <= 255:
        raise ValueError('threshold 范围为 0 到 255')
    if gain < 0 or gain > 3:
        raise ValueError('gain 范围为 0 到 3')
    if not 0 <= smooth <= 1:
        raise ValueError('smooth 范围为 0 到 1')
    if not 0 <= haze <= 0.6:
        raise ValueError('haze 范围为 0 到 0.6')
    if not 0 <= lift <= 0.25:
        raise ValueError('lift 范围为 0 到 0.25')
    y = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float32)
    sigma = max(1.0, min(frame.shape[:2]) * .012)
    if mode == 'optical':
        area = np.ones(frame.shape[:2], np.float32)
    elif mode == 'skin':
        area = skin_mask(frame, feather=feather if feather is not None else sigma * 1.4)
    else:
        if mask is None:
            raise ValueError('face 模式需要 mask，可由 FaceMasker 生成')
        area = np.asarray(mask, np.float32)
        if area.shape != frame.shape[:2]:
            raise ValueError('遮罩应与画面等大')
        if not np.isfinite(area).all() or area.min() < 0 or area.max() > 1:
            raise ValueError('遮罩取值应在 0 到 1')
        area = area * np.clip(
            skin_mask(frame, feather=feather if feather is not None else sigma) * 2.5,
            0, 1)
    if threshold is None:
        sel = area > .2
        threshold = float(np.percentile(y[sel], 70)) if sel.any() else 175.0
        threshold = min(190.0, max(40.0, threshold))
    t = np.clip((y - threshold) / max(1.0, 255 - threshold), 0, 1)
    bright = frame.astype(np.float32) * t[..., None]
    halo = cv2.GaussianBlur(bright, (0, 0), sigma)
    glow = np.clip(halo * area[..., None] * float(gain), 0, 255)
    base = frame.astype(np.float32)
    z = 255 - (255 - base) * (255 - glow) / 255
    if lift > 0:
        z = 255 - (255 - z) * (1 - lift * area[..., None])
    if haze > 0:
        hs = max(1.0, min(frame.shape[:2]) * .009)
        soft = cv2.GaussianBlur(base, (0, 0), hs)
        z = z * (1 - haze * area[..., None]) + soft * (haze * area[..., None])
    if smooth > 0:
        soft = cv2.bilateralFilter(frame, 9, 40, 15).astype(np.float32)
        z = z + (soft - z) * float(smooth) * area[..., None]
    out = base + (z - base) * float(strength)
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


def _auto_params(median_luma):
    """按人脸亮度自动取强度：暗调落到 s100，亮场逐步收敛。"""
    k = float(np.clip((median_luma - 60) / 120, 0, 1))
    return dict(strength=1.0 - .55 * k, gain=3.0 - 1.8 * k,
                smooth=.3 - .1 * k, haze=.25 - .15 * k, lift=.15 - .10 * k)


def _luma_median(frame, area):
    sel = area > .3
    if not sel.any():
        return None
    return float(np.median(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)[sel]))


def face_soft_glow(frame, strength=None, mode='optical', tracker=None,
                   threshold=None, gain=None, smooth=None, haze=None, lift=None,
                   feather=None):
    """face 模式逐帧更新 tracker；尚未检出人脸时回退为肤色加权。

    不传 strength 时按人脸亮度自动取参数：暗调近景约等于 s100，亮场自动降低。
    显式传入 strength 时，其余未传参数保持中性，不做自动放大。
    """
    if mode == 'face':
        if tracker is None:
            raise ValueError('face 模式需要 FaceMasker 或 TemplateMasker 实例')
        m = tracker.update(frame)
        if m is None:
            mode = 'skin'
            if strength is None:
                med = _luma_median(frame, skin_mask(frame))
                p = _auto_params(med if med is not None else 128)
                strength = p['strength']
                gain = p['gain'] if gain is None else gain
                smooth = p['smooth'] if smooth is None else smooth
                haze = p['haze'] if haze is None else haze
                lift = p['lift'] if lift is None else lift
        elif strength is None:
            med = _luma_median(frame, m)
            p = _auto_params(med if med is not None else 128)
            strength = p['strength']
            gain = p['gain'] if gain is None else gain
            smooth = p['smooth'] if smooth is None else smooth
            haze = p['haze'] if haze is None else haze
            lift = p['lift'] if lift is None else lift
        if mode == 'face':
            gain = 1.0 if gain is None else gain
            smooth = 0.0 if smooth is None else smooth
            haze = 0.0 if haze is None else haze
            lift = 0.0 if lift is None else lift
            return soft_glow(frame, strength, 'face', mask=m, threshold=threshold,
                             gain=gain, smooth=smooth, haze=haze, lift=lift,
                             feather=feather)
    if strength is None:
        strength = .3
    gain = 1.0 if gain is None else gain
    smooth = 0.0 if smooth is None else smooth
    haze = 0.0 if haze is None else haze
    lift = 0.0 if lift is None else lift
    return soft_glow(frame, strength, mode, threshold=threshold, gain=gain,
                     smooth=smooth, haze=haze, lift=lift, feather=feather)
