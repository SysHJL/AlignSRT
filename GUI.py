# -*- coding: utf-8 -*-
"""
字幕打轴 GUI
动效参考: guanmo-ai/ui-moments (翻转沙漏 / 对勾扩散)
依赖: pip install tkinterdnd2 Pillow  (均可降级)
"""
import os
import sys
import queue
import signal
import threading
import subprocess
import tkinter as tk
import tkinter.font as tkfont
from tkinter import Image, ttk, filedialog, messagebox, scrolledtext

try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    HAS_DND = True
except ImportError:
    HAS_DND = False
    TkinterDnD = tk.Tk

try:
    from PIL import ImageGrab, ImageFilter, ImageTk
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

# ------------------------------------------------------------------
BG = "#0A0A0C"
CARD = "#141417"
CARD_HI = "#1C1C20"
BORDER = "#26262C"
TXT = "#F5F5F7"
TXT2 = "#98989F"
TXT3 = "#6E6E76"
PRI = "#3B6FF5"
PRI_H = "#5C87FF"
OK = "#30D158"

PAGE = 28
GAP = 20
GAP_S = 12
PAD = 20

FONT_STACK = (
    "Plus Jakarta Sans", "Inter", "Segoe UI Variable", "Segoe UI",
    "Microsoft YaHei", "PingFang SC", "HarmonyOS Sans SC", "Noto Sans SC",
    "WenQuanYi Micro Hei", "sans-serif",
)
F_UI = (FONT_STACK, 10)
F_LABEL = (FONT_STACK, 9)
F_TITLE = (FONT_STACK, 14, "bold")
F_HEAD = (FONT_STACK, 22, "bold")
F_SUB = (FONT_STACK, 11)
F_BTN = (FONT_STACK, 10, "bold")
F_LOG = None

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(SCRIPT_DIR, "tool.py")
MODEL_DIR = os.path.join(SCRIPT_DIR, "models")


def resolve_log_font():
    families = set(tkfont.families())
    for name in ("HarmonyOS Sans", "HarmonyOS Sans Light", "Microsoft YaHei UI", "Segoe UI"):
        if name in families:
            return (name, 9)
    return ("TkDefaultFont", 9)


def ease_out_cubic(t):
    return 1 - (1 - t) ** 3


def lerp(a, b, t):
    return a + (b - a) * t


def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v))) for v in rgb)


def lerp_color(c1, c2, t):
    r1, g1, b1 = hex_to_rgb(c1)
    r2, g2, b2 = hex_to_rgb(c2)
    return rgb_to_hex((lerp(r1, r2, t), lerp(g1, g2, t), lerp(b1, b2, t)))


def rounded_rect_points(x1, y1, x2, y2, r):
    r = min(r, (x2 - x1) / 2, (y2 - y1) / 2)
    return [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2,
        x1 + r, y2, x1, y2, x1, y2 - r,
        x1, y1 + r, x1, y1
    ]


def draw_icon(canvas, kind, x, y, size, color):
    s = size
    if kind == "audio":
        for i, dx in enumerate((0.22, 0.42, 0.62, 0.82)):
            h = 0.55 if i in (1, 3) else 0.35
            cx = x + s * dx
            canvas.create_line(cx, y + s * (0.5 - h / 2),
                               cx, y + s * (0.5 + h / 2),
                               fill=color, width=1.5, capstyle="round")
    elif kind == "doc":
        canvas.create_rectangle(x + s * 0.2, y + s * 0.15,
                                x + s * 0.8, y + s * 0.85,
                                outline=color, width=1.5)
        for dy in (0.35, 0.5, 0.65):
            canvas.create_line(x + s * 0.32, y + s * dy,
                               x + s * 0.68, y + s * dy,
                               fill=color, width=1.5, capstyle="round")
    elif kind == "save":
        canvas.create_line(x + s * 0.2, y + s * 0.2, x + s * 0.8, y + s * 0.2,
                           fill=color, width=1.5, capstyle="round")
        canvas.create_line(x + s * 0.2, y + s * 0.2, x + s * 0.2, y + s * 0.75,
                           fill=color, width=1.5, capstyle="round")
        canvas.create_line(x + s * 0.8, y + s * 0.2, x + s * 0.8, y + s * 0.75,
                           fill=color, width=1.5, capstyle="round")
        canvas.create_line(x + s * 0.2, y + s * 0.75, x + s * 0.35, y + s * 0.75,
                           fill=color, width=1.5, capstyle="round")
        canvas.create_line(x + s * 0.65, y + s * 0.75, x + s * 0.8, y + s * 0.75,
                           fill=color, width=1.5, capstyle="round")
        canvas.create_line(x + s * 0.5, y + s * 0.35, x + s * 0.5, y + s * 0.65,
                           fill=color, width=1.5, capstyle="round")
        canvas.create_line(x + s * 0.5, y + s * 0.65, x + s * 0.35, y + s * 0.52,
                           fill=color, width=1.5, capstyle="round")
        canvas.create_line(x + s * 0.5, y + s * 0.65, x + s * 0.65, y + s * 0.52,
                           fill=color, width=1.5, capstyle="round")


