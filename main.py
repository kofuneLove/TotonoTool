from __future__ import annotations

import ctypes
import os
import re
import struct
import sys
import time
import zlib
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
    pyqtProperty,
)
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QDragEnterEvent,
    QDropEvent,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

# totono.exe 0x005489a0 处的 256 字节映射表
DEFAULT_ENC_TBL = bytes.fromhex(
    "1b4b71935e1d8ce9923ad6b5a6e6463103f325fc046889ec24f1bea0bd9fc2d3"
    "8f1649a37f5bb841b218aac9a727d80e477729739e94085a6411d9b0ebee6951"
    "87ab786b752237acc85d5320ad629c9a0ad0f6f0ce212d00a28afe9d96bb996e"
    "3579d24da58502a4974576f74f7442a9fd32bab409830f88307a144c63983f36"
    "2cdc128bdae5b95667231a955061efcce2917090b30bd1c3df44a87ec46d3cb6"
    "1957d7ed55ff2af260c6d5cb3db7860d3e7d2865c5e0eac1af1c666c9be184c0"
    "8d527c2b7be8cf81820cf84ef9265f597238bce74043f40107fae35c34105406"
    "2f8058c7fbd46f05173b4a6ab1bf8ea11f152edecd1333e4f51e39dbdd48aeca"
)

# 兜底题库（来自 e2321.nss）
BUILTIN_QUESTIONS: list[tuple[int, str, tuple[str, str, str]]] = [
    (0, "我扔掉手机的理由是？", ("太旧了", "不合兴趣", "有不好的回忆")),
    (1, "我们同居多少星期了？", ("１星期", "２星期", "３星期")),
    (2, "我不想在人前牵手的理由是？", ("害羞", "像在炫耀", "不想看到别人那样")),
    (3, "我怎么看待女人的友情？", ("像游戏", "像永动机", "像世界纪录")),
    (4, "下面几项中，我喜欢的是？", ("松饼", "苹果糖", "布丁")),
    (5, "下面几项中，我讨厌的是？", ("炖猪肉", "鲑鱼子", "葡萄柚")),
    (6, "我写的剧本的名字是？", ("修罗场！", "修罗场！！", "修罗场！！！")),
    (7, "下面几项中，我喜欢的冷食是？", ("月见大福", "西瓜冰棒", "巧克力棒")),
    (8, "当被问到体重，我会？", ("保密", "视线威胁", "用球棒打人")),
    (9, "我喜欢猫的理由是？", ("肉球很可爱", "有气质", "声音萌")),
    (10, "我喜欢照片的理由是？", ("照片是永远的", "可以确认自己改变了多少", "可以回味幸福")),
    (11, "我最近收集的书是？", ("魔术书", "黑魔术指南", "世界遗产的写真集")),
    (12, "我的必胜球是？", ("曲线球", "直球", "指叉球")),
    (13, "我推测薛定谔选择猫做实验的理由是？", ("薛定谔对猫过敏", "薛定谔想杀猫", "猫有不可思议的力量")),
    (14, "我暗中不擅长的科目是？", ("生物", "物理", "化学")),
    (15, "我讨厌的运动是？", ("排球", "马拉松", "网球")),
    (16, "我喜欢这街道的理由是？", ("因为心一在这", "因为多余的东西已经不见了", "因为是我出生长大的地方")),
    (17, "我想叫的外卖时？", ("寿司", "比萨", "中国菜")),
    (18, "我计算消费税的方法是？", ("心算", "记住", "除以１０再除２")),
    (19, "以前心一为我做的料理？", ("御好烧", "饺子", "汉堡肉饼")),
    (20, "两个人一起上下学时会绕路去哪？", ("哪也不去", "有猫的神社", "河边")),
    (21, "我拍的一张恐吓心一的照片是？", ("睡脸", "Ｃｏｓｐｌａｙ装", "尿床照片")),
    (22, "我擅长的料理是？", ("生姜烧", "烧卖", "烩饭")),
    (23, "我写的脚本里，主人公的名字是？", ("慎一", "真一", "缜一")),
    (24, "我在「猫喵小窝」买了什么？", ("猫的治愈系ＤＶＤ", "猫的叫声ＣＤ", "翻译喵语玩具")),
    (25, "我擅长的棒球投法是？", ("鉞式投法", "龙卷风投法", "低肩投法")),
    (26, "我能接受的相关物品的限度是？", ("靠垫", "床单", "等身大ＰＯＰ")),
    (27, "下列物品我最想要的是？", ("旅行券", "水烤炉", "试映会的票")),
    (28, "幼儿园的时候我的梦想是？", ("机器人驾驶员", "魔法少女", "总统")),
    (29, "我喜欢的香味是？", ("草莓", "苹果", "巧克力")),
]


