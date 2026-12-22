import time
import sys
import os
import tkinter as tk
from tkinter import messagebox

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database import Database
from game_logic import GameEngine
from ui_components import AssetLoader, open_backpack_modal
from story_data.characters import CHARACTERS
from story_data.achievements import ACHIEVEMENTS
from story_data.loot_pool import CHARACTER_POTIONS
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
        try:
            self.db.init_db()
            self.db.sync_achievements(ACHIEVEMENTS)
        except Exception as e:
            messagebox.showerror("Ошибка PostgreSQL", f"Не удалось подключиться к БД dnd_game.\n\nДетали: {e}")

        self.engine: GameEngine | None = None
        self.current_story = None
        self.current_node_id = ""
        self.is_transitioning = False
        self.mode = "prologue"
        self.key_actions = {}

        self.tap_clicks = 0
        self.tap_clicks = 0
        self.tap_timestamps = []
        self.tap_time_left = 0.0
        self.tap_timer_id = None
        self.combat_enemy = None
        self.combat_next_node = ""
        self.trick_data = None

        self.root.bind("<Escape>", self.on_escape)
        self.root.bind("1", lambda e: self.trigger_key("1"))
        self.root.bind("2", lambda e: self.trigger_key("2"))
        self.root.bind("3", lambda e: self.trigger_key("3"))
        self.root.bind("<KeyRelease-space>", self.on_tap)
        for k in ("i", "I", "ш", "Ш"):
            self.root.bind(k, lambda e: self.open_inventory())

        # Полноэкранный слой для фонового арта 
        self.bg_label = tk.Label(self.root, bg="#161822", bd=0)
        self.bg_label.place(x=0, y=0, width=self.screen_w, height=self.screen_h)

        # Поверх фона интерфейс
        self.main_frame = tk.Frame(self.root, bg="#161822")
        self.main_frame.pack(fill="both", expand=True)

        self.show_prologue()

    def set_scene_background(self, bg_image_name: str | None, fallback_color: str = "#161822"):
        """Ставит полноэкранный фон визуальной новеллы или цветную заливку, если файл не найден."""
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

    def clear_vn_widgets(self):
        """Очищает все виджеты визуальной новеллы поверх bg_label и внутри main_frame."""
        for w in self.bg_label.winfo_children():
            w.destroy()
        for w in self.main_frame.winfo_children():
            w.destroy()
        self.key_actions.clear()

    def _dim_widgets_recursive(self, parent, color: str):
        """Плавно меняет цвет текста у всех вложенных кнопок и надписей."""
        for w in parent.winfo_children():
            try:
                w.configure(fg=color)
            except tk.TclError:
                pass
            self._dim_widgets_recursive(w, color)

    def transition_to(self, callback, new_bg="#161822"):
        if self.is_transitioning:
            return
        self.is_transitioning = True
        self.key_actions.clear()
        callback()
        self.is_transitioning = False

    def trigger_key(self, key: str):

        if not self.is_transitioning and key in self.key_actions:
            self.key_actions[key]()

    def on_escape(self, event=None):
        if self.mode in ("menu", "prologue"):
            if messagebox.askyesno("Выход", "Выйти из игры на рабочий стол?"):
                self.root.destroy()
        elif self.mode in ("story", "combat", "trick"):
            if messagebox.askyesno(
                "Выход в главное меню",
                "Выйти в главное меню?\n\nПоследний пройденный шаг уже сохранён, а текущий раунд будет прерван."
            ):
                if self.tap_timer_id:
                    self.root.after_cancel(self.tap_timer_id)
                    self.tap_timer_id = None
                if self.mode == "story":
                    self.save_progress()
                self.transition_to(self.show_main_menu)
        else:
            self.transition_to(self.show_main_menu)

    def check_and_unlock_ach(self, code: str | None):
        if not code:
            return
        try:
            unlocked = self.db.unlock_achievement(code)
            if unlocked:
                messagebox.showinfo("🏆 НОВОЕ ДОСТИЖЕНИЕ!", f"«{unlocked['title']}»\n\n{unlocked['description']}")
        except Exception:
            pass

    # 1. ПРОЛОГ
    def show_prologue(self):
        self.mode = "prologue"
        self.clear_vn_widgets()
        bg = PROLOGUE.get("bg_color", "#161822")
        bg_img = PROLOGUE.get("bg_image", "prologue_class")
        self.set_scene_background(bg_img, bg)

        # Если фон-картинка есть, крепим диалоговую панель прямо поверх bg_label внизу экрана
        container = self.bg_label if self.bg_label.image else self.main_frame

        panel = tk.Frame(container, bg="#11131c", highlightbackground="#f5c542", highlightthickness=2, padx=30, pady=20)
        if self.bg_label.image:
            panel.place(relx=0.5, rely=0.96, anchor="s", relwidth=0.86)
        else:
            panel.pack(side="bottom", fill="x", pady=30)

        tk.Label(
            panel, text=PROLOGUE["title"],
            font=("Segoe UI", 18, "bold"), fg="#f5c542", bg="#11131c", anchor="w"
        ).pack(fill="x", pady=(0, 8))

        tk.Label(
            panel, text=PROLOGUE["text"],
            font=("Segoe UI", 13), fg="#e6e9f0", bg="#11131c", wraplength=int(self.screen_w * 0.8), justify="left", anchor="w"
        ).pack(fill="x", pady=(0, 15))

        for opt in PROLOGUE["options"]:
            btn_text = f"[{opt['key']}]  {opt['text']}"
            action = (
                (lambda: self.transition_to(self.end_boring_prologue))
                if opt["action"] == "boring_end"
                else (lambda: self.transition_to(self.show_main_menu))
            )
            self.key_actions[opt["key"]] = action
            tk.Button(
                panel, text=btn_text, font=("Segoe UI", 13, "bold"),
                fg="#ffffff", bg="#262b3d", activeforeground="#f5c542", activebackground="#383f59",
                bd=0, padx=20, pady=10, anchor="w", cursor="hand2", command=action
            ).pack(fill="x", pady=4)

    def end_boring_prologue(self):
        self.clear_vn_widgets()
        self.set_scene_background(None, "#161822")

        tk.Label(
            self.main_frame, text="Концовка: Образцовый скуф",
            font=("Segoe UI", 28, "bold"), fg="#9aa1b3", bg="#161822"
        ).pack(pady=(80, 20))
        tk.Label(
            self.main_frame,
            text=(
                "Вы провели нудную лекцию строго по методичке. Студенты уснули, партия так и не началась.\n\n"
                "Зачем вы вообще открыли эту игру? :|"
            ),
            font=("Segoe UI", 16), fg="#e6e9f0", bg="#161822", wraplength=900, justify="center"
        ).pack(pady=20)
        tk.Button(
            self.main_frame, text="Вернуться в пролог", font=("Segoe UI", 14, "bold"),
            bg="#2c3142", fg="#ffffff", padx=20, pady=10,
            command=lambda: self.transition_to(self.show_prologue)
        ).pack(pady=30)

        self.root.after(150, lambda: self.check_and_unlock_ach("good_teacher"))

    # 2. ГЛАВНОЕ МЕНЮ 
    def show_main_menu(self):
        self.mode = "menu"
        self.clear_vn_widgets()
        bg = "#161822"
        self.set_scene_background("prologue_frame_2_full_hd", bg)

        container = self.bg_label if self.bg_label.image else self.main_frame
        menu_box = tk.Frame(container, bg="#141722", highlightbackground="#f5c542", highlightthickness=2, padx=40, pady=30)
        if self.bg_label.image:
            menu_box.place(relx=0.5, rely=0.5, anchor="center")
        else:
            menu_box.pack(expand=True)

        tk.Label(
            menu_box, text="🎲 DnD НА ПАРЕ 🎲",
            font=("Segoe UI", 30, "bold"), fg="#f5c542", bg="#141722"
        ).pack(pady=(0, 8))
        tk.Label(
            menu_box, text="Ноутбук открыт. Кубик d21 готов. Главное — не попасться Директору.",
            font=("Segoe UI", 13), fg="#9aa1b3", bg="#141722"
        ).pack(pady=(0, 25))

        menu_items = [
            ("Новая партия", lambda: self.transition_to(self.show_char_creation)),
            ("Продолжить (из PostgreSQL)", self.continue_saved_game),
            ("Зал Славы и Ачивки", lambda: self.transition_to(self.show_achievements_screen)),
            ("Авторы и титры", lambda: self.transition_to(self.show_credits_screen)),
            ("Выход (Esc)", self.on_escape),
        ]
        for label, cmd in menu_items:
            tk.Button(
                menu_box, text=label, font=("Segoe UI", 15, "bold"),
                fg="#ffffff", bg="#2c3142", activebackground="#434a63", activeforeground="#f5c542",
                bd=0, width=32, pady=12, cursor="hand2", command=cmd
            ).pack(pady=8)

    def continue_saved_game(self):
        try:
            save = self.db.load_game()
        except Exception as e:
            messagebox.showerror("Ошибка БД", f"Ошибка загрузки сохранения: {e}")
            return
        if not save:
            messagebox.showinfo("Нет сохранения", "Активных сохранённых партий не найдено!")
            return
        if save["character_id"] not in STORIES:
            messagebox.showwarning("В разработке", "Сюжет этого героя скоро будет добавлен!")
            return

        self.engine = GameEngine(save["character_id"], 1, 0, 0)
        self.engine.hp = save["hp"]
        self.engine.max_hp = save["max_hp"]
        self.engine.mp = save["mp"]
        self.engine.luck = save["luck"]
        self.engine.potions = save["potions_count"]
        self.engine.inventory = save["inventory_items"]
        self.engine.choices_history = save["choices_history"]
        self.current_story = STORIES[save["character_id"]]
        self.current_node_id = save["current_node"]
        self.transition_to(self.render_story_node)

    def show_achievements_screen(self):
        self.clear_vn_widgets()
        bg = "#161822"
        self.set_scene_background(None, bg)

        tk.Label(
            self.main_frame, text="🏆 ДОСТИЖЕНИЯ И АЧИВКИ",
            font=("Segoe UI", 24, "bold"), fg="#f5c542", bg=bg
        ).pack(pady=(10, 15))

        canvas = tk.Canvas(self.main_frame, bg="#1e2230", highlightthickness=0)
        scrollbar = tk.Scrollbar(self.main_frame, orient="vertical", command=canvas.yview)
        scroll_frame = tk.Frame(canvas, bg="#1e2230")

        scroll_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scroll_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True, padx=(20, 0))
        scrollbar.pack(side="right", fill="y", padx=(0, 20))

        try:
            achs = self.db.get_all_achievements()
        except Exception:
            achs = []

        for a in achs:
            unlocked = a["unlocked_at"] is not None
            color = "#52e396" if unlocked else "#6c7285"
            prefix = "✅" if unlocked else "🔒"
            row = tk.Frame(scroll_frame, bg="#262b3d", padx=15, pady=8)
            row.pack(fill="x", pady=4, padx=10)
            tk.Label(row, text=f"{prefix} {a['title']}", font=("Segoe UI", 13, "bold"), fg=color, bg="#262b3d").pack(anchor="w")
            tk.Label(row, text=a["description"], font=("Segoe UI", 11), fg="#d0d5e2", bg="#262b3d").pack(anchor="w")

        tk.Button(
            self.main_frame, text="← Назад в меню", font=("Segoe UI", 13, "bold"),
            bg="#2c3142", fg="#ffffff", padx=20, pady=10,
            command=lambda: self.transition_to(self.show_main_menu)
        ).pack(pady=15)

    def show_credits_screen(self):
        self.clear_vn_widgets()
        bg = "#161822"
        self.set_scene_background(None, bg)

        tk.Label(
            self.main_frame, text="🎬 НАД ИГРОЙ РАБОТАЛИ (ПОКА ШЛА ПАРА) 🎬",
            font=("Segoe UI", 24, "bold"), fg="#f5c542", bg=bg
        ).pack(pady=(20, 25))

        credits_data = [
            (
                "🦆 DarkMoon — Та самая Утка (Добрый, позитивный и совсем не агрессивный Босс, Главный по коду, Архитектор фонов и иконок)",
                "Написала код на голом энтузиазме и любви к хлебушку, наВАЙБкодила 49 локаций и весь лут (кроме оружия, у нее же лапки) "
                "и лично заложила свой характер в утиный клюв. Уровень угрозы: SSQ (Super Sonic Quack)."
            ),
            (
                "⚔️ Шамазавр — Охотник на дедлайны и Художник персонажей",
                "Рисовал героев с таким же стильным пафосом, с каким Данте ест пиццу под градом пуль. "
                "Его стилус заряжен демонической энергией Devil Trigger, а в голове вечно играет «Bury the Light»."
            ),
            (
                "🍅 ezhurniy — Повелительница ленты рекомендаций TikTok и Художница персонажей",
                "Вдохновлялась лучшими шедеврами из ТикТока под автора и звук «@cvtxexe» и «первый скилл», а также наглядно опровергает доброту босса своим «67». "
                "Рисует арты с вайбом абсолютного недоумения, после которых хочется сказать только одно: «Absolute Cinema»."
            ),

        ]

        for role_title, funny_desc in credits_data:
            card = tk.Frame(self.main_frame, bg="#1e2230", highlightbackground="#3b415c", highlightthickness=1, padx=25, pady=15)
            card.pack(fill="x", padx=80, pady=10)

            tk.Label(
                card, text=role_title,
                font=("Segoe UI", 14, "bold"), fg="#52e396", bg="#1e2230", anchor="w"
            ).pack(fill="x", pady=(0, 6))

            tk.Label(
                card, text=funny_desc,
                font=("Segoe UI", 12), fg="#e6e9f0", bg="#1e2230", wraplength=1050, justify="left", anchor="w"
            ).pack(fill="x")

        tk.Button(
            self.main_frame, text="← Назад в меню", font=("Segoe UI", 13, "bold"),
            bg="#2c3142", fg="#ffffff", padx=25, pady=10, cursor="hand2",
            command=lambda: self.transition_to(self.show_main_menu)
        ).pack(pady=25)