class Card(tk.Frame):
    def __init__(self, parent, bg=CARD, radius=14, padx=PAD, pady=PAD):
        super().__init__(parent, bg=BG, highlightthickness=0, bd=0)
        self.card_bg = bg
        self.radius = radius
        self.bg_canvas = tk.Canvas(self, bg=BG, highlightthickness=0, bd=0)
        self.bg_canvas.place(x=0, y=0, relwidth=1, relheight=1)
        self.body = tk.Frame(self, bg=bg)
        self.body.pack(fill="both", expand=True, padx=padx, pady=pady)
        self.bind("<Configure>", self._redraw)

    def _redraw(self, event=None):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4 or h < 4:
            return
        self.bg_canvas.delete("all")
        pts = rounded_rect_points(0, 0, w, h, self.radius)
        self.bg_canvas.create_polygon(pts, smooth=True, fill=self.card_bg, outline="")


class RoundButton(tk.Canvas):
    def __init__(self, parent, text, bg, fg, command, radius=9, height=36, padx=20):
        f = tkfont.Font(font=F_BTN)
        w = f.measure(text) + padx * 2
        super().__init__(parent, width=w, height=height,
                         bg=parent.cget("bg"), highlightthickness=0, bd=0,
                         cursor="hand2")
        self.base_bg = bg
        self.fg = fg
        self.command = command
        self.radius = radius
        self.text = text
        self.w = w
        self.h = height
        self._state = "normal"
        self._hover = False
        self._anim_id = None
        self._draw()
        self.bind("<Button-1>", self._on_click)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

    def _draw(self, bg=None):
        bg = bg or self.base_bg
        self.delete("all")
        pts = rounded_rect_points(0, 0, self.w, self.h, self.radius)
        self.create_polygon(pts, smooth=True, fill=bg, outline="")
        fg = TXT3 if self._state == "disabled" else self.fg
        self.create_text(self.w / 2, self.h / 2, text=self.text,
                         font=F_BTN, fill=fg)

    def _on_click(self, e):
        if self._state == "normal":
            self.command()

    def _on_enter(self, e):
        if self._state != "normal":
            return
        self._hover = True
        target = PRI_H if self.base_bg == PRI else CARD_HI
        self._animate(target)

    def _on_leave(self, e):
        self._hover = False
        if self._state != "normal":
            return
        self._animate(self.base_bg)

    def _animate(self, target):
        if self._anim_id:
            try:
                self.after_cancel(self._anim_id)
            except Exception:
                pass
        current = self.base_bg
        if self._hover:
            current = PRI_H if self.base_bg == PRI else CARD_HI
        steps = 8
        cur = [0]

        def step():
            if cur[0] > steps:
                self._draw(target)
                self._anim_id = None
                return
            t = ease_out_cubic(cur[0] / steps)
            c = lerp_color(current, target, t)
            self._draw(c)
            cur[0] += 1
            self._anim_id = self.after(16, step)
        step()

    def configure(self, **kwargs):
        if "state" in kwargs:
            self._state = kwargs.pop("state")
            if self._state == "disabled":
                self._draw(bg=BORDER)
            else:
                self._draw()
        if kwargs:
            super().configure(**kwargs)