@dataclass
class QuestionItem:
    index: int
    question: str
    choices: tuple[str, str, str]
    answer_index: int

    @property
    def answer_text(self) -> str:
        if 0 <= self.answer_index < len(self.choices):
            return self.choices[self.answer_index]
        return "未知"


@dataclass
class ParseResult:
    save_path: Path
    script_source: str
    god_number: Optional[int]
    questions: list[QuestionItem]
    elapsed_ms: float


def _invert_table(enc_tbl: bytes) -> bytes:
    dec = bytearray(256)
    for i, v in enumerate(enc_tbl):
        dec[v] = i
    return bytes(dec)


def _load_enc_table(game_dir: Optional[Path] = None) -> bytes:
    if game_dir:
        exe_path = game_dir / "totono.exe"
        if exe_path.is_file():
            try:
                raw = exe_path.read_bytes()
                if len(raw) > 0x146AA0:
                    cand = raw[0x1469A0 : 0x146AA0]
                    if len(set(cand)) == 256:
                        return cand
            except OSError:
                pass
    return DEFAULT_ENC_TBL


def detect_default_save_dir() -> Optional[Path]:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return None
    nitro = Path(appdata) / "Nitroplus"
    if not nitro.is_dir():
        return None

    preferred = [
        "你与彼女和彼女之恋。",
        "君与彼女与彼女之恋",
        "君と彼女と彼女の恋。",
        "君と彼女と彼女の恋",
        "YOU and ME and HER",
    ]
    for name in preferred:
        cand = nitro / name / "1.00"
        if (cand / "common" / "val.npf").is_file():
            return cand

    for val_file in nitro.rglob("val.npf"):
        if val_file.parent.name.lower() == "common":
            return val_file.parent.parent
    return None


def find_val_npf(user_path: Path) -> Optional[Path]:
    if user_path.is_file():
        if user_path.name.lower() == "val.npf":
            return user_path
        return None

    if not user_path.is_dir():
        return None

    for rel in [
        Path("val.npf"),
        Path("common") / "val.npf",
        Path("1.00") / "common" / "val.npf",
    ]:
        cand = user_path / rel
        if cand.is_file():
            return cand

    for root, dirs, files in os.walk(user_path):
        depth = len(Path(root).relative_to(user_path).parts)
        if depth > 3:
            dirs.clear()
            continue
        for f in files:
            if f.lower() == "val.npf":
                return Path(root) / f
    return None


def is_game_dir(path: Path) -> bool:
    if not path.is_dir():
        return False
    return any(
        (path / marker).is_file()
        for marker in ("totono.exe", "nss-1.npa", "nss.npa")
    )


def parse_val_npf(val_path: Path, dec_tbl: bytes) -> tuple[dict[int, int], Optional[int]]:
    raw = val_path.read_bytes()
    if len(raw) < 32 or raw[:4] != b"NPSF":
        raise ValueError(f"无效的存档文件（非 NPSF 格式）: {val_path}")

    # 用解密后头部的 'N' 反推 key
    key = (dec_tbl[raw[16]] - ord("N")) & 0xFF
    dec = bytes((dec_tbl[b] - key) & 0xFF for b in raw[16:])
    if dec[:4] != b"NPSG":
        raise ValueError("存档解密校验失败（NPSG 头不匹配）")

    count = struct.unpack_from("<I", dec, 12)[0]
    answers: dict[int, int] = {}
    god_number: Optional[int] = None

    for i in range(count):
        off = 16 + i * 0x400
        if off + 0x400 > len(dec):
            break
        chunk = dec[off : off + 0x400]
        if chunk[0] != 2:
            continue
        name_end = chunk.find(b"\x00", 1)
        if name_end == -1 or name_end + 12 > 0x400:
            continue
        name = chunk[1:name_end].decode("ascii", "ignore")
        if name.startswith("#miyuki_chara_q/"):
            try:
                qidx = int(name.split("/")[1])
                val = int(round(struct.unpack_from("<d", chunk, name_end + 4)[0]))
                answers[qidx] = val
            except ValueError:
                pass
        elif name == "#god_number":
            god_number = int(round(struct.unpack_from("<d", chunk, name_end + 4)[0]))

    return answers, god_number


