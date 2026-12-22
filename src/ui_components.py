import os
import sys
import tkinter as tk
from tkinter import messagebox
from PIL import Image, ImageTk, ImageEnhance, ImageFilter

def get_base_dir() -> str:
    """Надёжно определяет корень проекта и при запуске через Python, и внутри PyInstaller .exe."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BASE_DIR = get_base_dir()
BG_DIR = os.path.join(BASE_DIR, "assets", "backgrounds")
ITEMS_DIR = os.path.join(BASE_DIR, "assets", "items")
CHARS_DIR = os.path.join(BASE_DIR, "assets", "characters")

class AssetLoader:
    def __init__(self):
        self.base_dir = BASE_DIR
        self._bg_cache = {}
        self._icon_cache = {}

    def _find_file(self, folder: str, name: str | None) -> str | None:
        if not name:
            return None
        targets = {name.lower(), f"{name}_art".lower()}
        folders = [folder]
        for extra in (ITEMS_DIR, CHARS_DIR):
            if extra not in folders:
                folders.append(extra)
        for cur_folder in folders:
            if not os.path.exists(cur_folder):
                continue
            for fname in os.listdir(cur_folder):
                stem, ext = os.path.splitext(fname)
                if ext.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
                    continue
                if stem.strip().lower() in targets or fname.strip().lower() in targets:
                    return os.path.join(cur_folder, fname)
        prefix = name.split("_")[0] + "_" if "_" in name else None
        if prefix and prefix[:-1].isdigit() and os.path.exists(folder):
            for fname in os.listdir(folder):
                if fname.startswith(prefix) and fname.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                    return os.path.join(folder, fname)
        return None

    def get_background(self, bg_name: str | None, width: int, height: int):
        path = self._find_file(BG_DIR, bg_name)
        if not path:
            return None
        key = (path, width, height)
        if key not in self._bg_cache:
            img = Image.open(path).resize((width, height), Image.Resampling.LANCZOS)
            self._bg_cache[key] = ImageTk.PhotoImage(img)
        return self._bg_cache[key]

    def get_faded_background(self, bg_name: str | None, width: int, height: int, factor: float):
        path = self._find_file(BG_DIR, bg_name)
        if not path:
            return None
        key = (path, width, height, round(factor, 2))
        if key not in self._bg_cache:
            img = Image.open(path).resize((width, height), Image.Resampling.LANCZOS)
            dark_img = ImageEnhance.Brightness(img).enhance(factor)
            self._bg_cache[key] = ImageTk.PhotoImage(dark_img)
        return self._bg_cache[key]

    def _clean_dark_bg(self, img: Image.Image) -> Image.Image:
        """Мягко удаляет тёмную подложку (#232738 / чёрный) без рваных пикселей."""
        img = img.convert("RGBA")
        pixels = img.getdata()
        new_pixels = []
        for r, g, b, a in pixels:
            if a == 0:
                new_pixels.append((r, g, b, 0))
                continue
            dist_card = abs(r - 35) + abs(g - 39) + abs(b - 56)
            dist_black = r + g + b
            if dist_card < 36 or dist_black < 45:
                new_pixels.append((r, g, b, 0))
            elif dist_card < 54 or dist_black < 65:
                # Плавное сглаживание границы контура
                new_pixels.append((r, g, b, int(a * 0.45)))
            else:
                new_pixels.append((r, g, b, a))
        img.putdata(new_pixels)
        return img

    def get_icon(self, icon_name: str | None, size: int = 84):
        path = self._find_file(ITEMS_DIR, icon_name)
        if not path:
            return None
        key = (path, size)
        if key not in self._icon_cache:
            img = Image.open(path).convert("RGBA")
            base = os.path.basename(path)
            is_numbered = "_" in base and base.split("_")[0].isdigit()
            if is_numbered:
                img = self._clean_dark_bg(img)
                img.thumbnail((size, size), Image.Resampling.LANCZOS)
                img = img.filter(ImageFilter.UnsharpMask(radius=1.0, percent=115, threshold=2))
            else:
                img.thumbnail((size - 12, size - 12), Image.Resampling.LANCZOS)
                img = img.filter(ImageFilter.UnsharpMask(radius=1.0, percent=115, threshold=2))
                # Мягкая круглая подсветка позади тёмных Ч/Б артов оружия
                backdrop = Image.new("RGBA", (size, size), (201, 206, 217, 255))
                px = backdrop.load()
                cx = cy = size / 2.0
                max_r = size * 0.68
                for y in range(size):
                    for x in range(size):
                        t = min(1.0, (((x - cx) ** 2 + (y - cy) ** 2) ** 0.5) / max_r)
                        r = int(238 - t * (238 - 142))
                        g = int(241 - t * (241 - 148))
                        b = int(247 - t * (247 - 166))
                        px[x, y] = (r, g, b, 255)
                ox = (size - img.width) // 2
                oy = (size - img.height) // 2
                backdrop.alpha_composite(img, (ox, oy))
                img = backdrop
            self._icon_cache[key] = ImageTk.PhotoImage(img)
        return self._icon_cache[key]


    def get_character_portrait(self, char_id: str, width: int, height: int):
        """Загружает портрет героя с сохранением пропорций и без вырезания тёмных линий."""
        path = self._find_file(CHARS_DIR, char_id)
        if not path:
            return None
        key = ("char", path, width, height)
        if key not in self._icon_cache:
            img = Image.open(path).convert("RGBA")
            img.thumbnail((width, height), Image.Resampling.LANCZOS)
            img = img.filter(ImageFilter.UnsharpMask(radius=1.0, percent=110, threshold=2))
            self._icon_cache[key] = ImageTk.PhotoImage(img)
        return self._icon_cache[key]

class ToolTip:
    """Всплывающее описание при наведении курсора на слот рюкзака."""
    def __init__(self, widget, title: str, desc: str):
        self.widget = widget
        self.title = title
        self.desc = desc
        self.tip_win = None
        widget.bind("<Enter>", self.show)
        widget.bind("<Leave>", self.hide)

    def show(self, event=None):
        if self.tip_win:
            return
        x = self.widget.winfo_rootx() + 20
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 8
        self.tip_win = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x}+{y}")
        tw.configure(bg="#f5c542", padx=2, pady=2)

        box = tk.Frame(tw, bg="#141722", padx=12, pady=8)
        box.pack()
        tk.Label(box, text=self.title, font=("Segoe UI", 11, "bold"), fg="#f5c542", bg="#141722", anchor="w").pack(fill="x")
        tk.Label(box, text=self.desc, font=("Segoe UI", 10), fg="#e6e9f0", bg="#141722", wraplength=320, justify="left").pack(fill="x", pady=(4, 0))

    def hide(self, event=None):
        if self.tip_win:
            self.tip_win.destroy()
            self.tip_win = None