class UnderlineField(tk.Frame):
    def __init__(self, parent, label, icon_kind, on_browse):
        super().__init__(parent, bg=CARD)
        self.var = tk.StringVar()
        row = tk.Frame(self, bg=CARD)
        row.pack(fill="x")

        icon_size = 20
        self.icon = tk.Canvas(row, width=icon_size, height=icon_size,
                              bg=CARD, highlightthickness=0, bd=0)
        self.icon.pack(side="left", padx=(0, 12))
        draw_icon(self.icon, icon_kind, 0, 0, icon_size, TXT3)

        tk.Label(row, text=label, font=F_LABEL, fg=TXT2, bg=CARD,
                 width=6, anchor="w").pack(side="left")

        self.entry = tk.Entry(row, textvariable=self.var, font=F_UI,
                              bg=CARD, fg=TXT, insertbackground=TXT,
                              relief="flat", bd=0, highlightthickness=0)
        self.entry.pack(side="left", fill="x", expand=True, padx=(8, 8), ipady=4)

        self.browse_btn = tk.Label(row, text="浏览", font=F_LABEL, fg=TXT3,
                                   bg=CARD, cursor="hand2", padx=8, pady=4)
        self.browse_btn.pack(side="left")
        self.browse_btn.bind("<Button-1>", lambda e: on_browse())
        self.browse_btn.bind("<Enter>", lambda e: self.browse_btn.configure(fg=TXT))
        self.browse_btn.bind("<Leave>", lambda e: self.browse_btn.configure(fg=TXT3))

        self.line = tk.Frame(self, bg=BORDER, height=1)
        self.line.pack(fill="x", pady=(8, 0))

        self.entry.bind("<FocusIn>", lambda e: self.line.configure(bg=PRI))
        self.entry.bind("<FocusOut>", lambda e: self.line.configure(bg=BORDER))

    def get(self):
        return self.var.get()

    def set(self, path):
        if path:
            self.var.set(path)


def pick_audio():
    return filedialog.askopenfilename(
        title="选择音频",
        filetypes=[("音频 / 视频",
                    "*.mp3 *.wav *.m4a *.flac *.aac *.ogg *.mp4 *.mkv *.mov"),
                   ("全部文件", "*.*")])


def pick_script():
    return filedialog.askopenfilename(
        title="选择字幕稿",
        filetypes=[("文本", "*.txt"), ("全部文件", "*.*")])


