import random
from story_data.characters import CHARACTERS
from story_data.loot_pool import CHARACTER_POTIONS, DEFAULT_FUNNY_LOOT, HEAL_AMOUNT


class GameEngine:
    def __init__(self, char_id: str, hp_pts: int, mp_pts: int, luck_pts: int):
        char = CHARACTERS[char_id]
        self.char_id = char_id
        self.char_name = char["name"]
        self.weapon = char["weapon"]

        # Конвертация 10 распределенных очков (минимум 1 в HP)
        self.max_hp = hp_pts * 5 + char["bonus_hp"]
        self.hp = self.max_hp
        self.mp = mp_pts * 2 + char["bonus_mp"]
        self.luck = luck_pts + char["bonus_luck"]

        self.potions = 1  # Стартовая хилка в кармане
        self.inventory = [
            {
                "name": f"Оружие: {self.weapon}",
                "desc": char["passive_desc"],
                "icon": char.get("weapon_icon"),
            }
        ]
        self.choices_history = []
        self.max_clicks_record = 0
        self.granny_reroll_used = False
        self.extra_dice_bonus = char["dice_bonus"]
        self.extra_damage_bonus = 0

    def roll_d21(self, stat_type: str = "luck", difficulty: int = 13):
        """Бросок кубика d21 с учетом характеристик и пассивок."""
        raw_roll = random.randint(1, 21)

        # Пассивка Бабушки: переброс единицы 1 раз за партию
        rerolled = False
        if raw_roll == 1 and self.char_id == "granny" and not self.granny_reroll_used:
            self.granny_reroll_used = True
            raw_roll = random.randint(1, 21)
            rerolled = True

        stat_val = self.mp if stat_type == "mp" else self.luck
        total = raw_roll + stat_val + self.extra_dice_bonus

        if raw_roll == 21:
            success = True
        elif raw_roll == 1:
            success = False
        else:
            success = total >= difficulty

        return {
            "raw": raw_roll,
            "stat": stat_val,
            "bonus": self.extra_dice_bonus,
            "total": total,
            "difficulty": difficulty,
            "success": success,
            "rerolled": rerolled,
        }

    def evaluate_combat_round(self, raw_clicks: int, enemy_damage: int):
        """Расчет 10-секундного раунда тапалки по порогам 0-40 / 41-70 / 71-99 / 100+."""
        char = CHARACTERS[self.char_id]
        effective_clicks = int(raw_clicks * char["click_multiplier"])
        crit_threshold = 100 + char["crit_threshold_mod"]

        if effective_clicks > self.max_clicks_record:
            self.max_clicks_record = effective_clicks

        if effective_clicks <= 40:
            # Критическая неудача (1 на d21)
            dmg_to_enemy = 0
            dmg_to_player = int(enemy_damage * 1.5)
            status = "КРИТИЧЕСКАЯ НЕУДАЧА! Вы промахнулись!"
        elif effective_clicks <= 70:
            # Слабый удар
            dmg_to_enemy = int((5 + self.extra_damage_bonus) * char["crit_damage_mult"])
            dmg_to_player = enemy_damage
            status = "Слабый удар! Враг больно бьет в ответ."
        elif effective_clicks <= crit_threshold - 1:
            # Хороший удар
            bonus = 2 if self.char_id == "girl" else 0
            dmg_to_enemy = int((12 + bonus + self.extra_damage_bonus) * char["crit_damage_mult"])
            dmg_to_player = max(1, enemy_damage // 2)
            status = "Хороший удар! Вы частично заблокировали атаку врага."
        else:
            # Критическая удача (21 на d21)
            dmg_to_enemy = int((22 + self.extra_damage_bonus) * char["crit_damage_mult"])
            dmg_to_player = 0
            status = "КРИТИЧЕСКАЯ УДАЧА! Враг оглушен и пропускает ход!"

        self.hp = max(0, self.hp - dmg_to_player)
        return {
            "effective_clicks": effective_clicks,
            "dmg_to_enemy": dmg_to_enemy,
            "dmg_to_player": dmg_to_player,
            "status": status,
        }

    def generate_loot(self, custom_loot_pool=None):
        """Выдает 100% юморной трофей + 35% (+ удача) шанс на индивидуальную хилку героя."""
        pool = custom_loot_pool if custom_loot_pool else DEFAULT_FUNNY_LOOT
        item = random.choice(pool)
        self.inventory.append(item)

        heal_chance = min(0.75, 0.35 + max(0, self.luck) * 0.03)
        got_potion = random.random() < heal_chance
        potion_name = None
        if got_potion:
            self.potions += 1
            potion_data = CHARACTER_POTIONS.get(self.char_id)
            potion_name = potion_data["name"] if potion_data else "Лечебное зелье"

        return {"item": item, "got_potion": got_potion, "potion_name": potion_name}

    def use_potion(self):
        """Использует хилку из инвентаря."""
        if self.potions <= 0:
            return False, "В инвентаре нет хилок!"
        if self.hp >= self.max_hp:
            return False, "Здоровье уже на максимуме!"
        self.potions -= 1
        healed = min(HEAL_AMOUNT, self.max_hp - self.hp)
        self.hp += healed
        return True, f"Вы использовали хилку и восстановили +{healed} HP!"