def extract_questions_from_npa(
    npa_path: Path, dec_tbl: bytes
) -> Optional[list[tuple[int, str, tuple[str, str, str]]]]:
    try:
        data = npa_path.read_bytes()
    except OSError:
        return None
    if len(data) < 41 or data[:4] != b"NPA\x01":
        return None

    dec3 = bytes((~dec_tbl[dec_tbl[dec_tbl[b]]]) & 0xFF for b in range(256))
    _, _, _, _, _, _, _, files = struct.unpack_from("<7sIIBBIII", data, 0)
    hdr_size = struct.unpack_from("<I", data, 37)[0]
    data_base = 41 + hdr_size

    pos = 41
    e2321_bytes: Optional[bytes] = None
    for _ in range(files):
        if pos + 4 > len(data):
            break
        nl = struct.unpack_from("<I", data, pos)[0]
        if pos + 4 + nl + 17 > len(data):
            break
        _, _, foff, fcomp, _ = struct.unpack_from("<BIIII", data, pos + 4 + nl)
        pos += 4 + nl + 17
        raw = data[data_base + foff : data_base + foff + fcomp]
        if len(raw) < 2:
            continue
        cl = (dec3[raw[0]] - 0x78) & 0xFF
        b1 = (dec3[raw[1]] - cl - 1) & 0xFF
        if ((0x78 << 8) | b1) % 31 != 0:
            continue
        buf = bytearray(raw)
        limit = min(0x1000 + nl, len(buf))
        for i in range(limit):
            buf[i] = (dec3[buf[i]] - cl - i) & 0xFF
        try:
            out = zlib.decompress(buf)
        except zlib.error:
            continue
        if b"scene e2321.nss" in out and b"SetChoice03" in out:
            e2321_bytes = out
            break

    if not e2321_bytes:
        return None

    encoding = "gbk" if npa_path.name.lower() == "nss-1.npa" else "cp932"
    text = e2321_bytes.decode(encoding, "replace")

    blocks = re.split(r"if\(\$call_question\s*==\s*(\d+)\)\{", text)
    parsed: list[tuple[int, str, tuple[str, str, str]]] = []
    for b_idx in range(1, len(blocks), 2):
        qnum = int(blocks[b_idx])
        body = blocks[b_idx + 1]
        m_pre = re.search(r"<PRE[^>]*>(.*?)</PRE>", body, re.S)
        qtext = ""
        if m_pre:
            lines = [
                ln.strip()
                for ln in m_pre.group(1).splitlines()
                if ln.strip()
                and not ln.strip().startswith("[")
                and not ln.strip().startswith("<")
            ]
            qtext = " ".join(lines)
            qtext = re.sub(r"^[ＱQ][．.]\s*", "", qtext)
        m_ch = re.search(r'SetChoice03\("([^"]*)","([^"]*)","([^"]*)"\)', body)
        if not m_ch:
            continue
        choices = (m_ch.group(1), m_ch.group(2), m_ch.group(3))
        parsed.append((qnum, qtext, choices))

    parsed.sort(key=lambda item: item[0])
    return parsed if len(parsed) == 30 else None