class App:
    def __init__(self, master):
        global F_LOG
        self.master = master
        self.proc = None
        self.q = queue.Queue()
        self._overlay = None
        self._bg_photo = None
        self._overlay_visible = False
        self._sand_progress = 0.0
        self._sand_dir = 1
        self._sand_after = None
        self._check_anim = {"arc": 0.0, "check": 0.0, "after": None}
        self._pending_open = None

        F_LOG = resolve_log_font()

        m = master
        m.title("字幕打轴")
        m.configure(bg=BG)
        m.geometry("860x660")
        m.minsize(760, 600)

        self._build()
        self._poll()

    def _build(self):
        root = tk.Frame(self.master, bg=BG)
        root.pack(fill="both", expand=True, padx=PAGE, pady=PAGE)

        head = tk.Frame(root, bg=BG)
        head.pack(fill="x", pady=(0, GAP))
        tk.Label(head, text="字幕打轴", font=F_HEAD, fg=TXT, bg=BG).pack(side="left")
        tk.Label(head, text="faster-whisper 词级对齐  ·  拖入文件即可开始",
                 font=F_SUB, fg=TXT3, bg=BG).pack(side="left", padx=(16, 0), pady=(6, 0))

        self.card_inputs = Card(root)
        self.card_inputs.pack(fill="x", pady=(0, GAP))

        self.audio_field = UnderlineField(
            self.card_inputs.body, "音频", "audio",
            lambda: self._set_var(self.audio_field, pick_audio()))
        self.audio_field.pack(fill="x", pady=(0, GAP_S))

        self.text_field = UnderlineField(
            self.card_inputs.body, "字幕", "doc",
            lambda: self._set_var(self.text_field, pick_script()))
        self.text_field.pack(fill="x", pady=(0, GAP_S))

        self.out_field = UnderlineField(
            self.card_inputs.body, "输出", "save", self._pick_out)
        self.out_field.pack(fill="x")

        btn_row = tk.Frame(root, bg=BG)
        btn_row.pack(fill="x", pady=(0, GAP))

        self.run_btn = RoundButton(btn_row, "开始打轴", PRI, "#FFFFFF", self._run)
        self.run_btn.pack(side="left")

        self.stop_btn = RoundButton(btn_row, "停止", CARD, TXT2, self._stop)
        self.stop_btn.pack(side="left", padx=(GAP_S, 0))
        self.stop_btn.configure(state="disabled")

        RoundButton(btn_row, "清空日志", CARD, TXT2, self._clear).pack(
            side="left", padx=(GAP_S, 0))
        RoundButton(btn_row, "打开目录", CARD, TXT2, self._open_dir).pack(
            side="left", padx=(GAP_S, 0))

        self.card_log = Card(root)
        self.card_log.pack(fill="both", expand=True)

        log_head = tk.Frame(self.card_log.body, bg=CARD)
        log_head.pack(fill="x", pady=(0, GAP_S))
        tk.Label(log_head, text="运行日志", font=F_TITLE, fg=TXT, bg=CARD).pack(side="left")

        self.view = scrolledtext.ScrolledText(
            self.card_log.body, font=F_LOG, bg=CARD, fg=TXT2,
            insertbackground=TXT2, relief="flat", bd=0,
            highlightthickness=0, wrap="word", padx=0, pady=0)
        self.view.pack(fill="both", expand=True)

        if HAS_DND:
            self._setup_dnd()
        else:
            self._log("[提示] 未安装 tkinterdnd2，拖放不可用")

        self._log("就绪。模型缓存目录：%s" % MODEL_DIR)
        if not os.path.isfile(TOOL):
            self._log("[警告] 同级未找到 tool.py：%s" % TOOL)

    def _set_var(self, field, path):
        if path:
            field.set(path)

    def _pick_out(self):
        base = os.path.splitext(os.path.basename(self.audio_field.get()))[0]
        path = filedialog.asksaveasfilename(
            title="输出 SRT", defaultextension=".srt",
            initialfile=base or "output",
            filetypes=[("SRT 字幕", "*.srt"), ("全部文件", "*.*")])
        if path:
            self.out_field.set(path)

    def _setup_dnd(self):
        for field in (self.audio_field, self.text_field, self.out_field):
            try:
                field.entry.drop_target_register(DND_FILES)
                field.entry.dnd_bind('<<Drop>>',
                                     lambda e, f=field: self._on_drop(e, f))
            except Exception:
                pass

    def _on_drop(self, event, field):
        try:
            paths = self.master.tk.splitlist(event.data)
        except Exception:
            paths = [event.data]
        if paths:
            field.set(paths[0])

    def _log(self, msg):
        self.view.insert("end", msg.rstrip() + "\n")
        self.view.see("end")

    def _clear(self):
        self.view.delete("1.0", "end")

    def _open_dir(self):
        d = os.path.dirname(self.out_field.get().strip()) or SCRIPT_DIR
        if os.path.isdir(d):
            try:
                os.startfile(d)
            except Exception:
                pass

    def _build_cmd(self):
        cmd = [sys.executable, TOOL,
               self.audio_field.get().strip(),
               self.text_field.get().strip()]
        out = self.out_field.get().strip()
        if out:
            cmd += ["-o", out]
        return cmd

    def _run(self):
        if self.proc:
            return
        a = self.audio_field.get().strip()
        t = self.text_field.get().strip()
        if not (a and t):
            messagebox.showwarning("缺参数", "音频和字幕稿都要选")
            return
        if not os.path.isfile(TOOL):
            messagebox.showerror("找不到工具",
                                 "请把 GUI.py 与 tool.py 放在同一目录：\n%s" % TOOL)
            return
        out = self.out_field.get().strip()
        if out and os.path.exists(out):
            if not messagebox.askyesno("覆盖", "输出文件已存在，覆盖它？"):
                return

        cmd = self._build_cmd()
        self._log("$ " + " ".join('"%s"' % c if " " in c else c for c in cmd))
        try:
            self.proc = subprocess.Popen(
                cmd, cwd=SCRIPT_DIR,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        except Exception as e:
            messagebox.showerror("启动失败", str(e))
            return
        self.run_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self._show_overlay()
        threading.Thread(target=self._reader, args=(self.proc,), daemon=True).start()

    def _reader(self, proc):
        for line in iter(proc.stdout.readline, ""):
            if line:
                self.q.put(line)
        proc.wait()
        self.q.put(("__done__", proc.returncode))

    def _poll(self):
        try:
            while True:
                item = self.q.get_nowait()
                if isinstance(item, tuple) and item[0] == "__done__":
                    self._done(item[1])
                else:
                    self._log(item)
        except queue.Empty:
            pass
        self.master.after(60, self._poll)

    def _done(self, code):
        self.proc = None
        self.run_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self._log("[完成] 退出码 %s" % code)
        # 等对号播完再问要不要打开，不打断动画
        if code == 0:
            out = self.out_field.get().strip()
            if out and os.path.exists(out):
                self._pending_open = out
        self._show_checkmark()

    def _stop(self):
        if not self.proc:
            return
        try:
            if sys.platform == "win32":
                self.proc.send_signal(signal.CTRL_BREAK_EVENT)
            else:
                self.proc.terminate()
        except Exception:
            pass
        try:
            self.proc.kill()
        except Exception:
            pass
        self.proc = None
        self.run_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self._log("[停止] 已终止子进程")
        self._show_checkmark()

    # ------------------------------------------------------------------
    # 覆盖层
    # ------------------------------------------------------------------
    def _overlay_rect(self):
        self.master.update_idletasks()
        w = self.master.winfo_width()
        log_top = self.card_log.winfo_rooty() - self.master.winfo_rooty()
        return 0, 0, w, log_top

    def _show_overlay(self):
        if self._overlay_visible:
            return
        x, y, w, h = self._overlay_rect()
        if w <= 0 or h <= 0:
            return
        if self._overlay is None:
            self._overlay = tk.Canvas(self.master, bg=BG,
                                       highlightthickness=0, bd=0)
        self._overlay.place(x=x, y=y, width=w, height=h)
        # Canvas 重写了 lift → tag_raise，必须用 Misc 的 tkraise 或 raw tk.call
        try:
            self._overlay.tk.call("raise", self._overlay._w)
        except Exception:
            pass
        self._overlay.update_idletasks()

        self._draw_blur_bg(x, y, w, h)
        self._overlay_visible = True
        self._sand_progress = 0.0
        self._sand_dir = 1
        self._draw_sandglass()

    def _draw_blur_bg(self, x, y, w, h):
        if HAS_PIL:
            try:
                sx = self.master.winfo_rootx() + x
                sy = self.master.winfo_rooty() + y
                shot = ImageGrab.grab(bbox=(sx, sy, sx + w, sy + h))
                blur = shot.filter(ImageFilter.GaussianBlur(radius=20))
                dim = Image.new("RGBA", blur.size, (10, 10, 12, 180))
                blur = Image.alpha_composite(blur.convert("RGBA"), dim).convert("RGB")
                self._bg_photo = ImageTk.PhotoImage(blur)
                self._overlay.delete("bg")
                self._overlay.create_image(0, 0, anchor="nw",
                                            image=self._bg_photo, tags="bg")
                return
            except Exception:
                pass
        self._overlay.delete("bg")
        self._overlay.create_rectangle(0, 0, w, h, fill="#060608",
                                        outline="", tags="bg")

    # ---------------- 沙漏 ----------------
    def _draw_sandglass(self):
        if not self._overlay_visible or self._overlay is None:
            return
        self._overlay.delete("sand")
        w = self._overlay.winfo_width()
        h = self._overlay.winfo_height()
        if w <= 0 or h <= 0:
            return

        cx, cy = w // 2, h // 2
        grid = 9
        size = min(w, h) * 0.42
        cell = size / grid
        ox = cx - size / 2
        oy = cy - size / 2
        p = self._sand_progress

        sand_color = "#F0C674"
        empty_color = "#2A2A30"

        # 沙漏形状：half_width = abs(r - 4)
        # r=0 宽9，r=4 宽1（腰），r=8 宽9
        for r in range(grid):
            half = abs(r - 4)
            for c in range(4 - half, 4 + half + 1):
                x = ox + c * cell + cell / 2
                y = oy + r * cell + cell / 2
                dot_r = cell * 0.32

                if r < 4:
                    # 上半：随 p 增大，从腰部开始变空
                    threshold = (4 - r - 0.5) / 4.0
                    has_sand = p < threshold
                elif r > 4:
                    # 下半：随 p 增大，从腰部开始填满
                    threshold = (r - 4 - 0.5) / 4.0
                    has_sand = p > threshold
                else:
                    # 腰部：p < 0.5 时沙子还在上半
                    has_sand = p < 0.5

                color = sand_color if has_sand else empty_color
                self._overlay.create_oval(x - dot_r, y - dot_r,
                                           x + dot_r, y + dot_r,
                                           fill=color, outline="", tags="sand")

        # 推进：下落慢（0.015/帧），翻转快（-0.05/帧）
        if self._sand_dir == 1:
            self._sand_progress += 0.015
            if self._sand_progress >= 1.0:
                self._sand_progress = 1.0
                self._sand_dir = -1
                self._sand_after = self.master.after(200, self._draw_sandglass)
                return
        else:
            self._sand_progress -= 0.05
            if self._sand_progress <= 0.0:
                self._sand_progress = 0.0
                self._sand_dir = 1

        self._sand_after = self.master.after(16, self._draw_sandglass)

    def _stop_sand(self):
        if self._sand_after:
            try:
                self.master.after_cancel(self._sand_after)
            except Exception:
                pass
            self._sand_after = None

    # ---------------- 对号 ----------------
    def _show_checkmark(self):
        self._stop_sand()
        if not self._overlay_visible:
            self._show_overlay()
            self._stop_sand()
        if self._overlay is None:
            return
        self._overlay.delete("sand")
        self._check_anim = {"arc": 0.0, "check": 0.0, "after": None}
        self._draw_checkmark_frame()

    def _draw_checkmark_frame(self):
        if not self._overlay_visible or self._overlay is None:
            return
        w = self._overlay.winfo_width()
        h = self._overlay.winfo_height()
        if w <= 0 or h <= 0:
            return

        self._overlay.delete("check")
        cx, cy = w // 2, h // 2
        r = min(w, h) // 7
        stroke = max(3, r // 9)

        arc_p = self._check_anim["arc"]
        check_p = self._check_anim["check"]

        if arc_p >= 1.0:
            self._overlay.create_oval(cx - r, cy - r, cx + r, cy + r,
                                      outline=OK, width=stroke, tags="check")
        elif arc_p > 0:
            extent = 360 * ease_out_cubic(arc_p)
            self._overlay.create_arc(cx - r, cy - r, cx + r, cy + r,
                                      start=90, extent=-extent,
                                      style="arc", outline=OK,
                                      width=stroke, tags="check")

        if check_p > 0:
            p1 = (cx - r * 0.35, cy + r * 0.05)
            p2 = (cx - r * 0.05, cy + r * 0.35)
            p3 = (cx + r * 0.45, cy - r * 0.25)
            half = 0.4
            if check_p <= half:
                t = ease_out_cubic(check_p / half)
                x = lerp(p1[0], p2[0], t)
                y = lerp(p1[1], p2[1], t)
                self._overlay.create_line(*p1, x, y, fill=OK,
                                           width=stroke, capstyle="round",
                                           tags="check")
            else:
                self._overlay.create_line(*p1, *p2, fill=OK,
                                           width=stroke, capstyle="round",
                                           tags="check")
                t = ease_out_cubic((check_p - half) / (1 - half))
                x = lerp(p2[0], p3[0], t)
                y = lerp(p2[1], p3[1], t)
                self._overlay.create_line(*p2, x, y, fill=OK,
                                           width=stroke, capstyle="round",
                                           tags="check")

        a = self._check_anim
        if a["arc"] < 1.0:
            a["arc"] = min(1.0, a["arc"] + 0.06)
        elif a["check"] < 1.0:
            a["check"] = min(1.0, a["check"] + 0.05)

        if a["arc"] < 1.0 or a["check"] < 1.0:
            a["after"] = self.master.after(20, self._draw_checkmark_frame)
        else:
            self.master.after(1000, self._hide_overlay)

    def _hide_overlay(self):
        self._stop_sand()
        if self._check_anim.get("after"):
            try:
                self.master.after_cancel(self._check_anim["after"])
            except Exception:
                pass
        if self._overlay:
            self._overlay.place_forget()
        self._overlay_visible = False
        self._check_anim = {"arc": 0.0, "check": 0.0, "after": None}
        # 对号播完、覆盖层隐藏后再问
        if self._pending_open:
            out = self._pending_open
            self._pending_open = None
            if messagebox.askyesno("完成",
                                   "字幕已生成：\n%s\n\n现在打开它吗？" % out):
                try:
                    os.startfile(out)
                except Exception:
                    pass


if __name__ == "__main__":
    root = TkinterDnD.Tk() if HAS_DND else tk.Tk()
    try:
        ttk.Style().theme_use("vista")
    except Exception:
        pass
    App(root)
    root.mainloop()