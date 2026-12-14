# -*- coding: utf-8 -*-
"""
mouse_arrow.py —— 鼠标 360° 方向箭头（keyoverlay.py 的可选附件）

为什么单独放一个文件：主程序里只留三十来行胶水（喂位移、算圆心、叠一帧），
"方向怎么算、什么时候亮、贴图长什么样"全在这里。删掉本文件、去掉 import，
功能就干净地消失了，不会在主程序里留下散落的代码。

几何：箭头画在鼠标**背部（按键区下面那块空白）的正中央**，指哪打哪（0～360° 连续
旋转，不是 4/8 向跳格）。不画圆环、不压左右键和滚轮，长度按背部可用半径收着画，
保证怎么转都留有余量，浮层尺寸/位置/点击穿透全都不受影响。

数据来源：Raw Input 的 lLastX / lLastY（相对位移，鼠标计数）。只是旁路复制一份，
不拦截、不加输入延迟，和滚轮方向用的是同一个 Raw Input 注册。
"""
import math
from collections import OrderedDict

from PIL import Image, ImageDraw

# ============================ 可调参数 ============================
CFG = {
    "color": (233, 223, 104),   # 箭头颜色（与主程序 HILITE 同一个黄）
    "edge": (10, 12, 16, 205),  # 深色描边：压在白色轮廓/黄色高亮上都还分得清
    "needle_alpha": 255,        # 指针透明度
    "hold": 0.12,               # 停手后箭头还留多久（秒）
    "fade": 0.24,               # 之后淡出多久（秒）
    "attack": 0.05,             # 淡入时间常数（秒），太大箭头会显得"追不上"手
    "tau": 0.045,               # 方向平滑时间常数（秒），越小越跟手、越大越稳
    "min_step": 0.6,            # 一帧内位移小于这么多鼠标计数就不更新方向
    "fps": 60,                  # 箭头最多重绘频率（主循环比这快，箭头不用跟满）
    "ss": 3,                    # 贴图超采样倍数（只影响生成质量，不影响每帧开销）
    # 下面几个都是"占箭杆可达半径的比例"，改一个数就能整体调形
    "radius": 0.80,             # 箭杆可达半径 / 鼠标背部的可用半径（越小越居中）
    "reach": 0.95,              # 箭头尖端离圆心的距离
    "head": 0.34,               # 箭头头部长度
    "head_w": 0.19,             # 箭头头部半宽
    "shaft": 0.115,             # 箭杆宽度
    "tail": 0.50,               # 尾部反向延伸（给人"在动"的感觉，不要就设 0）
}

# ============================ 状态 ============================
# angle 用屏幕坐标系的数学角：0° = 向右，90° = 向下（屏幕 y 轴朝下）。
_ST = {
    "ax": 0.0, "ay": 0.0,       # 两次 update 之间累积的位移（鼠标计数）
    "sx": 0.0, "sy": 0.0,       # 指数衰减的位移和，用来求方向（反转不会卡住）
    "angle": -90.0,             # 当前朝向，初始朝上
    "last": 0.0,                # 最后一次检测到移动的时刻
    "alpha": 0.0,
    "t": None,                  # 上一次 update 的时刻，用来算 dt
}


def reset():
    """清空累积：换布局/改缩放/重新加载设计稿时调用，别让旧方向残留。"""
    _ST.update(ax=0.0, ay=0.0, sx=0.0, sy=0.0, angle=-90.0, last=0.0, alpha=0.0, t=None)
    _ROT.clear()


def feed(dx, dy):
    """喂一个 Raw Input 相对位移（可以每帧喂几十上百次，累加而已）。"""
    _ST["ax"] += dx
    _ST["ay"] += dy


def update(now):
    """推进一帧状态，返回 (角度, 透明度)。now 用 time.perf_counter()。"""
    c = CFG
    dt = 0.0 if _ST["t"] is None else now - _ST["t"]
    _ST["t"] = now
    dt = min(0.1, max(1e-4, dt))

    dx, dy = _ST["ax"], _ST["ay"]
    _ST["ax"] = _ST["ay"] = 0.0

    # 方向取自"衰减加权后的位移和"：比平滑单位向量好，因为掉头时不会互相抵消到 0
    decay = math.exp(-dt / max(0.005, c["tau"]))
    sx = _ST["sx"] * decay + dx
    sy = _ST["sy"] * decay + dy
    _ST["sx"], _ST["sy"] = sx, sy

    if math.hypot(dx, dy) >= c["min_step"]:
        mag = math.hypot(sx, sy)
        if mag > 1e-6:
            _ST["angle"] = math.degrees(math.atan2(sy, sx))
        _ST["last"] = now

    # 亮/灭：动的时候满亮，停手先 hold 一下再淡出（免得手一顿一顿闪）
    alpha = _ST["alpha"]
    if not _ST["last"]:
        alpha = 0.0
    else:
        idle = now - _ST["last"]
        if idle <= c["hold"]:
            target = 1.0
        elif idle <= c["hold"] + c["fade"]:
            target = 1.0 - (idle - c["hold"]) / c["fade"]
        else:
            target = 0.0
        if target > alpha:
            alpha = min(target, alpha + dt / max(0.005, c["attack"]))
        else:
            alpha = target
    _ST["alpha"] = max(0.0, min(1.0, alpha))
    return _ST["angle"], _ST["alpha"]


