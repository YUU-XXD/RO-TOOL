#Requires: pip install mss opencv-python pillow keyboard pyautogui

import tkinter as tk
from tkinter import messagebox
import threading
import time
import os
import json
import mss
import cv2
import numpy as np
import pyautogui
import keyboard
import winsound
import ctypes

pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
TEMPLATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "buy_template.png")
BACK_TEMPLATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "back_template.png")


class ExchangeSniper:
    def __init__(self):
        self.running = False
        self.config = {
            "item_pos": None,
            "search_region": None,
            "click_delay": 50,
            "check_delay": 80,
            "confidence": 80,
        }
        self.attempts = 0
        self.successes = 0
        self.template = None
        self.template_gray = None
        self.back_template = None
        self.back_template_gray = None

        self.load_config()
        self.setup_gui()
        self.setup_hotkeys()

    # ────────── 設定讀寫 ──────────

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    self.config.update(json.load(f))
            except Exception:
                pass
        if os.path.exists(TEMPLATE_FILE):
            try:
                img = cv2.imdecode(np.fromfile(TEMPLATE_FILE, dtype=np.uint8), cv2.IMREAD_COLOR)
                if img is not None:
                    self.template = img
                    self.template_gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            except Exception:
                pass
        if os.path.exists(BACK_TEMPLATE_FILE):
            try:
                img = cv2.imdecode(np.fromfile(BACK_TEMPLATE_FILE, dtype=np.uint8), cv2.IMREAD_COLOR)
                if img is not None:
                    self.back_template = img
                    self.back_template_gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            except Exception:
                pass

    def save_config(self):
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(self.config, f, ensure_ascii=False, indent=2)

    # ────────── GUI ──────────

    def setup_gui(self):
        self.root = tk.Tk()
        self.root.title("RO 交易所搶購")
        self.root.geometry("400x560")
        self.root.resizable(False, False)
        self.root.configure(bg="#1a1a2e")
        self.root.attributes("-topmost", True)

        # 標題
        tk.Label(self.root, text="⚔  RO 交易所搶購",
                 font=("Microsoft YaHei UI", 15, "bold"),
                 bg="#1a1a2e", fg="#e94560").pack(pady=(14, 6))

        # 狀態列
        status_bg = tk.Frame(self.root, bg="#0f3460", height=36)
        status_bg.pack(fill="x", padx=14)
        status_bg.pack_propagate(False)
        self.status_var = tk.StringVar(value="⏸  待機中")
        self.status_lbl = tk.Label(status_bg, textvariable=self.status_var,
                                   font=("Microsoft YaHei UI", 11, "bold"),
                                   bg="#0f3460", fg="#4ecca3")
        self.status_lbl.pack(expand=True)

        # 計數器
        cnt = tk.Frame(self.root, bg="#1a1a2e")
        cnt.pack(fill="x", padx=14, pady=8)
        for col, label, var_name, color in [
            (0, "嘗試", "attempt_var", "white"),
            (2, "成功", "success_var", "#4ecca3"),
        ]:
            tk.Label(cnt, text=label, font=("Microsoft YaHei UI", 9),
                     bg="#1a1a2e", fg="#888").grid(row=0, column=col, padx=(10, 2))
            v = tk.StringVar(value="0")
            setattr(self, var_name, v)
            tk.Label(cnt, textvariable=v, font=("Microsoft YaHei UI", 18, "bold"),
                     bg="#1a1a2e", fg=color, width=5).grid(row=0, column=col + 1)

        tk.Frame(self.root, bg="#333", height=1).pack(fill="x", padx=14, pady=4)

        # 設定區塊
        tk.Label(self.root, text="設定", font=("Microsoft YaHei UI", 10, "bold"),
                 bg="#1a1a2e", fg="#e94560").pack(anchor="w", padx=16, pady=(4, 2))

        self.item_pos_var = tk.StringVar()
        self.template_var = tk.StringVar()
        self.back_template_var = tk.StringVar()
        self.region_var = tk.StringVar()
        self._refresh_labels()

        self._setting_row("道具點擊位置", self.item_pos_var, "設  定", self.set_item_pos)
        self._setting_row("購買按鈕圖片", self.template_var, "截  取", self.capture_template)
        self._setting_row("返回按鈕圖片", self.back_template_var, "截  取", self.capture_back_template,
                          hint="(選填)")
        row = tk.Frame(self.root, bg="#16213e")
        row.pack(fill="x", padx=14, pady=2)
        tk.Label(row, text="圖片搜尋範圍:", font=("Microsoft YaHei UI", 9),
                 bg="#16213e", fg="#aaa", width=13, anchor="w").pack(side="left", padx=8, pady=5)
        tk.Label(row, textvariable=self.region_var,
                 font=("Microsoft YaHei UI", 9, "bold"),
                 bg="#16213e", fg="white").pack(side="left", padx=2)
        tk.Button(row, text="清  除", font=("Microsoft YaHei UI", 8),
                  bg="#555", fg="white", relief="flat", padx=10,
                  command=self.clear_search_region).pack(side="right", padx=(4, 8), pady=4)
        tk.Button(row, text="設  定", font=("Microsoft YaHei UI", 8),
                  bg="#0f3460", fg="white", relief="flat", padx=10,
                  command=self.set_search_region).pack(side="right", padx=0, pady=4)

        tk.Frame(self.root, bg="#333", height=1).pack(fill="x", padx=14, pady=8)

        # 延遲滑桿
        tk.Label(self.root, text="延遲設定（毫秒）",
                 font=("Microsoft YaHei UI", 10, "bold"),
                 bg="#1a1a2e", fg="#e94560").pack(anchor="w", padx=16)

        self.click_delay_var = tk.IntVar(value=self.config["click_delay"])
        self.check_delay_var = tk.IntVar(value=self.config["check_delay"])
        self.confidence_var = tk.IntVar(value=self.config["confidence"])

        sliders = tk.Frame(self.root, bg="#1a1a2e")
        sliders.pack(fill="x", padx=16, pady=4)

        self._slider_row(sliders, 0, "點擊後等待", self.click_delay_var, 0, 1000)
        self._slider_row(sliders, 1, "偵測前等待", self.check_delay_var, 0, 1000)
        self._slider_row(sliders, 2, "辨識精度 %", self.confidence_var, 50, 100)

        tk.Frame(self.root, bg="#333", height=1).pack(fill="x", padx=14, pady=8)

        # 按鈕
        btn_frame = tk.Frame(self.root, bg="#1a1a2e")
        btn_frame.pack(fill="x", padx=14, pady=4)

        self.start_btn = tk.Button(btn_frame, text="▶  開始  F1",
                                   font=("Microsoft YaHei UI", 11, "bold"),
                                   bg="#4ecca3", fg="#1a1a2e", relief="flat",
                                   padx=20, pady=8, command=self.start_sniper)
        self.start_btn.pack(side="left", expand=True, fill="x", padx=(0, 5))

        self.stop_btn = tk.Button(btn_frame, text="⏹  停止  F2",
                                  font=("Microsoft YaHei UI", 11, "bold"),
                                  bg="#e94560", fg="white", relief="flat",
                                  padx=20, pady=8, command=self.stop_sniper,
                                  state="disabled")
        self.stop_btn.pack(side="right", expand=True, fill="x", padx=(5, 0))

        tk.Label(self.root, text="視窗保持置頂  ·  F1 開始  ·  F2 停止",
                 font=("Microsoft YaHei UI", 8), bg="#1a1a2e", fg="#444").pack(pady=6)

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _setting_row(self, label, var, btn_text, cmd, hint=""):
        row = tk.Frame(self.root, bg="#16213e")
        row.pack(fill="x", padx=14, pady=2)
        tk.Label(row, text=label + ":", font=("Microsoft YaHei UI", 9),
                 bg="#16213e", fg="#aaa", width=13, anchor="w").pack(side="left", padx=8, pady=5)
        tk.Label(row, textvariable=var,
                 font=("Microsoft YaHei UI", 9, "bold"),
                 bg="#16213e", fg="white").pack(side="left", padx=2)
        if hint:
            tk.Label(row, text=hint, font=("Microsoft YaHei UI", 8),
                     bg="#16213e", fg="#555").pack(side="left", padx=2)
        tk.Button(row, text=btn_text, font=("Microsoft YaHei UI", 8),
                  bg="#0f3460", fg="white", relief="flat", padx=10,
                  command=cmd).pack(side="right", padx=8, pady=4)

    def _slider_row(self, parent, row, label, var, from_, to):
        tk.Label(parent, text=label + ":", font=("Microsoft YaHei UI", 9),
                 bg="#1a1a2e", fg="#aaa", width=12, anchor="w").grid(
            row=row, column=0, padx=4, pady=2)
        tk.Scale(parent, from_=from_, to=to, orient="horizontal", variable=var,
                 bg="#1a1a2e", fg="white", highlightthickness=0,
                 troughcolor="#16213e", activebackground="#e94560",
                 length=200, showvalue=False).grid(row=row, column=1, padx=4)
        tk.Label(parent, textvariable=var,
                 font=("Microsoft YaHei UI", 9, "bold"),
                 bg="#1a1a2e", fg="#4ecca3", width=4).grid(row=row, column=2)

    def _refresh_labels(self):
        pos = self.config.get("item_pos")
        self.item_pos_var.set(f"({pos[0]}, {pos[1]})" if pos else "未設定")

        self.template_var.set("✓ 已截取" if (self.template is not None) else "未截取")
        self.back_template_var.set("✓ 已截取" if (self.back_template is not None) else "未截取")

        r = self.config.get("search_region")
        self.region_var.set(f"({r[0]},{r[1]})~({r[2]},{r[3]})" if r else "全螢幕")

    # ────────── 設定操作 ──────────

    def _overlay(self, alpha=0.3, color="black", text=""):
        """建立全螢幕半透明覆蓋層，回傳 (overlay, canvas)"""
        self.root.withdraw()
        time.sleep(0.25)
        ov = tk.Toplevel()
        ov.attributes("-fullscreen", True)
        ov.attributes("-alpha", alpha)
        ov.attributes("-topmost", True)
        ov.configure(bg=color)
        if text:
            tk.Label(ov, text=text, font=("Microsoft YaHei UI", 16, "bold"),
                     bg=color, fg="yellow").place(relx=0.5, rely=0.06, anchor="center")
        canvas = tk.Canvas(ov, cursor="cross", bg="", highlightthickness=0)
        canvas.pack(fill="both", expand=True)
        ov.bind("<Escape>", lambda e: (ov.destroy(), self.root.deiconify()))
        return ov, canvas

    def set_item_pos(self):
        self.root.withdraw()
        time.sleep(0.25)
        ov = tk.Toplevel()
        ov.attributes("-fullscreen", True)
        ov.attributes("-alpha", 0.25)
        ov.attributes("-topmost", True)
        ov.configure(bg="black")
        tk.Label(ov, text="請點擊道具位置（交易所列表中要點的道具）",
                 font=("Microsoft YaHei UI", 16, "bold"),
                 bg="black", fg="yellow").place(relx=0.5, rely=0.06, anchor="center")

        def on_click(e):
            self.config["item_pos"] = [e.x_root, e.y_root]
            self.save_config()
            self._refresh_labels()
            ov.destroy()
            self.root.deiconify()

        ov.bind("<Button-1>", on_click)
        ov.bind("<Escape>", lambda e: (ov.destroy(), self.root.deiconify()))

    def capture_template(self):
        """先截全螢幕，再從截圖上框選購買按鈕（不會點到遊戲）"""
        from PIL import Image, ImageTk

        # 先把工具視窗隱藏，截下當前畫面
        self.root.withdraw()
        time.sleep(0.2)
        with mss.mss() as sct:
            raw = np.array(sct.grab(sct.monitors[0]))
        self.root.deiconify()

        # 把截圖轉成 PIL 顯示在全螢幕視窗上
        screen_h, screen_w = raw.shape[:2]
        pil_img = Image.fromarray(cv2.cvtColor(raw, cv2.COLOR_BGRA2RGB))

        ov = tk.Toplevel()
        ov.attributes("-fullscreen", True)
        ov.attributes("-topmost", True)
        ov.configure(bg="black")

        tk_img = ImageTk.PhotoImage(pil_img)
        canvas = tk.Canvas(ov, width=screen_w, height=screen_h,
                           cursor="cross", highlightthickness=0, bd=0)
        canvas.pack(fill="both", expand=True)
        canvas.create_image(0, 0, anchor="nw", image=tk_img)
        canvas.image = tk_img  # 防止被 GC

        tip = canvas.create_text(screen_w // 2, 28,
                                 text="在截圖上拖曳框選「購買」按鈕  ·  Esc 取消",
                                 font=("Microsoft YaHei UI", 14, "bold"),
                                 fill="yellow")

        sx = sy = 0
        rect = None

        def press(e):
            nonlocal sx, sy, rect
            sx, sy = e.x, e.y
            rect = canvas.create_rectangle(sx, sy, sx, sy,
                                           outline="red", width=2, dash=(4, 2))

        def drag(e):
            canvas.coords(rect, sx, sy, e.x, e.y)

        def release(e):
            x1, y1 = min(sx, e.x), min(sy, e.y)
            x2, y2 = max(sx, e.x), max(sy, e.y)
            ov.destroy()
            if x2 - x1 > 5 and y2 - y1 > 5:
                # 從原始截圖裁切（不重新截圖，不碰遊戲）
                cropped = raw[y1:y2, x1:x2]
                img_bgr = cv2.cvtColor(cropped, cv2.COLOR_BGRA2BGR)
                cv2.imencode('.png', img_bgr)[1].tofile(TEMPLATE_FILE)
                self.template = img_bgr
                self.template_gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
                self._refresh_labels()
                messagebox.showinfo("成功", "購買按鈕圖片已儲存！\n路徑: buy_template.png")

        canvas.bind("<Button-1>", press)
        canvas.bind("<B1-Motion>", drag)
        canvas.bind("<ButtonRelease-1>", release)
        ov.bind("<Escape>", lambda e: ov.destroy())

    def capture_back_template(self):
        """先截全螢幕，再從截圖上框選返回按鈕（不會點到遊戲）"""
        from PIL import Image, ImageTk

        self.root.withdraw()
        time.sleep(0.2)
        with mss.mss() as sct:
            raw = np.array(sct.grab(sct.monitors[0]))
        self.root.deiconify()

        screen_h, screen_w = raw.shape[:2]
        pil_img = Image.fromarray(cv2.cvtColor(raw, cv2.COLOR_BGRA2RGB))

        ov = tk.Toplevel()
        ov.attributes("-fullscreen", True)
        ov.attributes("-topmost", True)
        ov.configure(bg="black")

        tk_img = ImageTk.PhotoImage(pil_img)
        canvas = tk.Canvas(ov, width=screen_w, height=screen_h,
                           cursor="cross", highlightthickness=0, bd=0)
        canvas.pack(fill="both", expand=True)
        canvas.create_image(0, 0, anchor="nw", image=tk_img)
        canvas.image = tk_img

        canvas.create_text(screen_w // 2, 28,
                           text="在截圖上拖曳框選「返回」按鈕  ·  Esc 取消",
                           font=("Microsoft YaHei UI", 14, "bold"),
                           fill="cyan")

        sx = sy = 0
        rect = None

        def press(e):
            nonlocal sx, sy, rect
            sx, sy = e.x, e.y
            rect = canvas.create_rectangle(sx, sy, sx, sy,
                                           outline="cyan", width=2, dash=(4, 2))

        def drag(e):
            canvas.coords(rect, sx, sy, e.x, e.y)

        def release(e):
            x1, y1 = min(sx, e.x), min(sy, e.y)
            x2, y2 = max(sx, e.x), max(sy, e.y)
            ov.destroy()
            if x2 - x1 > 5 and y2 - y1 > 5:
                cropped = raw[y1:y2, x1:x2]
                img_bgr = cv2.cvtColor(cropped, cv2.COLOR_BGRA2BGR)
                cv2.imencode('.png', img_bgr)[1].tofile(BACK_TEMPLATE_FILE)
                self.back_template = img_bgr
                self.back_template_gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
                self._refresh_labels()
                messagebox.showinfo("成功", "返回按鈕圖片已儲存！\n路徑: back_template.png")

        canvas.bind("<Button-1>", press)
        canvas.bind("<B1-Motion>", drag)
        canvas.bind("<ButtonRelease-1>", release)
        ov.bind("<Escape>", lambda e: ov.destroy())

    def clear_search_region(self):
        self.config["search_region"] = None
        self.save_config()
        self._refresh_labels()

    def set_search_region(self):
        """先截全螢幕，再從截圖上框選搜尋範圍"""
        from PIL import Image, ImageTk

        self.root.withdraw()
        time.sleep(0.2)
        with mss.mss() as sct:
            raw = np.array(sct.grab(sct.monitors[0]))
        self.root.deiconify()

        screen_h, screen_w = raw.shape[:2]
        pil_img = Image.fromarray(cv2.cvtColor(raw, cv2.COLOR_BGRA2RGB))

        ov = tk.Toplevel()
        ov.attributes("-fullscreen", True)
        ov.attributes("-topmost", True)
        ov.configure(bg="black")

        tk_img = ImageTk.PhotoImage(pil_img)
        canvas = tk.Canvas(ov, width=screen_w, height=screen_h,
                           cursor="cross", highlightthickness=0, bd=0)
        canvas.pack(fill="both", expand=True)
        canvas.create_image(0, 0, anchor="nw", image=tk_img)
        canvas.image = tk_img

        canvas.create_text(screen_w // 2, 28,
                           text="框選購買按鈕可能出現的範圍  ·  Esc = 清除範圍設定",
                           font=("Microsoft YaHei UI", 14, "bold"),
                           fill="lime")

        sx = sy = 0
        rect = None

        def press(e):
            nonlocal sx, sy, rect
            sx, sy = e.x, e.y
            rect = canvas.create_rectangle(sx, sy, sx, sy, outline="lime", width=2, dash=(4, 2))

        def drag(e):
            canvas.coords(rect, sx, sy, e.x, e.y)

        def release(e):
            x1, y1 = min(sx, e.x), min(sy, e.y)
            x2, y2 = max(sx, e.x), max(sy, e.y)
            ov.destroy()
            if x2 - x1 > 20 and y2 - y1 > 20:
                self.config["search_region"] = [x1, y1, x2, y2]
            else:
                self.config["search_region"] = None
            self.save_config()
            self._refresh_labels()

        canvas.bind("<Button-1>", press)
        canvas.bind("<B1-Motion>", drag)
        canvas.bind("<ButtonRelease-1>", release)
        ov.bind("<Escape>", lambda e: (
            self.config.update({"search_region": None}),
            self.save_config(),
            self._refresh_labels(),
            ov.destroy()
        ))

    # ────────── 熱鍵 ──────────

    def setup_hotkeys(self):
        self._f1_prev = False
        self._f2_prev = False
        self._poll_hotkeys()

    def _poll_hotkeys(self):
        f1 = bool(ctypes.windll.user32.GetAsyncKeyState(0x70) & 0x8000)
        f2 = bool(ctypes.windll.user32.GetAsyncKeyState(0x71) & 0x8000)
        if f1 and not self._f1_prev:
            self.start_sniper()
        if f2 and not self._f2_prev:
            self.stop_sniper()
        self._f1_prev = f1
        self._f2_prev = f2
        self.root.after(50, self._poll_hotkeys)

    # ────────── 搶購邏輯 ──────────

    def start_sniper(self):
        if self.running:
            return
        # 若圖片未在記憶體中，嘗試從磁碟重新載入
        if self.template is None:
            self.load_config()
            self._refresh_labels()
        # debug log
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "debug.log"), "a", encoding="utf-8") as _f:
                _f.write(f"start_sniper: template={'OK' if self.template is not None else 'None'} file_exists={os.path.exists(TEMPLATE_FILE)} item_pos={self.config.get('item_pos')}\n")
        except Exception:
            pass
        if not self.config.get("item_pos"):
            messagebox.showwarning("警告", "請先設定道具點擊位置！")
            return
        if self.template is None:
            messagebox.showwarning("警告", "請先截取購買按鈕圖片！")
            return

        self.running = True
        self.attempts = 0
        self.successes = 0
        self.attempt_var.set("0")
        self.success_var.set("0")
        self.start_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self.status_var.set("▶  搶購中...")
        self.status_lbl.config(fg="#4ecca3")

        threading.Thread(target=self.sniper_loop, daemon=True).start()

    def stop_sniper(self):
        self.running = False
        self.start_btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        self.status_var.set("⏸  已停止")
        self.status_lbl.config(fg="#e94560")

    @staticmethod
    def fast_click(x, y):
        """用 ctypes 直接發送 Win32 點擊，比 pyautogui 快"""
        ctypes.windll.user32.SetCursorPos(x, y)
        ctypes.windll.user32.mouse_event(0x0002, 0, 0, 0, 0)  # MOUSEEVENTF_LEFTDOWN
        ctypes.windll.user32.mouse_event(0x0004, 0, 0, 0, 0)  # MOUSEEVENTF_LEFTUP

    def _build_monitor(self, sct):
        """回傳 (monitor_dict, offset_x, offset_y)，依設定決定截圖範圍"""
        region = self.config.get("search_region")
        if region:
            x1, y1, x2, y2 = region
            return {"top": y1, "left": x1, "width": x2 - x1, "height": y2 - y1}, x1, y1
        return sct.monitors[0], 0, 0

    def find_button(self, sct, mon, ox, oy, template_gray):
        """用灰階比對找按鈕，回傳 (cx, cy, confidence) 或 None"""
        screen = np.array(sct.grab(mon))
        screen_gray = cv2.cvtColor(screen, cv2.COLOR_BGRA2GRAY)
        res = cv2.matchTemplate(screen_gray, template_gray, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(res)

        if max_val >= self.confidence_var.get() / 100.0:
            h, w = template_gray.shape[:2]
            return ox + max_loc[0] + w // 2, oy + max_loc[1] + h // 2, max_val
        return None

    def find_buy_button(self, sct, mon, ox, oy):
        return self.find_button(sct, mon, ox, oy, self.template_gray)

    def sniper_loop(self):
        with mss.mss() as sct:
            mon, ox, oy = self._build_monitor(sct)  # 啟動時快取，不用每次重算
            while self.running:
                # 1. 點擊道具
                ix, iy = self.config["item_pos"]
                self.fast_click(ix, iy)
                self.attempts += 1
                self.root.after(0, lambda a=self.attempts: self.attempt_var.set(str(a)))

                # 2. 等待畫面回應
                cd = self.click_delay_var.get()
                if cd > 0:
                    time.sleep(cd / 1000.0)

                # 3. 偵測購買按鈕（灰階）
                chd = self.check_delay_var.get()
                if chd > 0:
                    time.sleep(chd / 1000.0)
                found = self.find_buy_button(sct, mon, ox, oy)

                if found:
                    bx, by, conf = found
                    # 4. 點購買按鈕
                    self.fast_click(bx, by)
                    self.successes += 1
                    s = self.successes
                    self.root.after(0, lambda s=s: (
                        self.success_var.set(str(s)),
                        self.status_var.set(f"✓  購買成功！共 {s} 次"),
                        self.status_lbl.config(fg="#ffe66d")
                    ))
                    try:
                        winsound.MessageBeep(winsound.MB_ICONASTERISK)
                    except Exception:
                        pass
                    # 5. 偵測返回按鈕並點擊
                    if self.back_template_gray is not None:
                        time.sleep(0.3)
                        back = self.find_button(sct, mon, ox, oy, self.back_template_gray)
                        if back:
                            bkx, bky, _ = back
                            self.fast_click(bkx, bky)
                    time.sleep(0.3)

    # ────────── 結束 ──────────

    def on_close(self):
        self.running = False
        self.config["click_delay"] = self.click_delay_var.get()
        self.config["check_delay"] = self.check_delay_var.get()
        self.config["confidence"] = self.confidence_var.get()
        self.save_config()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    ExchangeSniper().run()