# 3. СОЗДАНИЕ ПЕРСОНАЖА (0 -> 10 ОЧКОВ) 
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
        cid = self.selected_char.get()
        if cid not in STORIES:
            messagebox.showinfo("В разработке", "Этот персонаж скоро будет добавлен. Выберите Вредную девочку, Мальчика из леса или Биоволка!")
            return
        total = self.pts_hp.get() + self.pts_mp.get() + self.pts_luck.get()
        if total != 10:
            messagebox.showwarning("Распределите очки", f"Нужно распределить ровно 10 очков! Сейчас: {total}.")
            return
        if self.pts_hp.get() < 1:
            messagebox.showwarning("Нулевое здоровье", "Вложите минимум 1 очко в ХП, иначе герой погибнет на старте!")
            return

        self.engine = GameEngine(cid, self.pts_hp.get(), self.pts_mp.get(), self.pts_luck.get())
        self.current_story = STORIES[cid]
        self.current_node_id = self.current_story["start_node"]
        self.save_progress()
        self.transition_to(self.render_story_node)

    def save_progress(self):
        if not self.engine:
            return
        try:
            node = self.current_story["nodes"].get(self.current_node_id, {})
            self.db.save_game({
                "character_id": self.engine.char_id,
                "character_name": self.engine.char_name,
                "weapon_name": self.engine.weapon,
                "current_node": self.current_node_id,
                "step_number": node.get("step", 1),
                "hp": self.engine.hp,
                "max_hp": self.engine.max_hp,
                "mp": self.engine.mp,
                "luck": self.engine.luck,
                "potions_count": self.engine.potions,
                "inventory_items": self.engine.inventory,
                "choices_history": self.engine.choices_history,
            })
        except Exception:
            pass

    # 4. ВЕРХНЯЯ ПАНЕЛЬ СТАТОВ И РЮКЗАК-СЕТКА 
    def render_hud(self, container):
        hud = tk.Frame(container, bg="#11131c", highlightbackground="#3b415c", highlightthickness=1, padx=20, pady=10)
        if self.bg_label.image:
            hud.place(relx=0.5, rely=0.02, anchor="n", relwidth=0.92)
        else:
            hud.pack(fill="x", pady=(0, 20))

        stats_text = (
            f"Герой: {self.engine.char_name}  |  ❤️ HP: {self.engine.hp}/{self.engine.max_hp}  |  "
            f"💧 MP: {self.engine.mp}  |  🍀 Удача: {self.engine.luck}  |  🧪 Хилки: {self.engine.potions}"
        )
        tk.Label(hud, text=stats_text, font=("Segoe UI", 12, "bold"), fg="#e6e9f0", bg="#11131c").pack(side="left")

        tk.Button(
            hud, text="🎒 Рюкзак [I]", font=("Segoe UI", 11, "bold"),
            bg="#2c3142", fg="#f5c542", bd=0, padx=14, pady=4, cursor="hand2",
            command=self.open_inventory
        ).pack(side="right")

    def open_inventory(self):
        if not self.engine or self.mode not in ("story", "combat"):
            return
        potion_info = CHARACTER_POTIONS.get(
            self.engine.char_id,
            {"name": "Лечебное зелье", "desc": "Восстанавливает +12 HP.", "icon": None}
        )

        def on_heal():
            self.save_progress()
            if self.mode == "story":
                self.render_story_node()

        open_backpack_modal(self.root, self.engine, self.assets, potion_info, on_heal)

 # 5. СЮЖЕТНЫЕ ШАГИ (1-9)
    def render_story_node(self):
        self.mode = "story"
        self.clear_vn_widgets()
        node = self.current_story["nodes"][self.current_node_id]
        bg = node.get("bg_color", "#161822")
        bg_img = node.get("bg_image")
        self.set_scene_background(bg_img, bg)

        container = self.bg_label if self.bg_label.image else self.main_frame
        self.render_hud(container)

        panel = tk.Frame(container, bg="#11131c", highlightbackground="#f5c542", highlightthickness=2, padx=28, pady=18)
        if self.bg_label.image:
            panel.place(relx=0.5, rely=0.97, anchor="s", relwidth=0.88)
        else:
            panel.pack(side="bottom", fill="x", pady=20)

        tk.Label(
            panel, text=f"{node['title']}  (Шаг {node['step']}/10)",
            font=("Segoe UI", 17, "bold"), fg="#f5c542", bg="#11131c", anchor="w"
        ).pack(fill="x", pady=(0, 6))

        tk.Label(
            panel, text=node["text"],
            font=("Segoe UI", 13), fg="#eef1f8", bg="#11131c",
            wraplength=int(self.screen_w * 0.82), justify="left", anchor="w"
        ).pack(fill="x", pady=(0, 12))

        for idx, opt in enumerate(node["options"], start=1):
            key = str(idx)
            action = lambda o=opt: self.handle_option(o)
            self.key_actions[key] = action
            tk.Button(
                panel, text=f"[{key}]  {opt['text']}",
                font=("Segoe UI", 12, "bold"), fg="#ffffff", bg="#262b3d",
                activeforeground="#f5c542", activebackground="#383f59",
                bd=0, padx=18, pady=9, anchor="w", cursor="hand2", command=action
            ).pack(fill="x", pady=4)

    def handle_option(self, opt: dict):
        regen = CHARACTERS[self.engine.char_id]["mp_regen_per_step"]
        if regen:
            self.engine.mp += regen

        if opt.get("ach"):
            self.check_and_unlock_ach(opt["ach"])

        otype = opt["type"]

        if otype == "move":
            self.engine.choices_history.append(opt["text"])
            messagebox.showinfo("Результат", opt["result_text"])
            self.advance_to_node(opt["next"])

        elif otype == "check":
            res = self.engine.roll_d21(opt.get("stat", "luck"), opt["difficulty"])
            reroll_note = " (Переброс бабушкиной скалкой!)" if res["rerolled"] else ""
            roll_info = (
                f"🎲 Бросок кубика d21: {res['raw']}{reroll_note} + Стат ({res['stat']}) + Бонус ({res['bonus']}) = {res['total']} "
                f"(Нужно: {res['difficulty']})\n\n"
            )
            if res["success"]:
                msg = roll_info + "✅ УСПЕХ!\n" + opt["success_text"]
                if opt.get("success_item"):
                    self.engine.inventory.append(opt["success_item"])
                    msg += f"\n\n🎁 Получен предмет: {opt['success_item']['name']}"
                if opt.get("success_potion"):
                    self.engine.potions += 1
                    msg += "\n\n🧪 Вы нашли хилку (+1 в рюкзак)!"
                if opt.get("success_dice_bonus"):
                    self.engine.extra_dice_bonus += opt["success_dice_bonus"]
                if opt.get("success_damage_bonus"):
                    self.engine.extra_damage_bonus += opt["success_damage_bonus"]
                messagebox.showinfo("Проверка пройдена!", msg)
                self.advance_to_node(opt["success_next"])
            else:
                dmg = opt.get("fail_damage", 0)
                self.engine.hp = max(0, self.engine.hp - dmg)
                msg = roll_info + "❌ ПРОВАЛ!\n" + opt["fail_text"]
                messagebox.showwarning("Провал проверки!", msg)
                if self.engine.hp <= 0:
                    self.finish_game("Поражение в пути", "died_early", "Ваше здоровье упало до 0! Партия окончена.")
                    return
                self.advance_to_node(opt["fail_next"])

        elif otype == "trick":
            self.start_trick_tap(opt)

        elif otype == "combat":
            enemy = dict(opt["enemy"])
            node_bg = self.current_story["nodes"][self.current_node_id].get("bg_image")
            self.start_combat(enemy, opt["next"], is_director=False, bg_image=node_bg)

        elif otype == "to_boss":
            self.start_director_finale()

    def advance_to_node(self, next_id: str):
        if next_id == "jail_end":
            self.finish_game("За решёткой", "died_early", "Вас поймала стража! Приключение закончилось в камере.")
            return
        self.current_node_id = next_id
        self.save_progress()
        self.transition_to(self.render_story_node)

    # 6. СЛОЖНЫЙ ТРЮК (ТАПАЛКА НА 7 СЕКУНД)
    def start_trick_tap(self, opt: dict):
        self.mode = "trick"
        self.trick_data = opt
        self.tap_clicks = 0
        self.tap_timestamps = []
        self.tap_time_left = float(opt["duration"])
        self.clear_vn_widgets()

        node_bg = self.current_story["nodes"][self.current_node_id].get("bg_image")
        self.set_scene_background(node_bg, "#29181e")
        container = self.bg_label if self.bg_label.image else self.main_frame

        box = tk.Frame(container, bg="#141722", highlightbackground="#f5c542", highlightthickness=2, padx=40, pady=25)
        if self.bg_label.image:
            box.place(relx=0.5, rely=0.5, anchor="center")
        else:
            box.pack(expand=True)

        tk.Label(box, text="⚡ СЛОЖНЫЙ ТРЮК! ТАПАЙ КАК МОЖНО БЫСТРЕЕ! ⚡", font=("Segoe UI", 20, "bold"), fg="#f5c542", bg="#141722").pack(pady=10)
        tk.Label(box, text=f"Цель: набрать {opt['target_clicks']} кликов за {opt['duration']} сек!", font=("Segoe UI", 15), fg="#fff", bg="#141722").pack(pady=8)

        self.lbl_timer = tk.Label(box, text=f"Время: {self.tap_time_left:.1f} сек", font=("Segoe UI", 22, "bold"), fg="#ff6b6b", bg="#141722")
        self.lbl_timer.pack(pady=10)

        self.lbl_clicks = tk.Label(box, text="Клики: 0", font=("Segoe UI", 26, "bold"), fg="#52e396", bg="#141722")
        self.lbl_clicks.pack(pady=10)

        tk.Button(
            box, text="🔥 ЖМИ СЮДА ИЛИ ПРОБЕЛ! 🔥", font=("Segoe UI", 18, "bold"),
            bg="#d94848", fg="#ffffff", activebackground="#ff5959", padx=35, pady=18, command=self.on_tap
        ).pack(pady=15)

        self.tick_tap_timer()

    #  7. ПОШАГОВЫЙ БОЙ (ТАПАЛКА РАУНД 10 СЕК) 
    def start_combat(self, enemy: dict, next_node: str, is_director: bool = False, bg_image: str | None = None):
        self.combat_enemy = enemy
        self.combat_enemy["max_hp"] = enemy["hp"]
        self.combat_next_node = next_node
        self.is_director_fight = is_director
        self.combat_bg_image = bg_image
        self.start_combat_round()

    def start_combat_round(self):
        self.clear_vn_widgets()
        self.mode = "combat"
        self.tap_clicks = 0
        self.tap_timestamps = []
        self.tap_time_left = 10.0

        bg = "#261318" if self.is_director_fight else "#1e1626"
        self.set_scene_background(self.combat_bg_image, bg)
        container = self.bg_label if self.bg_label.image else self.main_frame

        self.render_hud(container)

        box = tk.Frame(container, bg="#141722", highlightbackground="#ff4d4d", highlightthickness=2, padx=35, pady=18)
        if self.bg_label.image:
            box.place(relx=0.5, rely=0.96, anchor="s", relwidth=0.75)
        else:
            box.pack(expand=True)

        tk.Label(box, text=f"⚔️ БОЙ: {self.combat_enemy['name']} ⚔️", font=("Segoe UI", 20, "bold"), fg="#ff6b6b", bg="#141722").pack(pady=4)
        tk.Label(
            box,
            text=f"HP врага: {self.combat_enemy['hp']} / {self.combat_enemy['max_hp']}   |   Урон врага: {self.combat_enemy['damage']}",
            font=("Segoe UI", 14, "bold"), fg="#f5c542", bg="#141722"
        ).pack(pady=4)
        tk.Label(box, text="0–40: Промах (1) | 41–70: Слабый | 71–99: Хороший | 100+: КРИТ (21)!", font=("Segoe UI", 11), fg="#b0b5c4", bg="#141722").pack(pady=2)

        self.lbl_timer = tk.Label(box, text="Раунд: 10.0 сек", font=("Segoe UI", 20, "bold"), fg="#ff6b6b", bg="#141722")
        self.lbl_timer.pack(pady=6)

        self.lbl_clicks = tk.Label(box, text="Клики: 0", font=("Segoe UI", 24, "bold"), fg="#52e396", bg="#141722")
        self.lbl_clicks.pack(pady=6)

        tk.Button(
            box, text="⚔️ АТАКОВАТЬ (ЛКМ ИЛИ ПРОБЕЛ) ⚔️", font=("Segoe UI", 16, "bold"),
            bg="#c93b3b", fg="#ffffff", activebackground="#eb4d4d", padx=35, pady=14, command=self.on_tap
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
        self.lbl_clicks.config(text=f"Клики: {self.tap_clicks}")

    def trigger_anticheat(self):
        """Блокирует сторонний автокликер, обнуляет клики и штрафует героя."""
        if self.tap_timer_id:
            self.root.after_cancel(self.tap_timer_id)
            self.tap_timer_id = None

        prev_mode = self.mode
        self.mode = "story"
        self.tap_clicks = 0
        self.tap_timestamps = []
        self.check_and_unlock_ach("anticheat_caught")

        if self.engine:
            self.engine.hp = max(0, self.engine.hp - 10)

        messagebox.showerror(
            "🚨 ОБНАРУЖЕН АВТОКЛИКЕР! 🚨",
            "Эй, полегче! Пальцы не могут кликать со скоростью пулемёта (>16 кл/сек).\n\n"
            "Директор заметил читерство: все клики за раунд ОБНУЛЕНЫ, а вы получаете линейкой по рукам (-10 HP)!"
        )

        if self.engine and self.engine.hp <= 0:
            self.finish_game("Бан за автокликер", "anticheat_caught", "Директор конфисковал вашу мышку и отчислил за читерство!")
            return

        if prev_mode == "combat":
            self.start_combat_round()
        elif prev_mode == "trick":
            self.advance_to_node(self.trick_data["fail_next"])

    def tick_tap_timer(self):
        if self.tap_time_left > 0:
            self.tap_time_left = max(0.0, round(self.tap_time_left - 0.1, 1))
            prefix = "Раунд" if self.mode == "combat" else "Время"
            self.lbl_timer.config(text=f"{prefix}: {self.tap_time_left:.1f} сек")
            self.tap_timer_id = self.root.after(100, self.tick_tap_timer)
        else:
            if self.mode == "trick":
                self.finish_trick_tap()
            elif self.mode == "combat":
                self.finish_combat_round()

    def finish_trick_tap(self):
        self.mode = "story"
        opt = self.trick_data
        if self.tap_clicks >= opt["target_clicks"]:
            messagebox.showinfo("Трюк удался!", f"Вы натапали {self.tap_clicks} раз!\n\n{opt['success_text']}")
            self.advance_to_node(opt["success_next"])
        else:
            dmg = opt.get("fail_damage", 0)
            self.engine.hp = max(0, self.engine.hp - dmg)
            messagebox.showwarning("Провал трюка!", f"Вы набрали только {self.tap_clicks} из {opt['target_clicks']}!\n\n{opt['fail_text']}")
            if self.engine.hp <= 0:
                self.finish_game("Поражение в пути", "died_early", "Вы не пережили неудачный трюк!")
                return
            self.advance_to_node(opt["fail_next"])

    def finish_combat_round(self):
        self.mode = "story"
        res = self.engine.evaluate_combat_round(self.tap_clicks, self.combat_enemy["damage"])
        if res["effective_clicks"] >= 100:
            self.check_and_unlock_ach("fast_fingers")

        self.combat_enemy["hp"] = max(0, self.combat_enemy["hp"] - res["dmg_to_enemy"])

        summary = (
            f"Кликов (с учётом бонусов): {res['effective_clicks']}\n"
            f"{res['status']}\n\n"
            f"💥 Вы нанесли врагу: {res['dmg_to_enemy']} урона (осталось HP врага: {self.combat_enemy['hp']})\n"
            f"🩸 Враг нанёс вам: {res['dmg_to_player']} урона (ваше HP: {self.engine.hp}/{self.engine.max_hp})"
        )
        messagebox.showinfo("Итог раунда", summary)

        if self.engine.hp <= 0:
            if self.is_director_fight:
                self.finish_game("Уволен Директором", DIRECTOR_BOSS["defeat_ach"], "Директор забрал ноутбук и выписал приказ об увольнении!")
            else:
                self.finish_game("Поражение в бою", "died_early", f"Вас одолел {self.combat_enemy['name']}!")
            return

        if self.combat_enemy["hp"] <= 0:
            if self.is_director_fight:
                self.check_and_unlock_ach(self.current_story["victory_ach"])
                self.finish_game("Победа над Директором!", DIRECTOR_BOSS["victory_ach"], "Невероятно! Вы отбились от Директора и спасли партию!")
            else:
                drop = self.engine.generate_loot(self.combat_enemy.get("loot"))
                loot_msg = f"🏆 Победа над врагом: {self.combat_enemy['name']}!\n\n🎁 Выпал трофей: «{drop['item']['name']}»\n({drop['item']['desc']})"
                if drop["got_potion"]:
                    loot_msg += f"\n\n🧪 Бонусный дроп: Хилка ({drop['potion_name']})!"
                messagebox.showinfo("Победа и трофеи!", loot_msg)
                self.advance_to_node(self.combat_next_node)
        else:
            if messagebox.askyesno("Бой продолжается!", "Враг ещё на ногах! Использовать хилку перед следующим раундом?"):
                ok, msg = self.engine.use_potion()
                messagebox.showinfo("Рюкзак", msg)
            self.start_combat_round()
            
# 8. ШАГ 10: ВНЕЗАПНОЕ ПОЯВЛЕНИЕ ДИРЕКТОРА
    def start_director_finale(self):
        self.clear_vn_widgets()
        bg = "#290f14"
        boss_img = DIRECTOR_BOSS.get("bg_image", "boss_director")
        self.set_scene_background(boss_img, bg)
        container = self.bg_label if self.bg_label.image else self.main_frame

        panel = tk.Frame(container, bg="#141722", highlightbackground="#ff4d4d", highlightthickness=2, padx=30, pady=20)
        if self.bg_label.image:
            panel.place(relx=0.5, rely=0.96, anchor="s", relwidth=0.86)
        else:
            panel.pack(expand=True)

        transition_text = DIRECTOR_BOSS["intro_transitions"][self.engine.char_id]

        tk.Label(panel, text="Шаг 10: ВНЕЗАПНАЯ ПРОВЕРКА!", font=("Segoe UI", 22, "bold"), fg="#ff4d4d", bg="#141722").pack(pady=(5, 10))
        tk.Label(panel, text=transition_text, font=("Segoe UI", 14, "italic"), fg="#f5c542", bg="#141722", wraplength=1000).pack(pady=8)
        tk.Label(panel, text=DIRECTOR_BOSS["scene_text"], font=("Segoe UI", 14), fg="#ffffff", bg="#141722", wraplength=1000).pack(pady=10)

        boss_enemy = {
            "name": DIRECTOR_BOSS["name"],
            "hp": DIRECTOR_BOSS["hp"],
            "damage": DIRECTOR_BOSS["damage"],
        }
        tk.Button(
            panel, text="⚔️ ВСТУПИТЬ В ФИНАЛЬНЫЙ БОЙ С ДИРЕКТОРОМ! ⚔️",
            font=("Segoe UI", 15, "bold"), bg="#b82525", fg="#ffffff", padx=25, pady=12,
            command=lambda: self.start_combat(boss_enemy, "", is_director=True, bg_image=boss_img)
        ).pack(pady=15)

    # 9. ЭКРАН КОНЦОВКИ
    def finish_game(self, title: str, ach_code: str, description: str):
        self.mode = "endgame"
        self.clear_vn_widgets()
        bg = "#161822"
        self.set_scene_background(None, bg)

        try:
            self.db.delete_save()
            self.db.add_history(self.engine.char_name, title, self.engine.max_clicks_record)
        except Exception:
            pass

        self.check_and_unlock_ach(ach_code)

        tk.Label(self.main_frame, text=f"КОНЦОВКА: {title}", font=("Segoe UI", 28, "bold"), fg="#f5c542", bg=bg).pack(pady=(60, 20))
        tk.Label(self.main_frame, text=description, font=("Segoe UI", 16), fg="#e6e9f0", bg=bg, wraplength=950).pack(pady=20)
        tk.Label(
            self.main_frame,
            text=f"Герой: {self.engine.char_name}  |  Рекорд кликов за 10 сек: {self.engine.max_clicks_record}",
            font=("Segoe UI", 13), fg="#9aa1b3", bg=bg
        ).pack(pady=10)

        tk.Button(
            self.main_frame, text="В главное меню", font=("Segoe UI", 15, "bold"),
            bg="#2c3142", fg="#ffffff", padx=25, pady=12,
            command=lambda: self.transition_to(self.show_main_menu)
        ).pack(pady=30)

if __name__ == "__main__":
    root = tk.Tk()
    app = DnDGameApp(root)
    root.mainloop()