def peek():
    """当前角度和透明度（不推进时间），预览/调试用。"""
    return _ST["angle"], _ST["alpha"]


def set_state(angle, alpha=1.0):
    """直接把状态摆到某个角度，--preview 出图时用。"""
    _ST["angle"] = float(angle)
    _ST["alpha"] = max(0.0, min(1.0, float(alpha)))


def active():
    return _ST["alpha"] > 0.01


# ============================ 贴图 ============================
def _pil_angle(angle):
    """屏幕角度 -> PIL 的旋转角（PIL 正角度是逆时针）。贴图默认朝上 = -90°。"""
    return -(angle + 90.0)


def _draw_needle(d, cx, cy, R, grow, col):
    """画一根朝上的箭头（箭杆 + 三角头）。grow 是描边层的加粗量（像素）。"""
    c = CFG
    head = c["head"] * R
    hw = max(0.5, c["head_w"] * R + grow * 0.9)
    shaft = max(1.0, c["shaft"] * R) + grow * 2

    tip = cy - R * c["reach"]                # 尖端
    base = tip + head                        # 三角底边
    if base > cy - R * 0.18:                 # 半径太小时别让头把杆吃光
        base = cy - R * 0.18
    tail = cy + c["tail"] * R                # 尾部反向延伸

    d.line([(cx, tail), (cx, base + head * 0.10)],
           fill=col, width=int(round(shaft)))
    d.polygon([(cx, tip), (cx - hw, base), (cx + hw, base)], fill=col)


_SPRITE = {"r": -1, "im": None}
_ROT = OrderedDict()        # (半径, 角度桶) -> 已旋转的贴图
_ROT_MAX = 48


def _sprite(r):
    """按半径生成一张朝上的箭头贴图（超采样后缩回，边缘干净）。"""
    if _SPRITE["r"] == r and _SPRITE["im"] is not None:
        return _SPRITE["im"]
    c = CFG
    ss = max(1, int(c["ss"]))
    pad = 3.0
    side = int(math.ceil(2 * (r + pad)))
    big = Image.new("RGBA", (side * ss, side * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    mid = side * ss / 2.0
    R = r * ss
    # 先画胖一圈的深色，再叠彩色，等于给箭头加了描边，压到白线 / 黄色高亮上都分得清
    _draw_needle(d, mid, mid, R, 1.9 * ss, c["edge"])
    _draw_needle(d, mid, mid, R, 0, c["color"] + (int(c["needle_alpha"]),))
    im = big.resize((side, side), Image.LANCZOS)
    _SPRITE.update(r=r, im=im)
    return im


def _rotated(r, angle):
    """取旋转到指定角度的贴图（按 2° 一桶缓存，箭头动起来不用每帧重转）。"""
    key = (r, int(round(_pil_angle(angle) / 2.0)))
    got = _ROT.get(key)
    if got is not None:
        _ROT.move_to_end(key)
        return got
    sp = _sprite(r).rotate(_pil_angle(angle), resample=Image.BICUBIC)
    _ROT[key] = sp
    while len(_ROT) > _ROT_MAX:
        _ROT.popitem(last=False)
    return sp


def composite(dst, cx, cy, r):
    """把当前箭头叠到 dst 上（圆心 cx, cy，半径 r 像素）。返回有没有画东西。"""
    alpha = _ST["alpha"]
    r = int(round(r))
    if alpha <= 0.01 or r < 8 or dst is None:
        return False
    sp = _rotated(r, _ST["angle"])
    if alpha < 0.995:
        sp = sp.copy()
        sp.putalpha(sp.getchannel("A").point(lambda v: int(v * alpha)))
    dst.alpha_composite(sp, (int(round(cx - sp.width / 2.0)),
                             int(round(cy - sp.height / 2.0))))
    return True