def resolve_and_parse(input_path_str: str) -> ParseResult:
    t0 = time.perf_counter()
    raw_str = input_path_str.strip().strip('"').strip("'")

    game_dir: Optional[Path] = None
    val_path: Optional[Path] = None

    if raw_str:
        p = Path(raw_str)
        if not p.exists():
            raise FileNotFoundError(f"路径不存在: {p}")
        if is_game_dir(p):
            game_dir = p
            val_path = find_val_npf(p)
            if not val_path:
                default_dir = detect_default_save_dir()
                if default_dir:
                    val_path = find_val_npf(default_dir)
        else:
            val_path = find_val_npf(p)
    else:
        default_dir = detect_default_save_dir()
        if default_dir:
            val_path = find_val_npf(default_dir)

    if not val_path:
        raise FileNotFoundError(
            "未找到存档文件 val.npf。\n请拖入存档目录（如 %APPDATA%\\Nitroplus\\你与彼女和彼女之恋。\\1.00）或游戏目录。"
        )

    if not game_dir:
        app_dir = (
            Path(sys.executable).resolve().parent
            if getattr(sys, "frozen", False)
            else Path(__file__).resolve().parent
        )
        for cand in (app_dir, app_dir.parent):
            if is_game_dir(cand):
                game_dir = cand
                break

    enc_tbl = _load_enc_table(game_dir)
    dec_tbl = _invert_table(enc_tbl)
    answers, god_number = parse_val_npf(val_path, dec_tbl)

    if not answers:
        raise ValueError(
            "已解密 val.npf，但未找到 #miyuki_chara_q 变量（可能尚未正式开始游戏）。"
        )

    raw_questions = None
    script_source = "内置中文题库"
    if game_dir:
        for npa_name in ("nss-1.npa", "nss.npa"):
            npa_file = game_dir / npa_name
            if npa_file.is_file():
                raw_questions = extract_questions_from_npa(npa_file, dec_tbl)
                if raw_questions:
                    script_source = f"游戏脚本 ({npa_name})"
                    break

    if not raw_questions:
        raw_questions = BUILTIN_QUESTIONS

    items = [
        QuestionItem(
            index=qnum,
            question=qtext,
            choices=choices,
            answer_index=answers.get(qnum, -1),
        )
        for qnum, qtext, choices in raw_questions
    ]

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return ParseResult(
        save_path=val_path,
        script_source=script_source,
        god_number=god_number,
        questions=items,
        elapsed_ms=elapsed_ms,
    )


UI_FONT_CSS = '"Segoe UI Variable", "Noto Sans SC", "Source Han Sans CN", "Microsoft YaHei UI"'
UI_FONT_FAMILY = "Noto Sans SC"


class _ACCENT_POLICY(ctypes.Structure):
    _fields_ = [
        ("AccentState", ctypes.c_int),
        ("AccentFlags", ctypes.c_int),
        ("GradientColor", ctypes.c_uint32),
        ("AnimationId", ctypes.c_int),
    ]


class _WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
    _fields_ = [
        ("Attribute", ctypes.c_int),
        ("Data", ctypes.POINTER(_ACCENT_POLICY)),
        ("SizeOfData", ctypes.c_size_t),
    ]


def enable_windows_white_glass(hwnd: int) -> None:
    if sys.platform != "win32":
        return
    try:
        user32 = ctypes.windll.user32
        dwmapi = ctypes.windll.dwmapi

        # Win11 圆角
        pref = ctypes.c_int(2)
        dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(hwnd),
            ctypes.c_int(33),
            ctypes.byref(pref),
            ctypes.sizeof(pref),
        )

        # DWM BlurBehind
        policy = _ACCENT_POLICY()
        policy.AccentState = 3
        policy.AccentFlags = 0
        policy.GradientColor = 0
        policy.AnimationId = 0

        data = _WINDOWCOMPOSITIONATTRIBDATA()
        data.Attribute = 19
        data.Data = ctypes.pointer(policy)
        data.SizeOfData = ctypes.sizeof(policy)

        user32.SetWindowCompositionAttribute(wintypes.HWND(hwnd), ctypes.byref(data))
    except Exception:
        pass