def open_backpack_modal(parent_root, engine, assets: AssetLoader, potion_info: dict, on_heal_callback):
    """Открывает окно рюкзака в виде сетки слотов 4x3 с наведением."""
    win = tk.Toplevel(parent_root)
    win.title("Рюкзак приключенца")
    win.geometry("580x560")
    win.configure(bg="#181b26")
    win.transient(parent_root)
    win.grab_set()

    tk.Label(win, text="🎒 РЮКЗАК ПРИКЛЮЧЕНЦА", font=("Segoe UI", 18, "bold"), fg="#f5c542", bg="#181b26").pack(pady=(15, 5))
    tk.Label(win, text="Наведите курсор на ячейку, чтобы прочитать описание предмета", font=("Segoe UI", 10), fg="#9aa1b3", bg="#181b26").pack(pady=(0, 10))

    hp_lbl = tk.Label(
        win,
        text=f"❤️ Здоровье: {engine.hp}/{engine.max_hp}   |   🧪 Хилки: {engine.potions} шт.",
        font=("Segoe UI", 13, "bold"), fg="#52e396", bg="#181b26"
    )
    hp_lbl.pack(pady=5)

    # Собираем список всех слотов для отображения в сетке (макс 12 ячеек 4x3)
    slots_data = []
    # 1. Если есть хилки — ставим первой ячейкой с количеством
    if engine.potions > 0:
        slots_data.append({
            "name": f"{potion_info['name']} (×{engine.potions})",
            "desc": f"{potion_info['desc']}\n\n[Нажмите кнопку ниже, чтобы выпить и восстановить +12 HP]",
            "icon": potion_info.get("icon"),
            "short": f"Хилка ×{engine.potions}",
        })
    # 2. Оружие и все найденные трофеи
    for it in engine.inventory:
        slots_data.append({
            "name": it["name"],
            "desc": it["desc"],
            "icon": it.get("icon"),
            "short": it["name"][:12] + ("…" if len(it["name"]) > 12 else ""),
        })

    grid_frame = tk.Frame(win, bg="#11131c", padx=15, pady=15)
    grid_frame.pack(pady=10)

    win._icon_refs = []  # удерживаем ссылки на картинки от сборки мусора

    for idx in range(12):
        r, c = divmod(idx, 4)
        cell = tk.Frame(grid_frame, width=110, height=110, bg="#232738", highlightbackground="#3b415c", highlightthickness=2)
        cell.grid(row=r, column=c, padx=8, pady=8)
        cell.grid_propagate(False)

        if idx < len(slots_data):
            item = slots_data[idx]
            photo = assets.get_icon(item["icon"], size=74)
            if photo:
                win._icon_refs.append(photo)
                lbl = tk.Label(cell, image=photo, bg="#232738", cursor="hand2")
                lbl.pack(expand=True)
            else:
                lbl = tk.Label(cell, text=item["short"], font=("Segoe UI", 9, "bold"), fg="#f5c542", bg="#232738", wraplength=95)
                lbl.pack(expand=True)
            ToolTip(cell, item["name"], item["desc"])
            ToolTip(lbl, item["name"], item["desc"])
        else:
            tk.Label(cell, text="Пусто", font=("Segoe UI", 9), fg="#4c526e", bg="#232738").pack(expand=True)

    def heal_action():
        ok, msg = engine.use_potion()
        messagebox.showinfo("Зелье лечения", msg, parent=win)
        if ok:
            on_heal_callback()
            win.destroy()
            open_backpack_modal(parent_root, engine, assets, potion_info, on_heal_callback)

    btn_row = tk.Frame(win, bg="#181b26")
    btn_row.pack(pady=12)

    tk.Button(
        btn_row, text="🧪 Использовать хилку (+12 HP)", font=("Segoe UI", 12, "bold"),
        bg="#2d7a4d", fg="#ffffff", padx=15, pady=8, cursor="hand2", command=heal_action
    ).pack(side="left", padx=10)

    tk.Button(
        btn_row, text="Закрыть", font=("Segoe UI", 12),
        bg="#2c3142", fg="#ffffff", padx=18, pady=8, cursor="hand2", command=win.destroy
    ).pack(side="left", padx=10)

