import os
import time
import tkinter as tk
from tkinter import messagebox

from database import Database
from game_logic import GameEngine
from ui_components import AssetLoader
from story_data.characters import CHARACTERS
from story_data.achievements import ACHIEVEMENTS
from story_data.finale import PROLOGUE, DIRECTOR_BOSS
from story_data.girl_story import GIRL_STORY
from story_data.forest_boy_story import FOREST_BOY_STORY
from story_data.biowolf_story import BIOWOLF_STORY
from story_data.bodybuilders_story import BODYBUILDERS_STORY
from story_data.granny_story import GRANNY_STORY
from story_data.duck_story import DUCK_STORY

STORIES = {
    "girl": GIRL_STORY,
    "forest_boy": FOREST_BOY_STORY,
    "biowolf": BIOWOLF_STORY,
    "bodybuilders": BODYBUILDERS_STORY,
    "granny": GRANNY_STORY,
    "duck": DUCK_STORY,
}


class DnDGameApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("DnD на паре")
        self.root.attributes("-fullscreen", True)
        self.root.configure(bg="#161822")

        self.screen_w = self.root.winfo_screenwidth()
        self.screen_h = self.root.winfo_screenheight()
        self.assets = AssetLoader()

        icon_path = os.path.join(self.assets.base_dir, "assets", "app_icon.ico")
        if os.path.exists(icon_path):
            self.root.iconbitmap(icon_path)

        self.db = Database()
        self.db.init_db()
        self.db.sync_achievements(ACHIEVEMENTS)

        self.engine: GameEngine | None = None
        self.mode = "menu"
        self.current_bg_name: str | None = None
        self.is_transitioning = False
        self.key_actions = {}

        self.tap_clicks = 0
        self.tap_timestamps = []
        self.tap_time_left = 0.0
        self.tap_timer_id = None
        self.trick_data = None
        self.active_enemy = None
        self.combat_next_node = None
        self.is_boss_fight = False
        self.max_clicks_in_run = 0

        self.bg_label = tk.Label(self.root, bg="#161822", bd=0)
        self.main_frame = tk.Frame(self.root, bg="#161822")
        self.main_frame.pack(fill="both", expand=True, padx=50, pady=30)

        self.root.bind("<Escape>", self.on_escape)
        self.root.bind("<KeyRelease-space>", self.on_tap)
        self.root.bind("i", self.toggle_inventory_key)
        self.root.bind("I", self.toggle_inventory_key)
        self.root.bind("ш", self.toggle_inventory_key)
        self.root.bind("Ш", self.toggle_inventory_key)
        for key in ("1", "2", "3", "4"):
            self.root.bind(key, lambda _e, k=key: self.trigger_key(k))

        self.show_main_menu()

    def clear_vn_widgets(self):
        if self.tap_timer_id:
            self.root.after_cancel(self.tap_timer_id)
            self.tap_timer_id = None
        self.key_actions.clear()
        for w in self.bg_label.winfo_children():
            w.destroy()
        for w in self.main_frame.winfo_children():
            w.destroy()

    def get_active_container(self):
        return self.bg_label if self.bg_label.image else self.main_frame

    def set_scene_background(self, bg_image_name: str | None, fallback_color: str = "#161822"):
        self.current_bg_name = bg_image_name
        photo = self.assets.get_background(bg_image_name, self.screen_w, self.screen_h)
        if photo:
            self.main_frame.pack_forget()
            self.bg_label.configure(image=photo, bg=fallback_color)
            self.bg_label.image = photo
            self.bg_label.place(x=0, y=0, width=self.screen_w, height=self.screen_h)
            self.bg_label.lift()
        else:
            self.bg_label.place_forget()
            self.bg_label.configure(image="", bg=fallback_color)
            self.bg_label.image = None
            self.root.configure(bg=fallback_color)
            self.main_frame.configure(bg=fallback_color)
            self.main_frame.pack(fill="both", expand=True, padx=50, pady=30)
            self.main_frame.lift()

    def transition_to(self, callback, new_bg="#161822"):
        if self.is_transitioning:
            return
        self.is_transitioning = True
        self.key_actions.clear()
        callback()
        self.is_transitioning = False

    def trigger_key(self, key: str):
        action = self.key_actions.get(key)
        if action and not self.is_transitioning:
            action()

    def on_escape(self, _event=None):
        if self.mode == "menu":
            self.root.destroy()
        else:
            self.transition_to(self.show_main_menu)

    def check_and_unlock_ach(self, code: str | None):
        if not code:
            return
        unlocked = self.db.unlock_achievement(code)
        if unlocked:
            messagebox.showinfo(
                "🏆 Новое достижение!",
                f"«{unlocked['title']}»\n\n{unlocked['description']}"
            )

    def show_main_menu(self):
        self.mode = "menu"
        self.clear_vn_widgets()
        bg = "#161822"
        self.set_scene_background("prologue_frame_2_full_hd", bg)
        parent = self.get_active_container()

        menu_box = tk.Frame(
            parent, bg="#141722", highlightbackground="#f5c542",
            highlightthickness=2, padx=40, pady=30
        )
        menu_box.place(relx=0.5, rely=0.5, anchor="center")

        tk.Label(
            menu_box, text="🎲 DnD на паре 🎲",
            font=("Segoe UI", 32, "bold"), fg="#f5c542", bg="#141722"
        ).pack(pady=(0, 6))
        tk.Label(
            menu_box, text="Вторник, аудитория №208 — лекция отменяется",
            font=("Segoe UI", 12, "italic"), fg="#9aa1b3", bg="#141722"
        ).pack(pady=(0, 22))

        menu_items = [
            ("Новая партия", lambda: self.transition_to(self.show_char_creation)),
            ("Продолжить (из сохранения)", self.continue_saved_game),
            ("Зал Славы и Ачивки", lambda: self.transition_to(self.show_achievements_screen)),
            ("Авторы и титры", lambda: self.transition_to(self.show_credits_screen)),
            ("Выход (Esc)", self.on_escape),
        ]
        for idx, (label, cmd) in enumerate(menu_items, start=1):
            tk.Button(
                menu_box, text=label, width=30, font=("Segoe UI", 13, "bold"),
                bg="#23283b", fg="#ffffff", activebackground="#343b57",
                activeforeground="#f5c542", pady=10, cursor="hand2", command=cmd
            ).pack(pady=6)
            self.key_actions[str(idx)] = cmd

    def show_achievements_screen(self):
        self.mode = "achievements"
        self.clear_vn_widgets()
        bg = "#161822"
        self.set_scene_background(None, bg)

        tk.Label(
            self.main_frame, text="🏆 ЗАЛ СЛАВЫ И ДОСТИЖЕНИЯ 🏆",
            font=("Segoe UI", 24, "bold"), fg="#f5c542", bg=bg
        ).pack(pady=(10, 15))

        list_frame = tk.Frame(self.main_frame, bg="#1e2230", padx=20, pady=12)
        list_frame.pack(fill="both", expand=True, padx=40)

        canvas = tk.Canvas(list_frame, bg="#1e2230", highlightthickness=0)
        scrollbar = tk.Scrollbar(list_frame, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg="#1e2230")
        inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        for ach in self.db.get_all_achievements():
            opened = ach["unlocked_at"] is not None
            prefix = "✅" if opened else "🔒"
            fg_title = "#52e396" if opened else "#8a90a1"
            card = tk.Frame(inner, bg="#252a3d", padx=14, pady=8)
            card.pack(fill="x", pady=4, padx=6)
            tk.Label(
                card, text=f"{prefix} {ach['title']}",
                font=("Segoe UI", 12, "bold"), fg=fg_title, bg="#252a3d", anchor="w"
            ).pack(fill="x")
            tk.Label(
                card, text=ach["description"],
                font=("Segoe UI", 10), fg="#c9ced9", bg="#252a3d", anchor="w"
            ).pack(fill="x")

        tk.Button(
            self.main_frame, text="← Назад в меню", font=("Segoe UI", 13, "bold"),
            bg="#2c3142", fg="#ffffff", padx=25, pady=10, cursor="hand2",
            command=lambda: self.transition_to(self.show_main_menu)
        ).pack(pady=15)

    def show_credits_screen(self):
        self.mode = "credits"
        self.clear_vn_widgets()
        bg = "#161822"
        self.set_scene_background(None, bg)

        tk.Label(
            self.main_frame, text="🎬 НАД ИГРОЙ РАБОТАЛИ (ПОКА ШЛА ПАРА) 🎬",
            font=("Segoe UI", 24, "bold"), fg="#f5c542", bg=bg
        ).pack(pady=(20, 25))

        credits_data = [
            (
                "🦆 DarkMoon — Та самая Утка (Босс качалки, Главный по коду, Архитектор фонов и иконок)",
                "Написала код на голом энтузиазме и любви к хлебушку, наВАЙБкодила 49 локаций и весь лут (кроме оружия) "
                "и лично заложила свой характер в утиный клюв. Уровень угрозы: SSS (Super Sonic Squawk)."
            ),
            (
                "⚔️ Шамзавр — Охотник на дедлайны и Художник персонажей",
                "Рисовал героев с таким же стильным пафосом, с каким Данте ест пиццу под градом пуль. "
                "Его стилус заряжен демонической энергией Devil Trigger, а в голове вечно играет «Bury the Light»."
            ),
            (
                "🍅 ezhurniy — Повелительница ленты рекомендаций TikTok и Художница персонажей",
                "Вдохновлялась лучшими шедеврами из ТикТока под автора и звук «@cvtxexe» и «первый скилл», а также наглядно опровергает доброту босса. "
                "Рисует арты с вайбом абсолютного недоумения, после которых хочется сказать только одно: «Absolute Cinema»."
            ),
        ]

        for role_title, funny_desc in credits_data:
            card = tk.Frame(
                self.main_frame, bg="#1e2230", highlightbackground="#3b415c",
                highlightthickness=1, padx=25, pady=15
            )
            card.pack(fill="x", padx=80, pady=10)
            tk.Label(
                card, text=role_title,
                font=("Segoe UI", 14, "bold"), fg="#52e396", bg="#1e2230", anchor="w"
            ).pack(fill="x", pady=(0, 6))
            tk.Label(
                card, text=funny_desc,
                font=("Segoe UI", 12), fg="#e6e9f0", bg="#1e2230",
                wraplength=1050, justify="left", anchor="w"
            ).pack(fill="x")

        tk.Button(
            self.main_frame, text="← Назад в меню", font=("Segoe UI", 13, "bold"),
            bg="#2c3142", fg="#ffffff", padx=25, pady=10, cursor="hand2",
            command=lambda: self.transition_to(self.show_main_menu)
        ).pack(pady=25)

    def show_char_creation(self):
        self.mode = "create"
        self.clear_vn_widgets()
        bg = "#161822"
        self.set_scene_background(None, bg)

        char_ids = list(CHARACTERS.keys())
        self.char_carousel_idx = 0
        self.selected_char = tk.StringVar(value=char_ids[0])
        self.pts_hp = tk.IntVar(value=0)
        self.pts_mp = tk.IntVar(value=0)
        self.pts_luck = tk.IntVar(value=0)

        tk.Label(
            self.main_frame, text="Выберите героя и распределите 10 очков навыков",
            font=("Segoe UI", 20, "bold"), fg="#f5c542", bg=bg
        ).pack(pady=(0, 12))

        content = tk.Frame(self.main_frame, bg=bg)
        content.pack(fill="both", expand=True)

        left_w = int(self.screen_w * 0.42)
        right_w = int(self.screen_w * 0.50)

        left_panel = tk.Frame(
            content, bg="#1e2230", width=left_w,
            highlightbackground="#3b415c", highlightthickness=2, padx=15, pady=15
        )
        left_panel.pack(side="left", fill="y", padx=(0, 15))
        left_panel.pack_propagate(False)

        nav_top = tk.Frame(left_panel, bg="#1e2230")
        nav_top.pack(fill="x", pady=(0, 8))

        btn_prev = tk.Button(
            nav_top, text="◀", font=("Segoe UI", 16, "bold"),
            bg="#2c3142", fg="#f5c542", activebackground="#3b415c",
            bd=0, padx=14, pady=4, cursor="hand2"
        )
        btn_prev.pack(side="left")

        self.lbl_char_name = tk.Label(
            nav_top, text="", font=("Segoe UI", 13, "bold"), fg="#ffffff",
            bg="#1e2230", wraplength=left_w - 140, justify="center"
        )
        self.lbl_char_name.pack(side="left", expand=True)

        btn_next = tk.Button(
            nav_top, text="▶", font=("Segoe UI", 16, "bold"),
            bg="#2c3142", fg="#f5c542", activebackground="#3b415c",
            bd=0, padx=14, pady=4, cursor="hand2"
        )
        btn_next.pack(side="right")

        portrait_h = max(360, int(self.screen_h * 0.68))
        portrait_w = max(260, left_w - 40)

        self.lbl_portrait = tk.Label(
            left_panel, bg="#161822", fg="#9aa1b3", font=("Segoe UI", 13, "italic"),
            highlightbackground="#2c3142", highlightthickness=1
        )
        self.lbl_portrait.pack(fill="both", expand=True, pady=5)

        right_panel = tk.Frame(content, bg=bg, width=right_w)
        right_panel.pack(side="right", fill="y", padx=(10, 0))
        right_panel.pack_propagate(False)

        stats_frame = tk.LabelFrame(
            right_panel, text=" Характеристики (изначально 0) ",
            font=("Segoe UI", 13, "bold"), fg="#f5c542", bg="#1e2230", padx=20, pady=12
        )
        stats_frame.pack(fill="x", pady=(0, 12))

        self.pool_label = tk.Label(
            stats_frame, text="Осталось очков: 10",
            font=("Segoe UI", 15, "bold"), fg="#52e396", bg="#1e2230"
        )
        self.pool_label.pack(pady=(2, 10))

        def update_stat(var, delta):
            used = self.pts_hp.get() + self.pts_mp.get() + self.pts_luck.get()
            if delta > 0 and used >= 10:
                return
            if delta < 0 and var.get() <= 0:
                return
            var.set(var.get() + delta)
            rem = 10 - (self.pts_hp.get() + self.pts_mp.get() + self.pts_luck.get())
            self.pool_label.config(text=f"Осталось очков: {rem}", fg="#52e396" if rem == 0 else "#f5c542")

        stat_rows = [
            ("ХП (минимум 1 очко; 1 очко = 5 HP):", self.pts_hp),
            ("Мана MP (1 очко = 2 MP):", self.pts_mp),
            ("Удача Luck (бонус к кубику d21):", self.pts_luck),
        ]
        for title, var in stat_rows:
            row = tk.Frame(stats_frame, bg="#1e2230")
            row.pack(fill="x", pady=6)
            tk.Label(row, text=title, font=("Segoe UI", 12), fg="#e6e9f0", bg="#1e2230").pack(side="left")
            tk.Button(row, text="+", width=3, font=("Segoe UI", 12, "bold"), bg="#2c3142", fg="#fff", command=lambda v=var: update_stat(v, 1)).pack(side="right", padx=4)
            tk.Label(row, textvariable=var, width=3, font=("Segoe UI", 14, "bold"), fg="#f5c542", bg="#1e2230").pack(side="right")
            tk.Button(row, text="-", width=3, font=("Segoe UI", 12, "bold"), bg="#2c3142", fg="#fff", command=lambda v=var: update_stat(v, -1)).pack(side="right", padx=4)

        gear_frame = tk.LabelFrame(
            right_panel, text=" Снаряжение и пассивный бонус ",
            font=("Segoe UI", 13, "bold"), fg="#f5c542", bg="#1e2230", padx=20, pady=16
        )
        gear_frame.pack(fill="both", expand=True, pady=(0, 12))

        weapon_row = tk.Frame(gear_frame, bg="#1e2230")
        weapon_row.pack(fill="both", expand=True, pady=(4, 10))

        self.lbl_weapon_icon = tk.Label(
            weapon_row, bg="#c9ced9", fg="#1e2230", font=("Segoe UI", 11, "italic"),
            width=22, height=9, highlightbackground="#525a7a", highlightthickness=2
        )
        self.lbl_weapon_icon.pack(side="left", padx=(0, 20), anchor="n")

        weapon_text_box = tk.Frame(weapon_row, bg="#1e2230")
        weapon_text_box.pack(side="left", fill="both", expand=True)

        tk.Label(weapon_text_box, text="Стартовое оружие:", font=("Segoe UI", 11), fg="#9aa1b3", bg="#1e2230", anchor="w").pack(fill="x")
        self.lbl_weapon_name = tk.Label(
            weapon_text_box, text="", font=("Segoe UI", 15, "bold"), fg="#ffffff",
            bg="#1e2230", wraplength=right_w - 250, justify="left", anchor="w"
        )
        self.lbl_weapon_name.pack(fill="x", pady=(4, 14))

        tk.Label(weapon_text_box, text="Пассивный талант:", font=("Segoe UI", 11), fg="#9aa1b3", bg="#1e2230", anchor="w").pack(fill="x")
        self.lbl_passive_desc = tk.Label(
            weapon_text_box, text="", font=("Segoe UI", 12), fg="#52e396",
            bg="#1e2230", wraplength=right_w - 250, justify="left", anchor="w"
        )
        self.lbl_passive_desc.pack(fill="x", pady=(4, 0))

        btn_row = tk.Frame(right_panel, bg=bg)
        btn_row.pack(fill="x", side="bottom", pady=(4, 0))

        tk.Button(
            btn_row, text="← В меню", font=("Segoe UI", 13, "bold"), bg="#2c3142", fg="#fff",
            padx=22, pady=12, cursor="hand2", command=lambda: self.transition_to(self.show_main_menu)
        ).pack(side="left")

        tk.Button(
            btn_row, text="Начать приключение ▶", font=("Segoe UI", 14, "bold"), bg="#2d7a4d", fg="#fff",
            padx=28, pady=12, cursor="hand2", command=self.start_new_adventure
        ).pack(side="right")

        def refresh_carousel(step: int = 0):
            self.char_carousel_idx = (self.char_carousel_idx + step) % len(char_ids)
            cid = char_ids[self.char_carousel_idx]
            cdata = CHARACTERS[cid]
            self.selected_char.set(cid)

            self.lbl_char_name.config(text=f"{cdata['name']} ({self.char_carousel_idx + 1}/{len(char_ids)})")
            self.lbl_weapon_name.config(text=cdata["weapon"])
            self.lbl_passive_desc.config(text=cdata["passive_desc"])

            portrait = self.assets.get_character_portrait(cid, portrait_w, portrait_h)
            if portrait:
                self.lbl_portrait.config(image=portrait, text="")
                self.lbl_portrait.image = portrait
            else:
                self.lbl_portrait.config(
                    image="",
                    text=f"🖼 Портрет героя: {cdata['name']}\n\n(Положите файл {cid}.png в папку assets/characters/)"
                )
                self.lbl_portrait.image = None

            w_icon = self.assets.get_icon(cdata.get("weapon_icon"), size=180)
            if w_icon:
                self.lbl_weapon_icon.config(image=w_icon, text="", width=180, height=180)
                self.lbl_weapon_icon.image = w_icon
            else:
                self.lbl_weapon_icon.config(image="", text="⚔️\nАрт оружия\n(180×180)", width=22, height=9)
                self.lbl_weapon_icon.image = None

        btn_prev.config(command=lambda: refresh_carousel(-1))
        btn_next.config(command=lambda: refresh_carousel(1))
        refresh_carousel(0)

    def start_new_adventure(self):
        hp_pts = self.pts_hp.get()
        mp_pts = self.pts_mp.get()
        luck_pts = self.pts_luck.get()
        if hp_pts < 1:
            messagebox.showwarning("Распределение очков", "Вложите минимум 1 очко в ХП!")
            return
        if hp_pts + mp_pts + luck_pts != 10:
            messagebox.showwarning("Распределение очков", "Распределите ровно 10 очков навыков!")
            return

        cid = self.selected_char.get()
        self.engine = GameEngine(CHARACTERS[cid], hp_pts, mp_pts, luck_pts)
        self.max_clicks_in_run = 0
        self.save_progress("step_1", 1)
        self.transition_to(self.show_prologue)

    def continue_saved_game(self):
        saved = self.db.load_game()
        if not saved:
            messagebox.showinfo("Сохранения", "Активных сохранений пока нет — начните новую партию!")
            return
        cid = saved["character_id"]
        if cid not in CHARACTERS:
            messagebox.showwarning("Сохранение", "Персонаж из сохранения не найден.")
            return
        self.engine = GameEngine(CHARACTERS[cid], 1, 0, 0)
        self.engine.hp = saved["hp"]
        self.engine.max_hp = saved["max_hp"]
        self.engine.mp = saved["mp"]
        self.engine.luck = saved["luck"]
        self.engine.potions_count = saved["potions_count"]
        self.engine.inventory_items = list(saved["inventory_items"])
        self.engine.choices_history = list(saved["choices_history"])
        self.max_clicks_in_run = 0
        self.advance_to_node(saved["current_node"])

    def save_progress(self, node_id: str, step_num: int):
        if not self.engine:
            return
        self.db.save_game({
            "character_id": self.engine.character["id"],
            "character_name": self.engine.character["name"],
            "weapon_name": self.engine.character["weapon"],
            "current_node": node_id,
            "step_number": step_num,
            "hp": self.engine.hp,
            "max_hp": self.engine.max_hp,
            "mp": self.engine.mp,
            "luck": self.engine.luck,
            "potions_count": self.engine.potions_count,
            "inventory_items": self.engine.inventory_items,
            "choices_history": self.engine.choices_history,
        })

    def render_hud(self, parent):
        if not self.engine:
            return
        hud = tk.Frame(
            parent, bg="#141722", highlightbackground="#3b415c",
            highlightthickness=1, padx=18, pady=8
        )
        hud.place(relx=0.5, y=14, anchor="n", relwidth=0.94)

        stats_text = (
            f"🎭 {self.engine.character['name']}   |   "
            f"❤️ HP: {self.engine.hp}/{self.engine.max_hp}   |   "
            f"💧 MP: {self.engine.mp}   |   "
            f"🍀 Удача: {self.engine.luck}   |   "
            f"🧪 Хилки: {self.engine.potions_count}"
        )
        tk.Label(
            hud, text=stats_text, font=("Segoe UI", 12, "bold"),
            fg="#f5c542", bg="#141722"
        ).pack(side="left")

        tk.Button(
            hud, text="← Меню", font=("Segoe UI", 11, "bold"),
            bg="#2c3142", fg="#ffffff", padx=12, pady=4, cursor="hand2",
            command=lambda: self.transition_to(self.show_main_menu)
        ).pack(side="right", padx=(8, 0))

        tk.Button(
            hud, text="🎒 Рюкзак [I]", font=("Segoe UI", 11, "bold"),
            bg="#2d7a4d", fg="#ffffff", padx=12, pady=4, cursor="hand2",
            command=self.open_inventory_modal
        ).pack(side="right")

    def toggle_inventory_key(self, _event=None):
        if self.mode in ("story", "prologue") and self.engine:
            self.open_inventory_modal()

    def open_inventory_modal(self):
        if not self.engine:
            return
        win = tk.Toplevel(self.root)
        win.title("Рюкзак")
        win.configure(bg="#181c28")
        win.geometry("680x460")
        win.transient(self.root)
        win.grab_set()

        tk.Label(
            win, text=f"🎒 Рюкзак — {self.engine.character['name']}",
            font=("Segoe UI", 15, "bold"), fg="#f5c542", bg="#181c28"
        ).pack(pady=(12, 8))

        grid_frame = tk.Frame(win, bg="#181c28", padx=16, pady=8)
        grid_frame.pack(fill="both", expand=True)

        desc_label = tk.Label(
            win, text="Наведите или нажмите на ячейку, чтобы увидеть описание предмета.",
            font=("Segoe UI", 11), fg="#c9ced9", bg="#232738",
            wraplength=630, justify="left", padx=12, pady=10
        )
        desc_label.pack(fill="x", padx=16, pady=(4, 10))

        slots = [
            {
                "name": f"Оружие: {self.engine.character['weapon']}",
                "desc": self.engine.character["passive_desc"],
                "icon": self.engine.character.get("weapon_icon"),
            }
        ]
        if self.engine.potions_count > 0:
            slots.append({
                "name": f"Хилка ×{self.engine.potions_count}",
                "desc": "Восстанавливает +12 HP. Нажмите кнопку ниже, чтобы использовать.",
                "icon": None,
            })
        slots.extend(self.engine.inventory_items)

        cols = 5
        for idx in range(10):
            r, c = divmod(idx, cols)
            cell = tk.Frame(
                grid_frame, bg="#232738", width=112, height=112,
                highlightbackground="#3b415c", highlightthickness=1
            )
            cell.grid(row=r, column=c, padx=6, pady=6)
            cell.pack_propagate(False)
            if idx < len(slots):
                item = slots[idx]
                icon = self.assets.get_icon(item.get("icon"), size=72)
                info_text = f"{item['name']}: {item['desc']}"
                if icon:
                    lbl = tk.Label(cell, image=icon, bg="#232738", cursor="hand2")
                    lbl.image = icon
                else:
                    lbl = tk.Label(
                        cell, text=item["name"][:18], font=("Segoe UI", 9, "bold"),
                        fg="#ffffff", bg="#232738", wraplength=96, cursor="hand2"
                    )
                lbl.pack(fill="both", expand=True)
                lbl.bind("<Enter>", lambda _e, t=info_text: desc_label.config(text=t))
                lbl.bind("<Button-1>", lambda _e, t=info_text: desc_label.config(text=t))

        bottom = tk.Frame(win, bg="#181c28")
        bottom.pack(fill="x", padx=16, pady=(0, 12))

        def use_potion():
            if self.engine and self.engine.potions_count > 0:
                self.engine.potions_count -= 1
                self.engine.hp = min(self.engine.max_hp, self.engine.hp + 12)
                win.destroy()
                if self.mode == "story":
                    self.advance_to_node(self.current_node_id)

        if self.engine.potions_count > 0:
            tk.Button(
                bottom, text="🧪 Выпить хилку (+12 HP)", font=("Segoe UI", 11, "bold"),
                bg="#2d7a4d", fg="#ffffff", padx=14, pady=6, cursor="hand2", command=use_potion
            ).pack(side="left")

        tk.Button(
            bottom, text="Закрыть", font=("Segoe UI", 11, "bold"),
            bg="#2c3142", fg="#ffffff", padx=16, pady=6, cursor="hand2", command=win.destroy
        ).pack(side="right")

    def show_prologue(self):
        self.mode = "prologue"
        self.clear_vn_widgets()
        self.set_scene_background(PROLOGUE.get("bg_image"), PROLOGUE.get("bg_color", "#161822"))
        parent = self.get_active_container()
        self.render_hud(parent)

        panel = tk.Frame(
            parent, bg="#141722", highlightbackground="#f5c542",
            highlightthickness=2, padx=28, pady=20
        )
        panel.place(relx=0.5, rely=0.95, anchor="s", relwidth=0.92)

        tk.Label(
            panel, text=PROLOGUE["title"],
            font=("Segoe UI", 17, "bold"), fg="#f5c542", bg="#141722", anchor="w"
        ).pack(fill="x", pady=(0, 8))
        tk.Label(
            panel, text=PROLOGUE["text"],
            font=("Segoe UI", 12), fg="#e6e9f0", bg="#141722",
            wraplength=int(self.screen_w * 0.85), justify="left", anchor="w"
        ).pack(fill="x", pady=(0, 14))

        start_story = lambda: self.transition_to(
            lambda: self.advance_to_node(STORIES[self.engine.character["id"]]["start_node"])
        )
        tk.Button(
            panel, text="[1] Начать партию ▶", font=("Segoe UI", 13, "bold"),
            bg="#2d7a4d", fg="#ffffff", padx=22, pady=10, cursor="hand2", command=start_story
        ).pack(anchor="w")
        self.key_actions["1"] = start_story

    def advance_to_node(self, node_id: str):
        if not self.engine:
            return
        if node_id == "jail_end":
            self.finish_game("Задержаны до выяснения", None, "Приключение прервалось прямо перед финишной прямой!")
            return

        story = STORIES[self.engine.character["id"]]
        node = story["nodes"][node_id]
        self.current_node_id = node_id
        self.mode = "story"
        self.save_progress(node_id, node["step"])

        self.clear_vn_widgets()
        self.set_scene_background(node.get("bg_image"), node.get("bg_color", "#161822"))
        parent = self.get_active_container()
        self.render_hud(parent)

        panel = tk.Frame(
            parent, bg="#141722", highlightbackground="#f5c542",
            highlightthickness=2, padx=26, pady=18
        )
        panel.place(relx=0.5, rely=0.96, anchor="s", relwidth=0.94)

        tk.Label(
            panel, text=node["title"],
            font=("Segoe UI", 16, "bold"), fg="#f5c542", bg="#141722", anchor="w"
        ).pack(fill="x", pady=(0, 6))
        tk.Label(
            panel, text=node["text"],
            font=("Segoe UI", 12), fg="#e6e9f0", bg="#141722",
            wraplength=int(self.screen_w * 0.88), justify="left", anchor="w"
        ).pack(fill="x", pady=(0, 12))

        for idx, opt in enumerate(node["options"], start=1):
            action = lambda o=opt: self.handle_option(o)
            tk.Button(
                panel, text=f"[{idx}] {opt['text']}",
                font=("Segoe UI", 11, "bold"), bg="#23283b", fg="#ffffff",
                activebackground="#343b57", activeforeground="#f5c542",
                anchor="w", padx=14, pady=8, cursor="hand2", command=action
            ).pack(fill="x", pady=4)
            self.key_actions[str(idx)] = action

    def handle_option(self, opt: dict):
        if not self.engine:
            return
        otype = opt["type"]
        if opt.get("ach"):
            self.check_and_unlock_ach(opt["ach"])

        if otype == "move":
            if opt.get("result_text"):
                messagebox.showinfo("Событие", opt["result_text"])
            self.advance_to_node(opt["next"])
        elif otype == "check":
            stat_val = self.engine.mp if opt["stat"] == "mp" else self.engine.luck
            roll, total, success = self.engine.roll_d21(stat_val, opt["difficulty"])
            if success:
                if opt.get("success_potion"):
                    self.engine.potions_count += 1
                if opt.get("success_item"):
                    self.engine.inventory_items.append(opt["success_item"])
                if opt.get("success_dice_bonus"):
                    self.engine.dice_bonus += opt["success_dice_bonus"]
                if opt.get("success_damage_bonus"):
                    self.engine.damage_bonus += opt["success_damage_bonus"]
                messagebox.showinfo(
                    f"🎲 Успех! ({total} ≥ {opt['difficulty']})",
                    f"Выпало {roll} на d21 (итого {total}).\n\n{opt['success_text']}"
                )
                self.advance_to_node(opt["success_next"])
            else:
                dmg = opt.get("fail_damage", 0)
                if dmg:
                    self.engine.hp = max(0, self.engine.hp - dmg)
                messagebox.showwarning(
                    f"🎲 Провал ({total} < {opt['difficulty']})",
                    f"Выпало {roll} на d21 (итого {total}).\n\n{opt['fail_text']}"
                )
                if self.engine.hp <= 0:
                    self.finish_game("Поражение в пути", None, "Здоровье закончилось раньше, чем началась пара.")
                else:
                    self.advance_to_node(opt["fail_next"])
        elif otype == "trick":
            self.start_trick_tap(opt)
        elif otype == "combat":
            self.is_boss_fight = False
            enemy = dict(opt["enemy"])
            enemy["max_hp"] = enemy["hp"]
            self.active_enemy = enemy
            self.combat_next_node = opt["next"]
            self.start_combat_round()
        elif otype == "to_boss":
            self.show_boss_intro()

    def start_trick_tap(self, opt: dict):
        self.clear_vn_widgets()
        self.mode = "trick"
        self.trick_data = opt
        self.tap_clicks = 0
        self.tap_timestamps = list()
        self.tap_time_left = float(opt["duration"])

        parent = self.get_active_container()
        self.render_hud(parent)

        box = tk.Frame(
            parent, bg="#141722", highlightbackground="#f5c542",
            highlightthickness=2, padx=35, pady=24
        )
        box.place(relx=0.5, rely=0.5, anchor="center", relwidth=0.72)

        tk.Label(
            box, text=f"⚡ ИСПЫТАНИЕ: цель — {opt['target_clicks']} кликов ⚡",
            font=("Segoe UI", 17, "bold"), fg="#f5c542", bg="#141722"
        ).pack(pady=(0, 8))
        self.lbl_timer = tk.Label(
            box, text=f"Осталось: {self.tap_time_left:.1f} сек",
            font=("Segoe UI", 15, "bold"), fg="#ff6b6b", bg="#141722"
        )
        self.lbl_timer.pack(pady=4)
        self.lbl_clicks = tk.Label(
            box, text="Клики: 0",
            font=("Segoe UI", 18, "bold"), fg="#52e396", bg="#141722"
        )
        self.lbl_clicks.pack(pady=6)

        tk.Button(
            box, text="⚡ ЖМИ (ЛКМ ИЛИ ПРОБЕЛ) ⚡",
            font=("Segoe UI", 15, "bold"), bg="#b83232", fg="#ffffff",
            padx=28, pady=14, cursor="hand2", command=self.on_tap
        ).pack(pady=10)

        self.tick_tap_timer()

    def start_combat_round(self):
        self.clear_vn_widgets()
        self.mode = "combat"
        self.tap_clicks = 0
        self.tap_timestamps = list()
        self.tap_time_left = 10.0

        parent = self.get_active_container()
        self.render_hud(parent)
        enemy = self.active_enemy

        box = tk.Frame(
            parent, bg="#141722", highlightbackground="#d94848",
            highlightthickness=2, padx=35, pady=24
        )
        box.place(relx=0.5, rely=0.5, anchor="center", relwidth=0.76)

        tk.Label(
            box, text=f"⚔️ БОЙ: {enemy['name']} ⚔️",
            font=("Segoe UI", 18, "bold"), fg="#ff6b6b", bg="#141722"
        ).pack(pady=(0, 6))
        tk.Label(
            box, text=f"HP врага: {enemy['hp']} / {enemy['max_hp']}  |  Урон врага: {enemy['damage']}",
            font=("Segoe UI", 13, "bold"), fg="#f5c542", bg="#141722"
        ).pack(pady=4)
        self.lbl_timer = tk.Label(
            box, text=f"Раунд: {self.tap_time_left:.1f} сек",
            font=("Segoe UI", 15, "bold"), fg="#ff6b6b", bg="#141722"
        )
        self.lbl_timer.pack(pady=4)
        self.lbl_clicks = tk.Label(
            box, text="Клики: 0",
            font=("Segoe UI", 18, "bold"), fg="#52e396", bg="#141722"
        )
        self.lbl_clicks.pack(pady=6)

        tk.Button(
            box, text="⚔️ АТАКОВАТЬ (ЛКМ ИЛИ ПРОБЕЛ) ⚔️",
            font=("Segoe UI", 15, "bold"), bg="#b83232", fg="#ffffff",
            padx=28, pady=14, cursor="hand2", command=self.on_tap
        ).pack(pady=10)

        self.tick_tap_timer()

    def on_tap(self, event=None):
        if self.mode not in ("combat", "trick") or self.tap_time_left <= 0:
            return
        now = time.perf_counter()
        self.tap_timestamps.append(now)
        self.tap_timestamps = [t for t in self.tap_timestamps if now - t <= 1.0]
        if len(self.tap_timestamps) > 16:
            self.trigger_anticheat()
            return
        self.tap_clicks += 1
        self.max_clicks_in_run = max(self.max_clicks_in_run, self.tap_clicks)
        self.lbl_clicks.config(text=f"Клики: {self.tap_clicks}")

    def trigger_anticheat(self):
        if self.tap_timer_id:
            self.root.after_cancel(self.tap_timer_id)
            self.tap_timer_id = None
        prev_mode = self.mode
        self.mode = "story"
        self.tap_clicks = 0
        self.tap_timestamps = list()
        self.check_and_unlock_ach("anticheat_caught")
        if self.engine:
            self.engine.hp = max(0, self.engine.hp - 10)
        messagebox.showerror(
            "🚨 ОБНАРУЖЕН АВТОКЛИКЕР! 🚨",
            "Эй, полегче! Пальцы не могут кликать со скоростью пулемёта (>16 кл/сек).\n\n"
            "Директор заметил читерство: клики ОБНУЛЕНЫ, штраф -10 HP!"
        )
        if self.engine and self.engine.hp <= 0:
            self.finish_game("Бан за автокликер", "anticheat_caught", "Директор конфисковал мышку!")
            return
        if prev_mode == "combat":
            self.start_combat_round()
        elif prev_mode == "trick":
            self.advance_to_node(self.trick_data["fail_next"])

    def tick_tap_timer(self):
        if self.mode not in ("combat", "trick"):
            return
        self.tap_time_left = max(0.0, self.tap_time_left - 0.1)
        self.lbl_timer.config(text=f"Раунд: {self.tap_time_left:.1f} сек")
        if self.tap_time_left > 0:
            self.tap_timer_id = self.root.after(100, self.tick_tap_timer)
        else:
            self.tap_timer_id = None
            if self.mode == "trick":
                self.finish_trick_round()
            else:
                self.finish_combat_round()

    def finish_trick_round(self):
        opt = self.trick_data
        self.mode = "story"
        if self.tap_clicks >= opt["target_clicks"]:
            messagebox.showinfo("Успех!", opt["success_text"])
            self.advance_to_node(opt["success_next"])
        else:
            dmg = opt.get("fail_damage", 0)
            if dmg:
                self.engine.hp = max(0, self.engine.hp - dmg)
            messagebox.showwarning("Не хватило кликов", opt["fail_text"])
            if self.engine.hp <= 0:
                self.finish_game("Провал трюка", None, "Вы не успели среагировать.")
            else:
                self.advance_to_node(opt["fail_next"])

    def finish_combat_round(self):
        self.mode = "story"
        enemy = self.active_enemy
        dmg_dealt = self.engine.calculate_damage(self.tap_clicks)
        enemy["hp"] = max(0, enemy["hp"] - dmg_dealt)
        if self.tap_clicks >= 100:
            self.check_and_unlock_ach("fast_fingers")

        if enemy["hp"] <= 0:
            loot = enemy.get("loot", list())
            for item in loot:
                self.engine.inventory_items.append(item)
            loot_names = ", ".join(i["name"] for i in loot)
            messagebox.showinfo(
                "Победа!",
                f"Вы нанесли {dmg_dealt} урона и победили врага «{enemy['name']}»!"
                + (f"\n\nДобыча: {loot_names}" if loot_names else "")
            )
            if self.is_boss_fight:
                vic_ach = STORIES[self.engine.character["id"]]["victory_ach"]
                self.finish_game("Победа над Директором!", vic_ach, "Зачёт получен автоматом!")
            else:
                self.advance_to_node(self.combat_next_node)
        else:
            self.engine.hp = max(0, self.engine.hp - enemy["damage"])
            messagebox.showinfo(
                "Итог раунда",
                f"Вы нанесли {dmg_dealt} урона (кликов: {self.tap_clicks}).\n"
                f"Враг отвечает на {enemy['damage']} урона!"
            )
            if self.engine.hp <= 0:
                self.finish_game("Поражение в бою", None, f"Враг «{enemy['name']}» оказался сильнее.")
            else:
                self.start_combat_round()

    def show_boss_intro(self):
        self.mode = "story"
        self.clear_vn_widgets()
        self.set_scene_background(DIRECTOR_BOSS.get("bg_image"), DIRECTOR_BOSS.get("bg_color", "#161822"))
        parent = self.get_active_container()
        self.render_hud(parent)

        cid = self.engine.character["id"]
        bridge = DIRECTOR_BOSS.get("bridges", {}).get(cid, "")

        panel = tk.Frame(
            parent, bg="#141722", highlightbackground="#d94848",
            highlightthickness=2, padx=30, pady=22
        )
        panel.place(relx=0.5, rely=0.92, anchor="s", relwidth=0.92)

        tk.Label(
            panel, text=DIRECTOR_BOSS["title"],
            font=("Segoe UI", 18, "bold"), fg="#ff6b6b", bg="#141722"
        ).pack(pady=(0, 8))
        if bridge:
            tk.Label(
                panel, text=bridge, font=("Segoe UI", 12, "italic"),
                fg="#f5c542", bg="#141722", wraplength=int(self.screen_w * 0.85)
            ).pack(pady=(0, 10))
        tk.Label(
            panel, text=DIRECTOR_BOSS["text"], font=("Segoe UI", 12),
            fg="#e6e9f0", bg="#141722", wraplength=int(self.screen_w * 0.85)
        ).pack(pady=(0, 14))

        def begin_boss():
            self.is_boss_fight = True
            self.active_enemy = {
                "name": DIRECTOR_BOSS["name"],
                "hp": DIRECTOR_BOSS["hp"],
                "max_hp": DIRECTOR_BOSS["hp"],
                "damage": DIRECTOR_BOSS["damage"],
                "loot": list(),
            }
            self.start_combat_round()

        tk.Button(
            panel, text="⚔️ ВСТУПИТЬ В ФИНАЛЬНЫЙ БОЙ С ДИРЕКТОРОМ! ⚔️",
            font=("Segoe UI", 13, "bold"), bg="#b83232", fg="#ffffff",
            padx=22, pady=12, cursor="hand2", command=begin_boss
        ).pack()

    def finish_game(self, ending_title: str, ach_code: str | None, summary: str):
        if ach_code:
            self.check_and_unlock_ach(ach_code)
        if self.engine:
            self.db.add_history(self.engine.character["name"], ending_title, self.max_clicks_in_run)
        self.db.delete_save()
        messagebox.showinfo(ending_title, f"{summary}\n\nРекорд кликов за раунд: {self.max_clicks_in_run}")
        self.transition_to(self.show_main_menu)


if __name__ == "__main__":
    root = tk.Tk()
    app = DnDGameApp(root)
    root.mainloop()