class WhiteGlassSurface(QFrame):

    def __init__(
        self,
        radius: int = 16,
        alpha: int = 76,
        hover_boost: int = 24,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._radius = radius
        self._alpha = alpha
        self._hover_boost = hover_boost
        self._hovered = False
        self._drop_active = False
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def set_drop_active(self, active: bool) -> None:
        if self._drop_active != active:
            self._drop_active = active
            self.update()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = QRectF(self.rect()).adjusted(0.6, 0.6, -0.6, -0.6)
        path = QPainterPath()
        path.addRoundedRect(rect, self._radius, self._radius)

        boost = (self._hover_boost if self._hovered else 0) + (42 if self._drop_active else 0)
        fill = QColor(255, 255, 255, min(215, self._alpha + boost))
        p.fillPath(path, fill)

        rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
        rim.setColorAt(0.0, QColor(255, 255, 255, 220 if self._drop_active else 185))
        rim.setColorAt(0.55, QColor(255, 255, 255, 95))
        rim.setColorAt(1.0, QColor(15, 23, 42, 26))
        p.setPen(QPen(QBrush(rim), 1.0))
        p.drawPath(path)


class GlassButton(QPushButton):
    def __init__(
        self,
        text: str,
        primary: bool = False,
        height: int = 34,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(text, parent)
        self._primary = primary
        self._hover = 0.0
        self._pressed = False
        self.setFixedHeight(height)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        font = QFont(UI_FONT_FAMILY, 9, QFont.Weight.Medium)
        font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        self.setFont(font)

        self._anim = QPropertyAnimation(self, b"hover_val", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _get_hover(self) -> float:
        return self._hover

    def _set_hover(self, v: float) -> None:
        self._hover = v
        self.update()

    hover_val = pyqtProperty(float, fget=_get_hover, fset=_set_hover)

    def enterEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(1.0)
        self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(0.0)
        self._anim.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        self._pressed = True
        self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._pressed = False
        self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        rect = QRectF(self.rect()).adjusted(0.6, 0.6, -0.6, -0.6)
        radius = rect.height() / 2.0
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)

        if self._primary:
            alpha = int(175 + 32 * self._hover - (24 if self._pressed else 0))
            p.fillPath(path, QColor(20, 24, 34, max(130, min(225, alpha))))
            rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
            rim.setColorAt(0.0, QColor(255, 255, 255, 115))
            rim.setColorAt(1.0, QColor(255, 255, 255, 35))
            p.setPen(QPen(QBrush(rim), 1.0))
            p.drawPath(path)
            p.setPen(QColor(255, 255, 255, 248))
        else:
            alpha = int(52 + 46 * self._hover - (20 if self._pressed else 0))
            p.fillPath(path, QColor(255, 255, 255, max(28, min(145, alpha))))
            rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
            rim.setColorAt(0.0, QColor(255, 255, 255, int(170 + 45 * self._hover)))
            rim.setColorAt(1.0, QColor(15, 23, 42, 28))
            p.setPen(QPen(QBrush(rim), 1.0))
            p.drawPath(path)
            p.setPen(QColor(15, 23, 42, 235))

        p.setFont(self.font())
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.text())


class ResizeCornerGrip(QWidget):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._dragging = False
        self._start_global = QPoint()
        self._start_size = None
        self._hovered = False
        self.setFixedSize(22, 22)
        self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            win = self.window()
            self._dragging = True
            self._start_global = event.globalPosition().toPoint()
            self._start_size = win.size()
            event.accept()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._dragging and self._start_size is not None:
            win = self.window()
            delta = event.globalPosition().toPoint() - self._start_global
            new_w = max(win.minimumWidth(), self._start_size.width() + delta.x())
            new_h = max(win.minimumHeight(), self._start_size.height() + delta.y())
            win.resize(new_w, new_h)
            event.accept()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._dragging = False
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        alpha = 185 if (self._hovered or self._dragging) else 95
        pen = QPen(QColor(15, 23, 42, alpha), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawLine(8, 17, 17, 8)
        p.drawLine(13, 17, 17, 13)


class QuestionCard(WhiteGlassSurface):
    def __init__(self, item: QuestionItem, parent: Optional[QWidget] = None) -> None:
        super().__init__(radius=14, alpha=48, hover_boost=22, parent=parent)
        self.item = item

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(9)

        top = QHBoxLayout()
        top.setSpacing(10)

        idx_lbl = QLabel(f"{item.index + 1:02d}")
        idx_lbl.setFixedWidth(22)
        idx_lbl.setStyleSheet(
            f"""
            QLabel {{
                color: rgba(15, 23, 42, 115);
                font-family: {UI_FONT_CSS};
                font-size: 12px;
                font-weight: 600;
                background: transparent;
            }}
            """
        )

        q_lbl = QLabel(item.question)
        q_lbl.setWordWrap(True)
        q_lbl.setStyleSheet(
            f"""
            QLabel {{
                color: rgba(15, 23, 42, 238);
                font-family: {UI_FONT_CSS};
                font-size: 13.5px;
                font-weight: 500;
                background: transparent;
            }}
            """
        )

        top.addWidget(idx_lbl, 0, Qt.AlignmentFlag.AlignTop)
        top.addWidget(q_lbl, 1)
        layout.addLayout(top)

        row = QHBoxLayout()
        row.setSpacing(8)
        for i, text in enumerate(item.choices):
            correct = i == item.answer_index
            pill = QLabel(f"{i + 1}. {text}")
            pill.setWordWrap(True)
            pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
            if correct:
                pill.setStyleSheet(
                    f"""
                    QLabel {{
                        color: rgba(255, 255, 255, 248);
                        background: rgba(20, 24, 34, 200);
                        border: 1px solid rgba(255, 255, 255, 90);
                        border-radius: 10px;
                        padding: 6px 10px;
                        font-family: {UI_FONT_CSS};
                        font-size: 12.5px;
                        font-weight: 500;
                    }}
                    """
                )
            else:
                pill.setStyleSheet(
                    f"""
                    QLabel {{
                        color: rgba(30, 41, 59, 150);
                        background: rgba(255, 255, 255, 55);
                        border: 1px solid rgba(255, 255, 255, 130);
                        border-radius: 10px;
                        padding: 6px 10px;
                        font-family: {UI_FONT_CSS};
                        font-size: 12px;
                    }}
                    """
                )
            row.addWidget(pill, 1)
        layout.addLayout(row)


class TotonoToolApp(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._drag_pos: Optional[QPoint] = None
        self._pinned = False
        self._cards: list[QuestionCard] = []
        self._last_result: Optional[ParseResult] = None

        self.setWindowTitle("TotonoTool")
        self._load_window_icon()
        self.resize(720, 620)
        self.setMinimumSize(420, 320)
        self.setAcceptDrops(True)

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self._build_ui()
        self._prefill_default_path()

    def _load_window_icon(self) -> None:
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
        ico = base / "totono.ico"
        if ico.is_file():
            self.setWindowIcon(QIcon(str(ico)))

    def showEvent(self, event) -> None:
        super().showEvent(event)
        enable_windows_white_glass(int(self.winId()))

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 14, 14)

        veil = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        veil.setColorAt(0.0, QColor(255, 255, 255, 46))
        veil.setColorAt(0.5, QColor(255, 255, 255, 30))
        veil.setColorAt(1.0, QColor(255, 255, 255, 40))
        p.fillPath(clip, veil)

        rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
        rim.setColorAt(0.0, QColor(255, 255, 255, 215))
        rim.setColorAt(0.5, QColor(255, 255, 255, 115))
        rim.setColorAt(1.0, QColor(15, 23, 42, 34))
        p.setPen(QPen(QBrush(rim), 1.0))
        p.drawPath(clip)

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 12, 18, 12)
        outer.setSpacing(12)

        bar = QHBoxLayout()
        bar.setSpacing(8)

        title = QLabel("TotonoTool")
        title.setStyleSheet(
            f"""
            QLabel {{
                color: rgba(15, 23, 42, 235);
                font-family: {UI_FONT_CSS};
                font-size: 14px;
                font-weight: 600;
                letter-spacing: 0.4px;
                background: transparent;
            }}
            """
        )

        self.pin_btn = QPushButton("置顶")
        self.pin_btn.setCheckable(True)
        self.pin_btn.setFixedHeight(26)
        self.pin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pin_btn.clicked.connect(self._toggle_pin)
        self.pin_btn.setStyleSheet(self._ctrl_style(active=False))

        min_btn = QPushButton("—")
        min_btn.setFixedSize(26, 26)
        min_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        min_btn.clicked.connect(self.showMinimized)
        min_btn.setStyleSheet(self._ctrl_style())

        close_btn = QPushButton("✕")
        close_btn.setFixedSize(26, 26)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.close)
        close_btn.setStyleSheet(self._ctrl_style(is_close=True))

        bar.addWidget(title)
        bar.addStretch()
        bar.addWidget(self.pin_btn)
        bar.addWidget(min_btn)
        bar.addWidget(close_btn)
        outer.addLayout(bar)

        self.input_bar = WhiteGlassSurface(radius=20, alpha=52, hover_boost=16)
        ib = QHBoxLayout(self.input_bar)
        ib.setContentsMargins(14, 7, 8, 7)
        ib.setSpacing(8)

        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText("拖入或选择存档 / 游戏文件夹")
        self.path_edit.setFixedHeight(34)
        self.path_edit.returnPressed.connect(self._run_parse)
        self.path_edit.setStyleSheet(
            f"""
            QLineEdit {{
                color: rgba(15, 23, 42, 235);
                background: transparent;
                border: none;
                padding: 0px 4px;
                font-family: {UI_FONT_CSS};
                font-size: 12.5px;
                selection-background-color: rgba(20, 24, 34, 45);
            }}
            """
        )

        browse_btn = GlassButton("浏览", primary=False, height=32)
        browse_btn.setFixedWidth(64)
        browse_btn.clicked.connect(self._browse_folder)

        self.start_btn = GlassButton("解析", primary=True, height=32)
        self.start_btn.setFixedWidth(76)
        self.start_btn.clicked.connect(self._run_parse)

        ib.addWidget(self.path_edit, 1)
        ib.addWidget(browse_btn)
        ib.addWidget(self.start_btn)
        outer.addWidget(self.input_bar)

        self.error_lbl = QLabel()
        self.error_lbl.setVisible(False)
        self.error_lbl.setStyleSheet(
            f"""
            QLabel {{
                color: rgba(185, 28, 28, 235);
                font-family: {UI_FONT_CSS};
                font-size: 12px;
                padding-left: 6px;
                background: transparent;
            }}
            """
        )
        outer.addWidget(self.error_lbl)

        self.result_bar = WhiteGlassSurface(radius=16, alpha=46, hover_boost=14)
        rb = QHBoxLayout(self.result_bar)
        rb.setContentsMargins(10, 6, 10, 6)
        rb.setSpacing(10)

        self.god_btn = GlassButton("神明号码  —", primary=False, height=30)
        self.god_btn.setMinimumWidth(164)
        self.god_btn.setToolTip("点击复制")
        self.god_btn.clicked.connect(self._copy_god_number)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("筛选题目或选项...")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setFixedHeight(30)
        self.search_edit.textChanged.connect(self._filter_cards)
        self.search_edit.setStyleSheet(
            f"""
            QLineEdit {{
                color: rgba(15, 23, 42, 235);
                background: rgba(255, 255, 255, 78);
                border: 1px solid rgba(255, 255, 255, 165);
                border-radius: 15px;
                padding: 0px 12px;
                font-family: {UI_FONT_CSS};
                font-size: 12px;
            }}
            QLineEdit:focus {{
                background: rgba(255, 255, 255, 135);
                border: 1px solid rgba(20, 24, 34, 80);
            }}
            """
        )

        rb.addWidget(self.god_btn)
        rb.addWidget(self.search_edit, 1)
        self.result_bar.setVisible(False)
        outer.addWidget(self.result_bar)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setStyleSheet(
            """
            QScrollArea { background: transparent; border: none; }
            QScrollArea > QWidget > QWidget { background: transparent; }
            QScrollBar:vertical {
                background: transparent;
                width: 6px;
                margin: 4px 0px;
            }
            QScrollBar::handle:vertical {
                background: rgba(15, 23, 42, 55);
                min-height: 36px;
                border-radius: 3px;
            }
            QScrollBar::handle:vertical:hover {
                background: rgba(15, 23, 42, 105);
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
            """
        )

        self.list_container = QWidget()
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(0, 2, 4, 6)
        self.list_layout.setSpacing(8)
        self.list_layout.addStretch()

        self.scroll.setWidget(self.list_container)
        outer.addWidget(self.scroll, 1)

        grip_row = QHBoxLayout()
        grip_row.setContentsMargins(0, 0, 0, 0)
        grip_row.addStretch()
        grip = ResizeCornerGrip(self)
        grip_row.addWidget(grip, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom)
        outer.addLayout(grip_row)

    @staticmethod
    def _ctrl_style(active: bool = False, is_close: bool = False) -> str:
        if active:
            return f"""
                QPushButton {{
                    color: rgba(255, 255, 255, 248);
                    background: rgba(20, 24, 34, 195);
                    border: 1px solid rgba(255, 255, 255, 100);
                    border-radius: 13px;
                    padding: 0px 10px;
                    font-family: {UI_FONT_CSS};
                    font-size: 11px;
                    font-weight: 500;
                }}
            """
        hover_bg = "rgba(220, 38, 38, 190)" if is_close else "rgba(255, 255, 255, 145)"
        hover_fg = "rgba(255, 255, 255, 255)" if is_close else "rgba(15, 23, 42, 245)"
        return f"""
            QPushButton {{
                color: rgba(15, 23, 42, 195);
                background: rgba(255, 255, 255, 78);
                border: 1px solid rgba(255, 255, 255, 165);
                border-radius: 13px;
                padding: 0px 8px;
                font-family: {UI_FONT_CSS};
                font-size: 11px;
                font-weight: 500;
            }}
            QPushButton:hover {{
                color: {hover_fg};
                background: {hover_bg};
                border: 1px solid rgba(255, 255, 255, 210);
            }}
        """

    def _prefill_default_path(self) -> None:
        default_save = detect_default_save_dir()
        if default_save:
            self.path_edit.setText(str(default_save))
        else:
            app_dir = (
                Path(sys.executable).resolve().parent
                if getattr(sys, "frozen", False)
                else Path(__file__).resolve().parent
            )
            for cand in (app_dir, app_dir.parent):
                if (cand / "totono.exe").is_file():
                    self.path_edit.setText(str(cand))
                    break

    def _browse_folder(self) -> None:
        start_dir = self.path_edit.text().strip() or str(Path.home())
        folder = QFileDialog.getExistingDirectory(self, "选择存档或游戏文件夹", start_dir)
        if folder:
            self.path_edit.setText(folder)

    def _toggle_pin(self) -> None:
        self._pinned = self.pin_btn.isChecked()
        self.pin_btn.setStyleSheet(self._ctrl_style(active=self._pinned))
        flags = self.windowFlags()
        if self._pinned:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        else:
            flags &= ~Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.show()
        enable_windows_white_glass(int(self.winId()))

    def _copy_god_number(self) -> None:
        if self._last_result and self._last_result.god_number is not None:
            num = str(self._last_result.god_number)
            QApplication.clipboard().setText(num)
            self.god_btn.setText("已复制")
            QTimer.singleShot(1200, lambda: self.god_btn.setText(f"神明号码  {num}"))

    def _run_parse(self) -> None:
        try:
            result = resolve_and_parse(self.path_edit.text())
        except Exception as exc:
            self.error_lbl.setText(str(exc).splitlines()[0])
            self.error_lbl.setVisible(True)
            return

        self.error_lbl.setVisible(False)
        self._last_result = result

        god_str = str(result.god_number) if result.god_number is not None else "—"
        self.god_btn.setText(f"神明号码  {god_str}")
        self.result_bar.setVisible(True)

        while self.list_layout.count():
            child = self.list_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        self._cards.clear()

        for item in result.questions:
            card = QuestionCard(item)
            self._cards.append(card)
            self.list_layout.addWidget(card)
        self.list_layout.addStretch()

        self.search_edit.clear()

    def _filter_cards(self, text: str) -> None:
        kw = text.strip().lower()
        for card in self._cards:
            if not kw:
                card.setVisible(True)
                continue
            haystack = (
                f"{card.item.index + 1:02d} {card.item.question} "
                f"{' '.join(card.item.choices)}"
            ).lower()
            card.setVisible(kw in haystack)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < 48:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.input_bar.set_drop_active(True)

    def dragLeaveEvent(self, event) -> None:
        self.input_bar.set_drop_active(False)

    def dropEvent(self, event: QDropEvent) -> None:
        self.input_bar.set_drop_active(False)
        urls = event.mimeData().urls()
        if urls:
            local_path = urls[0].toLocalFile()
            if local_path:
                self.path_edit.setText(local_path)
                self._run_parse()


def main() -> None:
    app = QApplication(sys.argv)
    base_font = QFont(UI_FONT_FAMILY, 10)
    base_font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    app.setFont(base_font)
    win = TotonoToolApp()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
