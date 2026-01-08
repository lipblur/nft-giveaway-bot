import asyncio
import sqlite3
import datetime
import random
import os
import sys
import signal
import time
from typing import Dict, List, Tuple, Optional
from aiogram import Bot, Dispatcher, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from aiogram.filters import Command
from aiogram.utils.keyboard import ReplyKeyboardBuilder
import logging

# ========== НАСТРОЙКА ЛОГГИРОВАНИЯ ==========
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('bot.log', encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# ========== КОНФИГУРАЦИЯ ==========
# Берем переменные из окружения, если нет - используем значения по умолчанию
BOT_TOKEN = os.getenv('BOT_TOKEN', "8360278783:AAENL0UFKOVDbfmUW0TsqQeqMblqVcZhcdA")
ADMIN_ID = int(os.getenv('ADMIN_ID', "6175609205"))

# Проверяем токен
if BOT_TOKEN == "YOUR_BOT_TOKEN_HERE" or BOT_TOKEN == "":
    logger.error("❌ ERROR: BOT_TOKEN is not set!")
    logger.error("Please set BOT_TOKEN environment variable")
    sys.exit(1)

logger.info(f"✅ Bot starting...")
logger.info(f"✅ Admin ID: {ADMIN_ID}")
logger.info(f"✅ Token (first 10 chars): {BOT_TOKEN[:10]}...")

VIP_LEVELS = {
    0: "Новичок 🟢",
    1: "Искатель приключений 🔵",
    2: "Храбрый воин ⚔️",
    3: "Благородный рыцарь 🛡️",
    4: "Могучий герой 🦸",
    5: "Мудрый маг 🔮",
    6: "Великий архимаг 🌟",
    7: "Владыка стихий 🌪️",
    8: "Повелитель времени ⏳",
    9: "Бессмертный легионер 💀",
    10: "Верховный легенда 🐉",
    11: "ВСЕЛЕНСКИЙ БОГ 🌌"
}

VIP_MULTIPLIER = {
    0: 1.0, 1: 1.07, 2: 1.15, 3: 1.24, 4: 1.34,
    5: 1.45, 6: 1.57, 7: 1.7, 8: 1.85, 9: 2.0,
    10: 2.3, 11: 3.0
}

DAILY_BONUS = {
    0: 15, 1: 25, 2: 40, 3: 60, 4: 85,
    5: 115, 6: 150, 7: 190, 8: 235, 9: 285,
    10: 350, 11: 500
}

VIP_REQUIREMENTS = {
    0: 0, 1: 150, 2: 500, 3: 1500, 4: 4000,
    5: 10000, 6: 25000, 7: 60000, 8: 150000,
    9: 350000, 10: 800000, 11: 2000000
}

# ========== БАЗА ДАННЫХ ==========
class DatabaseManager:
    def __init__(self, db_name: str = 'nft_bot.db'):
        self.db_name = db_name
        self.conn = sqlite3.connect(db_name, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.cursor = self.conn.cursor()
        self.initialize_database()
    
    def initialize_database(self) -> None:
        tables = [
            """CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                last_name TEXT,
                score BIGINT DEFAULT 100,
                vip_level INTEGER DEFAULT 0,
                daily_date TEXT,
                total_games INTEGER DEFAULT 0,
                games_won INTEGER DEFAULT 0,
                total_winnings BIGINT DEFAULT 0,
                total_losses BIGINT DEFAULT 0,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                last_active DATETIME DEFAULT CURRENT_TIMESTAMP,
                is_admin BOOLEAN DEFAULT FALSE,
                is_banned BOOLEAN DEFAULT FALSE,
                ban_reason TEXT
            )""",
            
            """CREATE TABLE IF NOT EXISTS game_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                game_name TEXT,
                game_category TEXT,
                win_amount INTEGER,
                vip_level INTEGER,
                multiplier REAL,
                result TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )""",
            
            """CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                transaction_type TEXT,
                amount INTEGER,
                description TEXT,
                admin_id INTEGER,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )""",
            
            """CREATE TABLE IF NOT EXISTS daily_bonuses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                bonus_amount INTEGER,
                vip_level INTEGER,
                streak_days INTEGER DEFAULT 1,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )"""
        ]
        
        for table_sql in tables:
            self.cursor.execute(table_sql)
        
        self.add_user_if_not_exists(
            user_id=ADMIN_ID,
            username="admin",
            first_name="Админ",
            last_name="Системы",
            is_admin=True,
            initial_score=100000
        )
        
        self.conn.commit()
    
    def add_user_if_not_exists(self, user_id: int, username: str, first_name: str, 
                               last_name: str = "", is_admin: bool = False, 
                               initial_score: int = 100) -> bool:
        self.cursor.execute(
            "SELECT user_id FROM users WHERE user_id = ?", 
            (user_id,)
        )
        
        if not self.cursor.fetchone():
            self.cursor.execute(
                """INSERT INTO users 
                (user_id, username, first_name, last_name, score, vip_level, is_admin) 
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (user_id, username, first_name, last_name, initial_score, 
                 11 if is_admin else 0, is_admin)
            )
            self.conn.commit()
            return True
        return False
    
    def get_user(self, user_id: int) -> Optional[Dict]:
        self.cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        row = self.cursor.fetchone()
        return dict(row) if row else None
    
    def update_user_score(self, user_id: int, amount: int, 
                         transaction_type: str = "game", 
                         description: str = "") -> Tuple[bool, int]:
        try:
            self.cursor.execute(
                "UPDATE users SET score = score + ?, last_active = CURRENT_TIMESTAMP WHERE user_id = ?",
                (amount, user_id)
            )
            
            if transaction_type != "game":
                self.cursor.execute(
                    """INSERT INTO transactions 
                    (user_id, transaction_type, amount, description, admin_id) 
                    VALUES (?, ?, ?, ?, ?)""",
                    (user_id, transaction_type, amount, description, ADMIN_ID)
                )
            
            if amount > 0:
                self.cursor.execute(
                    "UPDATE users SET total_winnings = total_winnings + ? WHERE user_id = ?",
                    (amount, user_id)
                )
            else:
                self.cursor.execute(
                    "UPDATE users SET total_losses = total_losses - ? WHERE user_id = ?",
                    (amount, user_id)
                )
            
            self.conn.commit()
            
            self.cursor.execute("SELECT score FROM users WHERE user_id = ?", (user_id,))
            result = self.cursor.fetchone()
            new_balance = result[0] if result else 0
            return True, new_balance
            
        except Exception as e:
            logger.error(f"Error updating score: {e}")
            return False, 0
    
    def record_game_history(self, user_id: int, game_name: str, game_category: str,
                           win_amount: int, vip_level: int,
                           multiplier: float, result: str = "") -> None:
        self.cursor.execute(
            """INSERT INTO game_history 
            (user_id, game_name, game_category, win_amount, 
             vip_level, multiplier, result) 
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (user_id, game_name, game_category, win_amount,
             vip_level, multiplier, result)
        )
        
        self.cursor.execute(
            "UPDATE users SET total_games = total_games + 1 WHERE user_id = ?",
            (user_id,)
        )
        
        if win_amount > 0:
            self.cursor.execute(
                "UPDATE users SET games_won = games_won + 1 WHERE user_id = ?",
                (user_id,)
            )
        
        self.conn.commit()
    
    def check_and_update_vip(self, user_id: int) -> Tuple[bool, int, int]:
        user = self.get_user(user_id)
        if not user:
            return False, 0, 0
        
        current_level = user['vip_level']
        current_score = user['score']
        new_level = current_level
        
        for level in sorted(VIP_REQUIREMENTS.keys(), reverse=True):
            if current_score >= VIP_REQUIREMENTS[level]:
                new_level = level
                break
        
        if new_level > current_level:
            self.cursor.execute(
                "UPDATE users SET vip_level = ? WHERE user_id = ?",
                (new_level, user_id)
            )
            
            self.conn.commit()
            return True, current_level, new_level
        
        return False, current_level, current_level
    
    def get_top_players_admin(self, limit: int = 20) -> List[Dict]:
        """Получить топ игроков для админ-панели"""
        self.cursor.execute("""
            SELECT 
                u.user_id,
                u.username,
                u.first_name,
                u.score,
                u.vip_level,
                u.total_games,
                u.games_won,
                u.total_winnings,
                DATE(u.last_active) = DATE('now') as active_today,
                CASE 
                    WHEN DATE(u.last_active) = DATE('now') THEN '✅'
                    ELSE '❌'
                END as active_status
            FROM users u
            WHERE u.is_banned = FALSE
            ORDER BY u.score DESC
            LIMIT ?
        """, (limit,))
        rows = self.cursor.fetchall()
        return [dict(row) for row in rows]
    
    def get_player_position(self, user_id: int) -> int:
        """Получить позицию игрока в рейтинге"""
        self.cursor.execute("""
            SELECT position FROM (
                SELECT user_id, ROW_NUMBER() OVER (ORDER BY score DESC) as position
                FROM users WHERE is_banned = FALSE
            ) WHERE user_id = ?
        """, (user_id,))
        result = self.cursor.fetchone()
        return result[0] if result else None
    
    def get_daily_bonus_info(self, user_id: int) -> Tuple[bool, int, int]:
        today = datetime.date.today().isoformat()
        self.cursor.execute(
            """SELECT bonus_amount, streak_days FROM daily_bonuses 
               WHERE user_id = ? AND DATE(timestamp) = ?""",
            (user_id, today)
        )
        result = self.cursor.fetchone()
        
        if result:
            return False, result['bonus_amount'], result['streak_days']
        
        yesterday = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
        self.cursor.execute(
            """SELECT streak_days FROM daily_bonuses 
               WHERE user_id = ? AND DATE(timestamp) = ?""",
            (user_id, yesterday)
        )
        yesterday_result = self.cursor.fetchone()
        
        streak_days = yesterday_result['streak_days'] + 1 if yesterday_result else 1
        
        user = self.get_user(user_id)
        vip_level = user['vip_level'] if user else 0
        bonus_amount = DAILY_BONUS.get(vip_level, 15) * streak_days
        
        return True, bonus_amount, streak_days
    
    def give_daily_bonus(self, user_id: int) -> Tuple[bool, int, int]:
        can_claim, bonus_amount, streak_days = self.get_daily_bonus_info(user_id)
        
        if not can_claim:
            return False, bonus_amount, streak_days
        
        user = self.get_user(user_id)
        vip_level = user['vip_level'] if user else 0
        
        success, new_balance = self.update_user_score(
            user_id, bonus_amount, "daily_bonus", 
            f"Ежедневный бонус VIP {vip_level}"
        )
        
        if success:
            self.cursor.execute(
                """INSERT INTO daily_bonuses 
                (user_id, bonus_amount, vip_level, streak_days) 
                VALUES (?, ?, ?, ?)""",
                (user_id, bonus_amount, vip_level, streak_days)
            )
            self.conn.commit()
        
        return success, bonus_amount, streak_days
    
    def get_game_statistics(self, user_id: int = None) -> Dict:
        if user_id:
            self.cursor.execute("""
                SELECT 
                COUNT(*) as total_games,
                SUM(win_amount) as total_wins,
                SUM(CASE WHEN win_amount > 0 THEN 1 ELSE 0 END) as wins_count
                FROM game_history WHERE user_id = ?
            """, (user_id,))
        else:
            self.cursor.execute("""
                SELECT 
                COUNT(*) as total_games,
                SUM(win_amount) as total_wins,
                SUM(CASE WHEN win_amount > 0 THEN 1 ELSE 0 END) as wins_count
                FROM game_history
            """)
        
        result = self.cursor.fetchone()
        if not result:
            return {
                'total_games': 0,
                'total_wins': 0,
                'wins_count': 0,
                'win_rate': 0
            }
        
        total_games = result['total_games'] or 0
        wins_count = result['wins_count'] or 0
        
        return {
            'total_games': total_games,
            'total_wins': result['total_wins'] or 0,
            'wins_count': wins_count,
            'win_rate': (wins_count / total_games * 100) if total_games > 0 else 0
        }
    
    def get_all_users_count(self) -> int:
        self.cursor.execute("SELECT COUNT(*) FROM users WHERE is_banned = FALSE")
        return self.cursor.fetchone()[0]
    
    def get_all_users_with_stats(self) -> List[Dict]:
        """Получить всех пользователей со статистикой"""
        self.cursor.execute("""
            SELECT 
                user_id,
                username,
                first_name,
                score,
                vip_level,
                total_games,
                games_won,
                total_winnings,
                DATE(last_active) = DATE('now') as active_today,
                CASE 
                    WHEN DATE(last_active) = DATE('now') THEN '✅'
                    ELSE '❌'
                END as active_status,
                last_active
            FROM users 
            WHERE is_banned = FALSE
            ORDER BY user_id
        """)
        rows = self.cursor.fetchall()
        return [dict(row) for row in rows]
    
    def get_users_active_today(self) -> int:
        """Количество активных пользователей сегодня"""
        self.cursor.execute("""
            SELECT COUNT(*) FROM users 
            WHERE DATE(last_active) = DATE('now') AND is_banned = FALSE
        """)
        return self.cursor.fetchone()[0]
    
    def update_vip_level(self, user_id: int, new_level: int) -> bool:
        try:
            self.cursor.execute(
                "UPDATE users SET vip_level = ? WHERE user_id = ?",
                (new_level, user_id)
            )
            self.conn.commit()
            return True
        except:
            return False
    
    def ban_user(self, user_id: int, reason: str = "") -> bool:
        try:
            self.cursor.execute(
                "UPDATE users SET is_banned = TRUE, ban_reason = ? WHERE user_id = ?",
                (reason, user_id)
            )
            self.conn.commit()
            return True
        except:
            return False
    
    def unban_user(self, user_id: int) -> bool:
        try:
            self.cursor.execute(
                "UPDATE users SET is_banned = FALSE, ban_reason = NULL WHERE user_id = ?",
                (user_id,)
            )
            self.conn.commit()
            return True
        except:
            return False
    
    def close(self):
        self.conn.close()

# Инициализация базы данных
db = DatabaseManager()

# ========== МАШИНЫ СОСТОЯНИЙ ==========
class UserStates(StatesGroup):
    waiting_number = State()
    waiting_color = State()
    waiting_knb_choice = State()
    waiting_roulette_bet = State()

class AdminStates(StatesGroup):
    waiting_points_amount = State()
    waiting_points_user = State()
    waiting_vip_user = State()
    waiting_broadcast_message = State()
    waiting_private_message = State()
    waiting_private_user = State()
    waiting_ban_user = State()
    waiting_ban_reason = State()
    waiting_unban_user = State()

# ========== КЛАВИАТУРЫ ==========
def get_main_menu(is_admin: bool = False) -> ReplyKeyboardMarkup:
    builder = ReplyKeyboardBuilder()
    buttons = [
        "🎮 ИГРЫ",
        "⭐ ПРОФИЛЬ", 
        "🎁 БОНУС",
        "📊 СТАТИСТИКА"
    ]
    
    if is_admin:
        buttons.append("👑 АДМИН ПАНЕЛЬ")
    
    for button in buttons:
        builder.add(KeyboardButton(text=button))
    
    builder.adjust(2, 2, 1 if is_admin else 2)
    return builder.as_markup(resize_keyboard=True)

def get_games_menu() -> ReplyKeyboardMarkup:
    builder = ReplyKeyboardBuilder()
    games = [
        "🎯 Угадай число",
        "🎨 Угадай цвет",
        "✂️ КНБ",
        "🎲 Кубик",
        "🎰 Слоты",
        "🎪 Колесо",
        "🔥 Рулетка",
        "🎯 Дартс",
        "🔙 Главное меню"
    ]
    
    for game in games:
        builder.add(KeyboardButton(text=game))
    
    builder.adjust(2, 2, 2, 2, 1)
    return builder.as_markup(resize_keyboard=True)

def get_admin_menu() -> ReplyKeyboardMarkup:
    builder = ReplyKeyboardBuilder()
    admin_buttons = [
        "📊 ОБЩАЯ СТАТИСТИКА",
        "👥 СПИСОК УЧАСТНИКОВ",
        "💰 ВЫДАТЬ ОЧКИ",
        "⭐ ИЗМЕНИТЬ VIP",
        "📢 РАССЫЛКА",
        "✉️ ЛИЧНОЕ СООБЩЕНИЕ",
        "🚫 ЗАБАНИТЬ",
        "✅ РАЗБАНИТЬ",
        "📈 АНАЛИТИКА ИГР",
        "🏆 ТОП ИГРОКОВ",
        "🔄 РЕЖИМ ИГРОКА",
        "🔙 Главное меню"
    ]
    
    for button in admin_buttons:
        builder.add(KeyboardButton(text=button))
    
    builder.adjust(2, 2, 2, 2, 2, 2)
    return builder.as_markup(resize_keyboard=True)

def get_back_keyboard() -> ReplyKeyboardMarkup:
    builder = ReplyKeyboardBuilder()
    builder.add(KeyboardButton(text="🔙 Назад"))
    return builder.as_markup(resize_keyboard=True)

def get_color_keyboard() -> ReplyKeyboardMarkup:
    builder = ReplyKeyboardBuilder()
    colors = [
        "🔴 Красный", 
        "🔵 Синий", 
        "🟢 Зеленый",
        "🟡 Желтый", 
        "🟣 Фиолетовый", 
        "⚫ Черный",
        "🔙 Назад"
    ]
    for color in colors:
        builder.add(KeyboardButton(text=color))
    builder.adjust(3, 3, 1)
    return builder.as_markup(resize_keyboard=True)

def get_knb_keyboard() -> ReplyKeyboardMarkup:
    builder = ReplyKeyboardBuilder()
    choices = ["🪨 Камень", "✂️ Ножницы", "📄 Бумага", "🔙 Назад"]
    for choice in choices:
        builder.add(KeyboardButton(text=choice))
    builder.adjust(3, 1)
    return builder.as_markup(resize_keyboard=True)

def get_roulette_keyboard() -> ReplyKeyboardMarkup:
    builder = ReplyKeyboardBuilder()
    bets = [
        "🔴 Красное (x2)", 
        "⚫ Черное (x2)", 
        "🟢 Зеленое (x14)",
        "🔙 Назад"
    ]
    for bet in bets:
        builder.add(KeyboardButton(text=bet))
    builder.adjust(2, 1, 1)
    return builder.as_markup(resize_keyboard=True)

# ========== ИНИЦИАЛИЗАЦИЯ БОТА ==========
bot = Bot(token=BOT_TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

# ========== ОСНОВНЫЕ КОМАНДЫ ==========
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    user_id = message.from_user.id
    username = message.from_user.username or ""
    first_name = message.from_user.first_name or "Игрок"
    last_name = message.from_user.last_name or ""
    
    db.add_user_if_not_exists(user_id, username, first_name, last_name)
    
    user_info = db.get_user(user_id)
    is_admin = user_info['is_admin'] if user_info else False
    
    welcome_text = f"""
ДОБРО ПОЖАЛОВАТЬ В NFT РОЗЫГРЫШ, {first_name}!

ГЛАВНЫЙ ПРИЗ: УНИКАЛЬНОЕ NFT!

Правила розыгрыша:
1️⃣ Играйте в игры
2️⃣ Зарабатывайте очки
3️⃣ Повышайте VIP статус
4️⃣ Победитель получает NFT!

VIP система дает преимущества:
• Множитель выигрышей до x{VIP_MULTIPLIER[11]}
• Увеличенный ежедневный бонус

Доступные игры (зарабатывайте очки!):
• 🎯 Угадай число (10-100 очков)
• 🎨 Угадай цвет (6 цветов, 20-150 очков)
• ✂️ КНБ (10-50 очков)
• 🎲 Кубик (10-60 очков)
• 🎰 Слоты (5-500 очков)
• 🎪 Колесо фортуны (1-1000 очков)
• 🔥 Рулетка (20-280 очков)
• 🎯 Дартс (1-100 очков)

Твой стартовый капитал: 100 очков
Ежедневный бонус: до {DAILY_BONUS[11]} очков

Розыгрыш NFT проводится каждую неделю!

Начни зарабатывать очки прямо сейчас!
"""
    
    await message.answer(welcome_text, reply_markup=get_main_menu(is_admin))

# ========== ГЛАВНОЕ МЕНЮ ==========
@dp.message(lambda message: message.text == "🎮 ИГРЫ")
async def games_handler(message: types.Message):
    games_text = """
ИГРЫ

Выберите игру (играйте и зарабатывайте очки!):

🎯 Угадай число
Угадайте число от 1 до 10
Выигрыш: 10-100 очков

🎨 Угадай цвет
6 цветов на выбор
Выигрыш: 20-150 очков

✂️ КНБ
Камень, ножницы, бумага против бота
Выигрыш: 10-50 очков

🎲 Кубик
Угадайте результат броска кубика
Выигрыш: 10-60 очков

🎰 Слоты
Игровой автомат с барабанами
Выигрыш: 5-500 очков

🎪 Колесо фортуны
Крутите колесо удачи!
Выигрыш: 1-1000 очков

🔥 Рулетка
Ставки на цвет
Выигрыш: 20-280 очков

🎯 Дартс
Простой бросок в мишень
Выигрыш: 1-100 очков

VIP преимущества:
• Множитель применяется ко всем играм
"""
    
    await message.answer(games_text, reply_markup=get_games_menu())

@dp.message(lambda message: message.text == "⭐ ПРОФИЛЬ")
async def profile_handler(message: types.Message):
    user_id = message.from_user.id
    user_info = db.get_user(user_id)
    
    if not user_info:
        await message.answer("Ошибка загрузки профиля!")
        return
    
    vip_upgraded, old_level, new_level = db.check_and_update_vip(user_id)
    if vip_upgraded:
        user_info = db.get_user(user_id)
    
    game_stats = db.get_game_statistics(user_id)
    
    current_vip = user_info['vip_level']
    next_vip = current_vip + 1 if current_vip < 11 else 11
    points_needed = VIP_REQUIREMENTS[next_vip] - user_info['score'] if next_vip > current_vip else 0
    
    profile_text = f"""
ЛИЧНЫЙ ПРОФИЛЬ

ОСНОВНАЯ ИНФОРМАЦИЯ:
Имя: {user_info['first_name']}
Username: @{user_info['username'] or 'нет'}
ID: {user_info['user_id']}
Баланс: {user_info['score']:,} очков

VIP СТАТУС:
Уровень: {user_info['vip_level']}
Статус: {VIP_LEVELS[user_info['vip_level']]}
Множитель: x{VIP_MULTIPLIER[user_info['vip_level']]:.2f}

СТАТИСТИКА:
Всего игр: {game_stats['total_games']}
Побед: {game_stats['wins_count']}
Процент побед: {game_stats['win_rate']:.1f}%
Заработано: {game_stats['total_wins']:,} очков

ДО СЛЕДУЮЩЕГО VIP:
Нужно очков: {points_needed:,}
Прогресс: {min(100, int(user_info['score'] / VIP_REQUIREMENTS[next_vip] * 100)) if points_needed > 0 else 100}%

{"ПОЗДРАВЛЯЕМ С ПОВЫШЕНИЕМ VIP УРОВНЯ!" if vip_upgraded else ""}
"""
    
    await message.answer(profile_text)

@dp.message(lambda message: message.text == "🎁 БОНУС")
async def daily_bonus_handler(message: types.Message):
    user_id = message.from_user.id
    user_info = db.get_user(user_id)
    
    if not user_info:
        await message.answer("Ошибка! Пользователь не найден.")
        return
    
    success, bonus_amount, streak_days = db.give_daily_bonus(user_id)
    
    if success:
        bonus_text = f"""
ЕЖЕДНЕВНЫЙ БОНУС

ПОЗДРАВЛЯЕМ! Вы получили бонус!

ДЕТАЛИ:
VIP: {VIP_LEVELS[user_info['vip_level']]}
Базовая сумма: {DAILY_BONUS[user_info['vip_level']]} очков
Серия дней: {streak_days}
Множитель серии: x{streak_days}

НАЧИСЛЕНО:
{bonus_amount:,} очков!

НОВЫЙ БАЛАНС:
{user_info['score'] + bonus_amount:,} очков

СЛЕДУЮЩИЙ БОНУС: через 24 часа
"""
    else:
        can_claim, claimed_amount, current_streak = db.get_daily_bonus_info(user_id)
        
        now = datetime.datetime.now()
        tomorrow = now + datetime.timedelta(days=1)
        hours = 23 - now.hour
        minutes = 59 - now.minute
        
        bonus_text = f"""
БОНУС УЖЕ ПОЛУЧЕН СЕГОДНЯ

СЕГОДНЯШНИЙ БОНУС:
Получено: {claimed_amount:,} очков
Серия дней: {current_streak}

ДО СЛЕДУЮЩЕГО БОНУСА:
{hours}ч {minutes}м

СЛЕДУЮЩИЙ БОНУС:
{tomorrow.strftime('%d.%m.%Y в %H:%M')}
"""
    
    await message.answer(bonus_text)

@dp.message(lambda message: message.text == "📊 СТАТИСТИКА")
async def statistics_handler(message: types.Message):
    user_id = message.from_user.id
    user_info = db.get_user(user_id)
    
    if not user_info:
        await message.answer("Ошибка загрузки статистики!")
        return
    
    game_stats = db.get_game_statistics(user_id)
    
    db.cursor.execute(
        """SELECT game_name, win_amount, timestamp 
           FROM game_history 
           WHERE user_id = ? 
           ORDER BY timestamp DESC 
           LIMIT 5""",
        (user_id,)
    )
    recent_games = db.cursor.fetchall()
    
    stats_text = f"""
ИГРОВАЯ СТАТИСТИКА

Игрок: {user_info['first_name']}

ОБЩАЯ СТАТИСТИКА:
Всего игр: {game_stats['total_games']}
Побед: {game_stats['wins_count']}
Поражений: {game_stats['total_games'] - game_stats['wins_count']}
Процент побед: {game_stats['win_rate']:.1f}%
Всего заработано: {game_stats['total_wins']:,} очков

ПОСЛЕДНИЕ ИГРЫ:
"""
    
    if recent_games:
        for game in recent_games:
            result = "✅" if game['win_amount'] > 0 else "❌"
            win_amount = game['win_amount']
            time = game['timestamp'][11:16] if game['timestamp'] else "??:??"
            
            stats_text += f"{result} {time} | {game['game_name']}: {win_amount:+} очков\n"
    else:
        stats_text += "Пока не сыграно ни одной игры\n"
    
    if game_stats['total_games'] > 0:
        if game_stats['total_wins'] > 1000:
            stats_text += f"\nОтличные результаты!"
        elif game_stats['total_wins'] > 0:
            stats_text += f"\nПродолжайте в том же духе!"
        else:
            stats_text += f"\nСыграйте в игры, чтобы заработать очки!"
    
    await message.answer(stats_text)

@dp.message(lambda message: message.text == "🔙 Главное меню")
async def back_to_main_handler(message: types.Message, state: FSMContext):
    await state.clear()
    user_info = db.get_user(message.from_user.id)
    is_admin = user_info['is_admin'] if user_info else False
    await message.answer("Главное меню:", reply_markup=get_main_menu(is_admin))

@dp.message(lambda message: message.text == "🔙 Назад")
async def back_handler(message: types.Message, state: FSMContext):
    await state.clear()
    await games_handler(message)

# ========== ИГРЫ БЕЗ СТАВОК ==========
@dp.message(lambda message: message.text == "🎯 Угадай число")
async def guess_number_start(message: types.Message, state: FSMContext):
    await message.answer(
        "УГАДАЙ ЧИСЛО\n\n"
        "Угадайте число от 1 до 10 и заработайте очки!\n"
        "Точное попадание: 100 очков\n"
        "Разница в 1: 50 очков\n"
        "Разница в 2: 20 очков\n"
        "Разница в 3: 10 очков\n\n"
        "Введите число от 1 до 10:",
        reply_markup=get_back_keyboard()
    )
    await state.set_state(UserStates.waiting_number)

@dp.message(UserStates.waiting_number)
async def process_guess_number(message: types.Message, state: FSMContext):
    if message.text == "🔙 Назад":
        await state.clear()
        await games_handler(message)
        return
    
    try:
        user_guess = int(message.text)
        
        if user_guess < 1 or user_guess > 10:
            await message.answer("Число должно быть от 1 до 10!")
            return
        
        user_id = message.from_user.id
        user_info = db.get_user(user_id)
        vip_level = user_info['vip_level']
        multiplier = VIP_MULTIPLIER.get(vip_level, 1.0)
        
        winning_number = random.randint(1, 10)
        difference = abs(user_guess - winning_number)
        
        if difference == 0:
            base_win = 100
            result = 'jackpot'
            message_text = f"ДЖЕКПОТ! Вы угадали число {winning_number}!"
        elif difference == 1:
            base_win = 50
            result = 'great'
            message_text = f"Отлично! Выпало {winning_number}, вы были близки!"
        elif difference == 2:
            base_win = 20
            result = 'good'
            message_text = f"Хорошо! Выпало {winning_number}"
        elif difference == 3:
            base_win = 10
            result = 'ok'
            message_text = f"Неплохо! Выпало {winning_number}"
        else:
            base_win = 0
            result = 'lose'
            message_text = f"Не угадали! Выпало {winning_number}"
        
        win_amount = int(base_win * multiplier)
        
        success, new_balance = db.update_user_score(user_id, win_amount)
        
        db.record_game_history(
            user_id=user_id,
            game_name="Угадай число",
            game_category="classic",
            win_amount=win_amount,
            vip_level=vip_level,
            multiplier=multiplier,
            result=result
        )
        
        result_text = f"""
РЕЗУЛЬТАТ ИГРЫ

{message_text}

ДЕТАЛИ:
Ваше число: {user_guess}
Загаданное число: {winning_number}
VIP множитель: x{multiplier:.2f}

РЕЗУЛЬТАТ:
Выигрыш: {win_amount:+,} очков
Новый баланс: {new_balance:,} очков

{ "ПОЗДРАВЛЯЕМ С ВЫИГРЫШЕМ!" if win_amount > 0 else "ПОПРОБУЙТЕ ЕЩЕ РАЗ!"}
"""
        
        user_info = db.get_user(user_id)
        is_admin = user_info['is_admin'] if user_info else False
        
        await message.answer(result_text, reply_markup=get_main_menu(is_admin))
        await state.clear()
        
    except ValueError:
        await message.answer("Пожалуйста, введите число!")

@dp.message(lambda message: message.text == "🎨 Угадай цвет")
async def guess_color_start(message: types.Message, state: FSMContext):
    await message.answer(
        "УГАДАЙ ЦВЕТ\n\n"
        "Выберите один из 6 цветов:\n\n"
        "🔴 Красный: 20 очков\n"
        "🔵 Синий: 30 очков\n"
        "🟢 Зеленый: 40 очков\n"
        "🟡 Желтый: 50 очков\n"
        "🟣 Фиолетовый: 100 очков\n"
        "⚫ Черный: 150 очков\n\n"
        "Выберите цвет:",
        reply_markup=get_color_keyboard()
    )
    await state.set_state(UserStates.waiting_color)

@dp.message(lambda message: message.text in [
    "🔴 Красный", "🔵 Синий", "🟢 Зеленый", 
    "🟡 Желтый", "🟣 Фиолетовый", "⚫ Черный"
])
async def process_color_choice(message: types.Message, state: FSMContext):
    if message.text == "🔙 Назад":
        await state.clear()
        await games_handler(message)
        return
    
    color_map = {
        "🔴 Красный": ("красный", "🔴", 20),
        "🔵 Синий": ("синий", "🔵", 30),
        "🟢 Зеленый": ("зеленый", "🟢", 40),
        "🟡 Желтый": ("желтый", "🟡", 50),
        "🟣 Фиолетовый": ("фиолетовый", "🟣", 100),
        "⚫ Черный": ("черный", "⚫", 150)
    }
    
    user_color, user_emoji, base_prize = color_map[message.text]
    
    user_id = message.from_user.id
    user_info = db.get_user(user_id)
    vip_level = user_info['vip_level']
    multiplier = VIP_MULTIPLIER.get(vip_level, 1.0)
    
    colors = ["красный", "синий", "зеленый", "желтый", "фиолетовый", "черный"]
    weights = [25, 20, 18, 15, 12, 10]
    winning_color = random.choices(colors, weights=weights, k=1)[0]
    
    color_emojis = {
        "красный": "🔴", "синий": "🔵", "зеленый": "🟢",
        "желтый": "🟡", "фиолетовый": "🟣", "черный": "⚫"
    }
    
    if user_color == winning_color:
        win_amount = int(base_prize * multiplier)
        result = 'win'
        message_text = f"ПОБЕДА! Выпал {color_emojis[winning_color]} {winning_color}!"
    else:
        win_amount = 0
        result = 'lose'
        message_text = f"Проигрыш! Выпал {color_emojis[winning_color]} {winning_color}"
    
    success, new_balance = db.update_user_score(user_id, win_amount)
    
    db.record_game_history(
        user_id=user_id,
        game_name="Угадай цвет",
        game_category="classic",
        win_amount=win_amount,
        vip_level=vip_level,
        multiplier=multiplier,
        result=result
    )
    
    result_text = f"""
РЕЗУЛЬТАТ ИГРЫ

{message_text}

ДЕТАЛИ:
Ваш выбор: {user_emoji} {user_color} ({base_prize} очков)
Выпал цвет: {color_emojis[winning_color]} {winning_color}
VIP множитель: x{multiplier:.2f}

РЕЗУЛЬТАТ:
Выигрыш: {win_amount:+,} очков
Новый баланс: {new_balance:,} очков
"""
    
    user_info = db.get_user(user_id)
    is_admin = user_info['is_admin'] if user_info else False
    
    await message.answer(result_text, reply_markup=get_main_menu(is_admin))
    await state.clear()

@dp.message(lambda message: message.text == "✂️ КНБ")
async def knb_start(message: types.Message, state: FSMContext):
    await message.answer(
        "КАМЕНЬ-НОЖНИЦЫ-БУМАГА\n\n"
        "Выберите свой вариант против бота!\n"
        "🪨 Камень бьет ножницы\n"
        "✂️ Ножницы бьют бумагу\n"
        "📄 Бумага бьет камень\n\n"
        "Выберите ваш вариант:",
        reply_markup=get_knb_keyboard()
    )
    await state.set_state(UserStates.waiting_knb_choice)

@dp.message(lambda message: message.text in ["🪨 Камень", "✂️ Ножницы", "📄 Бумага"])
async def process_knb_choice(message: types.Message, state: FSMContext):
    if message.text == "🔙 Назад":
        await state.clear()
        await games_handler(message)
        return
    
    choice_map = {
        "🪨 Камень": "камень",
        "✂️ Ножницы": "ножницы", 
        "📄 Бумага": "бумага"
    }
    
    user_choice = choice_map[message.text]
    
    user_id = message.from_user.id
    user_info = db.get_user(user_id)
    vip_level = user_info['vip_level']
    multiplier = VIP_MULTIPLIER.get(vip_level, 1.0)
    
    bot_choice = random.choice(["камень", "ножницы", "бумага"])
    
    emoji_map = {"камень": "🪨", "ножницы": "✂️", "бумага": "📄"}
    
    if user_choice == bot_choice:
        win_amount = int(10 * multiplier)
        result = 'draw'
        message_text = f"НИЧЬЯ! Оба выбрали {emoji_map[user_choice]}"
    elif (user_choice == "камень" and bot_choice == "ножницы") or \
         (user_choice == "ножницы" and bot_choice == "бумага") or \
         (user_choice == "бумага" and bot_choice == "камень"):
        win_amount = int(50 * multiplier)
        result = 'win'
        message_text = f"ПОБЕДА! {emoji_map[user_choice]} бьет {emoji_map[bot_choice]}!"
    else:
        win_amount = 0
        result = 'lose'
        message_text = f"ПРОИГРЫШ! {emoji_map[bot_choice]} бьет {emoji_map[user_choice]}"
    
    success, new_balance = db.update_user_score(user_id, win_amount)
    
    db.record_game_history(
        user_id=user_id,
        game_name="КНБ",
        game_category="classic",
        win_amount=win_amount,
        vip_level=vip_level,
        multiplier=multiplier,
        result=result
    )
    
    result_text = f"""
РЕЗУЛЬТАТ ИГРЫ

{message_text}

ДЕТАЛИ:
Ваш выбор: {emoji_map[user_choice]} {user_choice}
Выбор бота: {emoji_map[bot_choice]} {bot_choice}
VIP множитель: x{multiplier:.2f}

РЕЗУЛЬТАТ:
Выигрыш: {win_amount:+,} очков
Новый баланс: {new_balance:,} очков
"""
    
    user_info = db.get_user(user_id)
    is_admin = user_info['is_admin'] if user_info else False
    
    await message.answer(result_text, reply_markup=get_main_menu(is_admin))
    await state.clear()

@dp.message(lambda message: message.text == "🎲 Кубик")
async def dice_game(message: types.Message):
    user_id = message.from_user.id
    user_info = db.get_user(user_id)
    vip_level = user_info['vip_level']
    multiplier = VIP_MULTIPLIER.get(vip_level, 1.0)
    
    dice_roll = random.randint(1, 6)
    
    base_win = dice_roll * 10
    win_amount = int(base_win * multiplier)
    
    success, new_balance = db.update_user_score(user_id, win_amount)
    
    db.record_game_history(
        user_id=user_id,
        game_name="Кубик",
        game_category="casino",
        win_amount=win_amount,
        vip_level=vip_level,
        multiplier=multiplier,
        result='win'
    )
    
    dice_emojis = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣"]
    
    result_text = f"""
КУБИК

Бросок кубика: {dice_emojis[dice_roll-1]} ({dice_roll})

Вы выбросили {dice_roll}!
Выигрыш: {dice_roll} x 10 = {base_win} очков
VIP множитель: x{multiplier:.2f}

ИТОГО:
Выигрыш: {win_amount:+,} очков
Новый баланс: {new_balance:,} очков
"""
    
    user_info = db.get_user(user_id)
    is_admin = user_info['is_admin'] if user_info else False
    
    await message.answer(result_text, reply_markup=get_main_menu(is_admin))

@dp.message(lambda message: message.text == "🎰 Слоты")
async def slots_game(message: types.Message):
    user_id = message.from_user.id
    user_info = db.get_user(user_id)
    vip_level = user_info['vip_level']
    multiplier = VIP_MULTIPLIER.get(vip_level, 1.0)
    
    symbols = ["🍒", "🍋", "🍊", "🍉", "⭐", "7️⃣", "💎"]
    weights = [30, 25, 20, 15, 8, 2, 1]
    
    reels = random.choices(symbols, weights=weights, k=3)
    
    if reels[0] == reels[1] == reels[2]:
        payouts = {
            "🍒": 10, "🍋": 20, "🍊": 30, "🍉": 40,
            "⭐": 100, "7️⃣": 200, "💎": 500
        }
        base_win = payouts.get(reels[0], 10)
        result = 'jackpot'
        message_text = f"ДЖЕКПОТ! {reels[0]} {reels[1]} {reels[2]}"
    elif reels[0] == reels[1] or reels[1] == reels[2] or reels[0] == reels[2]:
        base_win = 20
        result = 'win'
        message_text = f"ВЫИГРЫШ! {reels[0]} {reels[1]} {reels[2]}"
    else:
        base_win = 5
        result = 'small_win'
        message_text = f"{reels[0]} {reels[1]} {reels[2]}"
    
    win_amount = int(base_win * multiplier)
    
    success, new_balance = db.update_user_score(user_id, win_amount)
    
    db.record_game_history(
        user_id=user_id,
        game_name="Слоты",
        game_category="casino",
        win_amount=win_amount,
        vip_level=vip_level,
        multiplier=multiplier,
        result=result
    )
    
    result_text = f"""
СЛОТЫ

Барабаны: {reels[0]} | {reels[1]} | {reels[2]}

{message_text}
Базовый выигрыш: {base_win} очков
VIP множитель: x{multiplier:.2f}

ИТОГО:
Выигрыш: {win_amount:+,} очков
Новый баланс: {new_balance:,} очков
"""
    
    user_info = db.get_user(user_id)
    is_admin = user_info['is_admin'] if user_info else False
    
    await message.answer(result_text, reply_markup=get_main_menu(is_admin))

@dp.message(lambda message: message.text == "🎪 Колесо")
async def wheel_game(message: types.Message):
    user_id = message.from_user.id
    user_info = db.get_user(user_id)
    vip_level = user_info['vip_level']
    multiplier = VIP_MULTIPLIER.get(vip_level, 1.0)
    
    sectors = [
        ("🎯 10x", 10, 0.05),
        ("🔥 5x", 5, 0.1),
        ("⭐ 3x", 3, 0.15),
        ("💰 2x", 2, 0.2),
        ("✨ 1.5x", 1.5, 0.25),
        ("😐 1x", 1, 0.25)
    ]
    
    sector_names = [s[0] for s in sectors]
    multipliers = [s[1] for s in sectors]
    probabilities = [s[2] for s in sectors]
    
    win_multiplier = random.choices(multipliers, weights=probabilities, k=1)[0]
    sector_index = multipliers.index(win_multiplier)
    sector_name = sector_names[sector_index]
    
    base_win = random.randint(10, 100)
    win_amount = int(base_win * win_multiplier * multiplier)
    
    success, new_balance = db.update_user_score(user_id, win_amount)
    
    db.record_game_history(
        user_id=user_id,
        game_name="Колесо фортуны",
        game_category="casino",
        win_amount=win_amount,
        vip_level=vip_level,
        multiplier=multiplier,
        result=f"multiplier_{win_multiplier}"
    )
    
    result_text = f"""
КОЛЕСО ФОРТУНЫ

Вы крутите колесо...
Остановилось на: {sector_name}

ДЕТАЛИ:
Базовая сумма: {base_win} очков
Множитель колеса: x{win_multiplier}
VIP множитель: x{multiplier:.2f}

ИТОГО:
Выигрыш: {win_amount:+,} очков
Новый баланс: {new_balance:,} очков
"""
    
    user_info = db.get_user(user_id)
    is_admin = user_info['is_admin'] if user_info else False
    
    await message.answer(result_text, reply_markup=get_main_menu(is_admin))

@dp.message(lambda message: message.text == "🔥 Рулетка")
async def roulette_start(message: types.Message, state: FSMContext):
    await message.answer(
        "РУЛЕТКА\n\n"
        "Сделайте ставку на цвет:\n\n"
        "🔴 Красное: x2 (35% шанс)\n"
        "⚫ Черное: x2 (35% шанс)\n"
        "🟢 Зеленое: x14 (30% шанс)\n\n"
        "Выберите ставку:",
        reply_markup=get_roulette_keyboard()
    )
    await state.set_state(UserStates.waiting_roulette_bet)

@dp.message(lambda message: message.text in [
    "🔴 Красное (x2)", "⚫ Черное (x2)", "🟢 Зеленое (x14)"
])
async def process_roulette(message: types.Message, state: FSMContext):
    if message.text == "🔙 Назад":
        await state.clear()
        await games_handler(message)
        return
    
    bet_map = {
        "🔴 Красное (x2)": ("красное", "🔴", 2),
        "⚫ Черное (x2)": ("черное", "⚫", 2),
        "🟢 Зеленое (x14)": ("зеленое", "🟢", 14)
    }
    
    bet_color, bet_emoji, multiplier_value = bet_map[message.text]
    
    user_id = message.from_user.id
    user_info = db.get_user(user_id)
    vip_level = user_info['vip_level']
    vip_multiplier = VIP_MULTIPLIER.get(vip_level, 1.0)
    
    colors = ["красное", "черное", "зеленое"]
    weights = [35, 35, 30]
    winning_color = random.choices(colors, weights=weights, k=1)[0]
    
    color_emojis = {"красное": "🔴", "черное": "⚫", "зеленое": "🟢"}
    
    base_bet = 20
    if bet_color == winning_color:
        win_amount = int(base_bet * multiplier_value * vip_multiplier)
        result = 'win'
        message_text = f"ВЫИГРЫШ! Выпало {color_emojis[winning_color]} {winning_color}!"
    else:
        win_amount = 0
        result = 'lose'
        message_text = f"ПРОИГРЫШ! Выпало {color_emojis[winning_color]} {winning_color}"
    
    success, new_balance = db.update_user_score(user_id, win_amount)
    
    db.record_game_history(
        user_id=user_id,
        game_name="Рулетка",
        game_category="casino",
        win_amount=win_amount,
        vip_level=vip_level,
        multiplier=vip_multiplier,
        result=result
    )
    
    result_text = f"""
РУЛЕТКА

{message_text}

ДЕТАЛИ:
Ваша ставка: {bet_emoji} {bet_color} (x{multiplier_value})
Выпало: {color_emojis[winning_color]} {winning_color}
Базовая ставка: {base_bet} очков
VIP множитель: x{vip_multiplier:.2f}

ИТОГО:
Выигрыш: {win_amount:+,} очков
Новый баланс: {new_balance:,} очков
"""
    
    user_info = db.get_user(user_id)
    is_admin = user_info['is_admin'] if user_info else False
    
    await message.answer(result_text, reply_markup=get_main_menu(is_admin))
    await state.clear()

@dp.message(lambda message: message.text == "🎯 Дартс")
async def darts_game(message: types.Message):
    user_id = message.from_user.id
    user_info = db.get_user(user_id)
    vip_level = user_info['vip_level']
    multiplier = VIP_MULTIPLIER.get(vip_level, 1.0)
    
    score = random.randint(1, 100)
    
    base_win = score
    win_amount = int(base_win * multiplier)
    
    success, new_balance = db.update_user_score(user_id, win_amount)
    
    db.record_game_history(
        user_id=user_id,
        game_name="Дартс",
        game_category="classic",
        win_amount=win_amount,
        vip_level=vip_level,
        multiplier=multiplier,
        result=f"score_{score}"
    )
    
    result_text = f"""
ДАРТС

Бросок дротика...

Вы набрали: {score} очков!

Это ваш выигрыш!
VIP множитель: x{multiplier:.2f}

ИТОГО:
Выигрыш: {win_amount:+,} очков
Новый баланс: {new_balance:,} очков
"""
    
    user_info = db.get_user(user_id)
    is_admin = user_info['is_admin'] if user_info else False
    
    await message.answer(result_text, reply_markup=get_main_menu(is_admin))

# ========== АДМИН ПАНЕЛЬ ==========
@dp.message(lambda message: message.text == "👑 АДМИН ПАНЕЛЬ")
async def admin_panel_handler(message: types.Message):
    user_id = message.from_user.id
    
    if user_id != ADMIN_ID:
        await message.answer("У вас нет прав администратора!")
        return
    
    admin_text = """
АДМИНИСТРАТИВНАЯ ПАНЕЛЬ

СТАТИСТИКА: Общая информация
УЧАСТНИКИ: Список всех игроков со статистикой
ТОП ИГРОКОВ: Топ-20 по очкам
ВЫДАТЬ ОЧКИ: Выдать очки участнику
ИЗМЕНИТЬ VIP: Изменить VIP уровень
РАССЫЛКА: Отправить сообщение всем
ЛИЧНОЕ: Отправить личное сообщение
ЗАБАНИТЬ: Заблокировать пользователя
РАЗБАНИТЬ: Разблокировать пользователя
АНАЛИТИКА: Статистика по играм
"""
    
    await message.answer(admin_text, reply_markup=get_admin_menu())

@dp.message(lambda message: message.text == "📊 ОБЩАЯ СТАТИСТИКА")
async def admin_stats_handler(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    
    total_users = db.get_all_users_count()
    active_today = db.get_users_active_today()
    
    db.cursor.execute("SELECT SUM(score) FROM users WHERE is_banned = FALSE")
    total_score_result = db.cursor.fetchone()
    total_score = total_score_result[0] if total_score_result and total_score_result[0] else 0
    
    db.cursor.execute("SELECT COUNT(*) FROM game_history")
    total_games_result = db.cursor.fetchone()
    total_games = total_games_result[0] if total_games_result else 0
    
    db.cursor.execute("SELECT SUM(win_amount) FROM game_history")
    total_wins_result = db.cursor.fetchone()
    total_wins = total_wins_result[0] if total_wins_result and total_wins_result[0] else 0
    
    db.cursor.execute("SELECT vip_level, COUNT(*) FROM users WHERE is_banned = FALSE GROUP BY vip_level")
    vip_stats = db.cursor.fetchall()
    
    db.cursor.execute("SELECT COUNT(DISTINCT DATE(timestamp)) FROM game_history")
    active_days_result = db.cursor.fetchone()
    active_days = active_days_result[0] if active_days_result else 0
    
    stats_text = f"""
📊 ОБЩАЯ СТАТИСТИКА СИСТЕМЫ

👥 ПОЛЬЗОВАТЕЛИ:
Всего пользователей: {total_users}
Активных сегодня: {active_today} ({active_today/total_users*100:.1f}% из {total_users})
Дней активности: {active_days}

💰 ФИНАНСЫ:
Общий баланс: {total_score:,} очков
Средний баланс: {total_score//total_users if total_users > 0 else 0:,} очков
Всего выиграно: {total_wins:,} очков

🎮 ИГРОВАЯ АКТИВНОСТЬ:
Всего сыграно игр: {total_games}
Среднее на пользователя: {total_games//total_users if total_users > 0 else 0}

📈 РАСПРЕДЕЛЕНИЕ VIP УРОВНЕЙ:
"""
    
    for vip_level, count in vip_stats:
        percentage = count / total_users * 100 if total_users > 0 else 0
        stats_text += f"{VIP_LEVELS[vip_level]}: {count} ({percentage:.1f}%)\n"
    
    await message.answer(stats_text)

@dp.message(lambda message: message.text == "🏆 ТОП ИГРОКОВ")
async def admin_top_players_handler(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    
    top_players = db.get_top_players_admin(limit=20)
    total_users = db.get_all_users_count()
    
    if not top_players:
        await message.answer("Топ пока пуст!")
        return
    
    medals = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟", 
              "1️⃣1️⃣", "1️⃣2️⃣", "1️⃣3️⃣", "1️⃣4️⃣", "1️⃣5️⃣", "1️⃣6️⃣", "1️⃣7️⃣", "1️⃣8️⃣", "1️⃣9️⃣", "2️⃣0️⃣"]
    
    top_text = f"""
🏆 ТОП-20 ИГРОКОВ (из {total_users})

📊 Формат:
Позиция | Имя | Очки | VIP | Игр | Побед | Активен
"""
    
    for i, player in enumerate(top_players):
        medal = medals[i] if i < len(medals) else f"{i+1}."
        username = player['username'] or player['first_name'] or f"ID:{player['user_id']}"
        
        if len(username) > 15:
            username = username[:12] + "..."
        
        vip_short = VIP_LEVELS[player['vip_level']].split()[0]
        games = player['total_games'] or 0
        wins = player['games_won'] or 0
        win_rate = (wins / games * 100) if games > 0 else 0
        
        top_text += f"""
{medal} {username}
   💰 {player['score']:,} | 🎮 {games} | ✅ {wins} ({win_rate:.1f}%)
   ⭐ {vip_short} | 📅 {player['active_status']}
"""
    
    top_text += "\n📌 Активность: ✅ - сегодня, ❌ - не сегодня"
    
    # Отправляем частями если слишком длинное
    if len(top_text) > 4000:
        parts = [top_text[i:i+4000] for i in range(0, len(top_text), 4000)]
        for part in parts:
            await message.answer(part)
    else:
        await message.answer(top_text)

@dp.message(lambda message: message.text == "👥 СПИСОК УЧАСТНИКОВ")
async def admin_users_handler(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    
    users = db.get_all_users_with_stats()
    total_users = len(users)
    active_today = sum(1 for user in users if user['active_today'])
    
    if not users:
        await message.answer("Нет участников")
        return
    
    summary_text = f"""
👥 СПИСОК УЧАСТНИКОВ

📈 Сводка:
Всего участников: {total_users}
Активных сегодня: {active_today} ({active_today/total_users*100:.1f}%)
Неактивных: {total_users - active_today}
"""
    
    await message.answer(summary_text)
    
    users_text = "📋 ДЕТАЛЬНЫЙ СПИСОК:\n\n"
    
    for i, user in enumerate(users[:50], 1):
        username = user['username'] or user['first_name'] or f"ID:{user['user_id']}"
        if len(username) > 20:
            username = username[:17] + "..."
        
        vip_short = VIP_LEVELS[user['vip_level']].split()[0]
        games = user['total_games'] or 0
        wins = user['games_won'] or 0
        win_rate = (wins / games * 100) if games > 0 else 0
        
        users_text += f"""
{i}. {username}
   👤 ID: {user['user_id']}
   💰 {user['score']:,} очков | ⭐ {vip_short}
   🎮 Игр: {games} | ✅ {wins} ({win_rate:.1f}%)
   📅 Активен: {user['active_status']}
"""
    
    if len(users) > 50:
        users_text += f"\n... и еще {len(users) - 50} участников"
    
    # Отправляем частями если слишком длинное
    if len(users_text) > 4000:
        parts = [users_text[i:i+4000] for i in range(0, len(users_text), 4000)]
        for part in parts:
            await message.answer(part)
    else:
        await message.answer(users_text)

@dp.message(lambda message: message.text == "💰 ВЫДАТЬ ОЧКИ")
async def admin_give_points_start(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    
    await message.answer(
        "ВЫДАТЬ ОЧКИ\n\n"
        "Введите ID пользователя:",
        reply_markup=get_back_keyboard()
    )
    await state.set_state(AdminStates.waiting_points_user)

@dp.message(AdminStates.waiting_points_user)
async def admin_give_points_get_user(message: types.Message, state: FSMContext):
    if message.text == "🔙 Назад":
        await state.clear()
        await admin_panel_handler(message)
        return
    
    try:
        user_id = int(message.text)
        user = db.get_user(user_id)
        
        if not user:
            await message.answer("Пользователь не найден!")
            await state.clear()
            return
        
        await state.update_data(user_id=user_id)
        
        await message.answer(
            f"Пользователь: {user['first_name']} (ID: {user_id})\n"
            f"Текущий баланс: {user['score']:,} очков\n"
            f"VIP: {VIP_LEVELS[user['vip_level']]}\n\n"
            f"Введите количество очков (можно отрицательное):",
            reply_markup=get_back_keyboard()
        )
        await state.set_state(AdminStates.waiting_points_amount)
        
    except ValueError:
        await message.answer("Введите корректный ID!")

@dp.message(AdminStates.waiting_points_amount)
async def admin_give_points_process(message: types.Message, state: FSMContext):
    if message.text == "🔙 Назад":
        await state.clear()
        await admin_panel_handler(message)
        return
    
    try:
        amount = int(message.text)
        data = await state.get_data()
        user_id = data['user_id']
        
        success, new_balance = db.update_user_score(
            user_id, 
            amount, 
            transaction_type="admin_gift",
            description=f"Выдача администратором {ADMIN_ID}"
        )
        
        if success:
            user_info = db.get_user(user_id)
            username = f"@{user_info['username']}" if user_info['username'] else f"ID:{user_id}"
            
            result_text = f"""
✅ ОПЕРАЦИЯ УСПЕШНО ВЫПОЛНЕНА

📋 ДЕТАЛИ ОПЕРАЦИИ:
👤 Пользователь: {username}
🔢 ID: {user_id}
📝 Действие: {"Начисление" if amount > 0 else "Списание"}
💰 Сумма: {amount:+,} очков
💳 Новый баланс: {new_balance:,} очков
⏰ Время: {datetime.datetime.now().strftime('%H:%M %d.%m.%Y')}
👑 Исполнитель: Администратор
"""
            
            try:
                await bot.send_message(
                    chat_id=user_id,
                    text=f"""
📩 УВЕДОМЛЕНИЕ ОТ АДМИНИСТРАЦИИ

Ваш баланс был изменен администратором:

💸 Изменение: {amount:+,} очков
💰 Новый баланс: {new_balance:,} очков
📝 Причина: Корректировка баланса
⏰ Время: {datetime.datetime.now().strftime('%H:%M %d.%m.%Y')}
"""
                )
            except:
                pass
            
        else:
            result_text = "❌ Ошибка при обновлении баланса!"
        
        await message.answer(result_text, reply_markup=get_admin_menu())
        await state.clear()
        
    except ValueError:
        await message.answer("Пожалуйста, введите число!")

@dp.message(lambda message: message.text == "⭐ ИЗМЕНИТЬ VIP")
async def admin_change_vip_start(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    
    await message.answer(
        "Введите ID пользователя для изменения VIP:",
        reply_markup=get_back_keyboard()
    )
    await state.set_state(AdminStates.waiting_vip_user)

@dp.message(AdminStates.waiting_vip_user)
async def admin_change_vip_get_user(message: types.Message, state: FSMContext):
    if message.text == "🔙 Назад":
        await state.clear()
        await admin_panel_handler(message)
        return
    
    try:
        user_id = int(message.text)
        user = db.get_user(user_id)
        
        if not user:
            await message.answer("Пользователь не найден!")
            await state.clear()
            return
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[])
        row = []
        
        for level in range(0, 12):
            row.append(InlineKeyboardButton(
                text=VIP_LEVELS[level],
                callback_data=f"set_vip_{level}"
            ))
            if len(row) == 3:
                keyboard.inline_keyboard.append(row.copy())
                row = []
        
        if row:
            keyboard.inline_keyboard.append(row)
        
        keyboard.inline_keyboard.append([InlineKeyboardButton(text="Отмена", callback_data="cancel_vip")])
        
        await state.update_data(user_id=user_id)
        
        await message.answer(
            f"👤 Пользователь ID: {user_id}\n"
            f"📝 Имя: {user['first_name']}\n"
            f"💰 Баланс: {user['score']:,} очков\n"
            f"⭐ Текущий VIP: {VIP_LEVELS[user['vip_level']]}\n\n"
            f"Выберите новый VIP уровень:",
            reply_markup=keyboard
        )
        
    except ValueError:
        await message.answer("Введите корректный ID!")

@dp.callback_query(lambda c: c.data.startswith('set_vip_'))
async def set_vip_callback(callback_query: types.CallbackQuery, state: FSMContext):
    level = int(callback_query.data.split('_')[2])
    data = await state.get_data()
    user_id = data['user_id']
    
    if db.update_vip_level(user_id, level):
        user = db.get_user(user_id)
        await callback_query.message.edit_text(
            f"✅ VIP УРОВЕНЬ ИЗМЕНЕН\n\n"
            f"👤 Пользователь ID: {user_id}\n"
            f"📝 Имя: {user['first_name']}\n"
            f"⭐ Новый VIP: {VIP_LEVELS[level]}\n"
            f"💰 Баланс: {user['score']:,} очков\n\n"
            f"Изменение завершено успешно!"
        )
    else:
        await callback_query.message.edit_text("❌ Ошибка при изменении VIP уровня!")
    
    await state.clear()
    await callback_query.answer()

@dp.callback_query(lambda c: c.data == 'cancel_vip')
async def cancel_vip_callback(callback_query: types.CallbackQuery, state: FSMContext):
    await callback_query.message.edit_text("❌ Изменение VIP уровня отменено")
    await state.clear()
    await callback_query.answer()

@dp.message(lambda message: message.text == "📢 РАССЫЛКА")
async def admin_broadcast_start(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    
    await message.answer(
        "Введите сообщение для рассылки:",
        reply_markup=get_back_keyboard()
    )
    await state.set_state(AdminStates.waiting_broadcast_message)

@dp.message(AdminStates.waiting_broadcast_message)
async def admin_broadcast_send(message: types.Message, state: FSMContext):
    if message.text == "🔙 Назад":
        await state.clear()
        await admin_panel_handler(message)
        return
    
    users = db.get_all_users_with_stats()
    sent = 0
    failed = 0
    
    await message.answer(f"📨 Начинаю рассылку для {len(users)} пользователей...")
    
    for user in users:
        try:
            await bot.send_message(
                chat_id=user['user_id'],
                text=f"""
📢 СООБЩЕНИЕ ОТ АДМИНИСТРАЦИИ

{message.text}

---
Это автоматическое сообщение.
По вопросам обращайтесь к администрации.
"""
            )
            sent += 1
            await asyncio.sleep(0.05)
        except:
            failed += 1
    
    await message.answer(
        f"✅ Рассылка завершена!\n"
        f"📤 Отправлено: {sent}\n"
        f"❌ Не отправлено: {failed}\n"
        f"📊 Доставлено: {sent/(sent+failed)*100:.1f}%"
    )
    await state.clear()

@dp.message(lambda message: message.text == "✉️ ЛИЧНОЕ СООБЩЕНИЕ")
async def admin_private_start(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    
    await message.answer(
        "Введите ID пользователя:",
        reply_markup=get_back_keyboard()
    )
    await state.set_state(AdminStates.waiting_private_user)

@dp.message(AdminStates.waiting_private_user)
async def admin_private_get_user(message: types.Message, state: FSMContext):
    if message.text == "🔙 Назад":
        await state.clear()
        await admin_panel_handler(message)
        return
    
    try:
        user_id = int(message.text)
        user = db.get_user(user_id)
        
        if not user:
            await message.answer("Пользователь не найден!")
            await state.clear()
            return
        
        await state.update_data(user_id=user_id)
        
        await message.answer(
            f"👤 Пользователь: {user['first_name']} (ID: {user_id})\n"
            f"💰 Баланс: {user['score']:,} очков\n"
            f"⭐ VIP: {VIP_LEVELS[user['vip_level']]}\n\n"
            f"Введите сообщение:",
            reply_markup=get_back_keyboard()
        )
        await state.set_state(AdminStates.waiting_private_message)
        
    except ValueError:
        await message.answer("Введите корректный ID!")

@dp.message(AdminStates.waiting_private_message)
async def admin_private_send(message: types.Message, state: FSMContext):
    if message.text == "🔙 Назад":
        await state.clear()
        await admin_panel_handler(message)
        return
    
    data = await state.get_data()
    user_id = data['user_id']
    
    try:
        await bot.send_message(
            chat_id=user_id,
            text=f"""
📩 ЛИЧНОЕ СООБЩЕНИЕ ОТ АДМИНИСТРАЦИИ

{message.text}

---
Это личное сообщение от администратора.
Отвечать на него не нужно.
"""
        )
        await message.answer(f"✅ Сообщение отправлено пользователю ID: {user_id}")
    except:
        await message.answer(f"❌ Не удалось отправить сообщение пользователю ID: {user_id}")
    
    await state.clear()

@dp.message(lambda message: message.text == "🚫 ЗАБАНИТЬ")
async def admin_ban_start(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    
    await message.answer(
        "Введите ID пользователя для бана:",
        reply_markup=get_back_keyboard()
    )
    await state.set_state(AdminStates.waiting_ban_user)

@dp.message(AdminStates.waiting_ban_user)
async def admin_ban_get_user(message: types.Message, state: FSMContext):
    if message.text == "🔙 Назад":
        await state.clear()
        await admin_panel_handler(message)
        return
    
    try:
        user_id = int(message.text)
        user = db.get_user(user_id)
        
        if not user:
            await message.answer("Пользователь не найден!")
            await state.clear()
            return
        
        if user['is_banned']:
            await message.answer("Пользователь уже забанен!")
            await state.clear()
            return
        
        await state.update_data(user_id=user_id)
        
        await message.answer(
            f"👤 Пользователь: {user['first_name']} (ID: {user_id})\n"
            f"💰 Баланс: {user['score']:,} очков\n"
            f"⭐ VIP: {VIP_LEVELS[user['vip_level']]}\n"
            f"🎮 Игр: {user['total_games']}\n\n"
            f"Введите причину бана:",
            reply_markup=get_back_keyboard()
        )
        await state.set_state(AdminStates.waiting_ban_reason)
        
    except ValueError:
        await message.answer("Введите корректный ID!")

@dp.message(AdminStates.waiting_ban_reason)
async def admin_ban_process(message: types.Message, state: FSMContext):
    if message.text == "🔙 Назад":
        await state.clear()
        await admin_panel_handler(message)
        return
    
    data = await state.get_data()
    user_id = data['user_id']
    
    if db.ban_user(user_id, message.text):
        await message.answer(f"✅ Пользователь ID: {user_id} забанен.\n📝 Причина: {message.text}")
        
        try:
            await bot.send_message(
                chat_id=user_id,
                text=f"""
🚫 ВАШ АККАУНТ ЗАБЛОКИРОВАН

Ваш аккаунт был заблокирован администратором.

📝 Причина: {message.text}

❌ Теперь вы не можете:
• Играть в игры
• Получать бонусы
• Участвовать в розыгрышах

📞 По вопросам разбана обращайтесь к администрации.
"""
            )
        except:
            pass
    else:
        await message.answer("❌ Ошибка при бане пользователя!")
    
    await state.clear()

@dp.message(lambda message: message.text == "✅ РАЗБАНИТЬ")
async def admin_unban_start(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    
    await message.answer(
        "Введите ID пользователя для разбана:",
        reply_markup=get_back_keyboard()
    )
    await state.set_state(AdminStates.waiting_unban_user)

@dp.message(AdminStates.waiting_unban_user)
async def admin_unban_process(message: types.Message, state: FSMContext):
    if message.text == "🔙 Назад":
        await state.clear()
        await admin_panel_handler(message)
        return
    
    try:
        user_id = int(message.text)
        user = db.get_user(user_id)
        
        if not user:
            await message.answer("Пользователь не найден!")
            await state.clear()
            return
        
        if not user['is_banned']:
            await message.answer("Пользователь не забанен!")
            await state.clear()
            return
        
        if db.unban_user(user_id):
            await message.answer(f"✅ Пользователь ID: {user_id} разбанен.")
            
            try:
                await bot.send_message(
                    chat_id=user_id,
                    text=f"""
✅ ВАШ АККАУНТ РАЗБЛОКИРОВАН

Ваш аккаунт был разблокирован администратором.

🎉 Теперь вы снова можете:
• Играть в игры
• Получать бонусы
• Участвовать в розыгрышах

Добро пожаловать обратно!
"""
                )
            except:
                pass
        else:
            await message.answer("❌ Ошибка при разбане пользователя!")
        
        await state.clear()
        
    except ValueError:
        await message.answer("Введите корректный ID!")

@dp.message(lambda message: message.text == "📈 АНАЛИТИКА ИГР")
async def admin_analytics_handler(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    
    game_stats = db.get_game_statistics()
    
    db.cursor.execute("""
        SELECT 
            game_name, 
            COUNT(*) as games_count, 
            SUM(win_amount) as total_wins,
            SUM(CASE WHEN win_amount > 0 THEN 1 ELSE 0 END) as wins_count
        FROM game_history 
        GROUP BY game_name 
        ORDER BY games_count DESC
    """)
    games_data = db.cursor.fetchall()
    
    db.cursor.execute("""
        SELECT DATE(timestamp) as date, COUNT(*) as games_count
        FROM game_history 
        GROUP BY DATE(timestamp)
        ORDER BY date DESC
        LIMIT 7
    """)
    daily_stats = db.cursor.fetchall()
    
    analytics_text = f"""
📈 АНАЛИТИКА ИГР

📊 ОБЩАЯ СТАТИСТИКА:
Всего сыграно игр: {game_stats['total_games']}
Всего заработано: {game_stats['total_wins']:,} очков
Процент побед: {game_stats['win_rate']:.1f}%

🎮 СТАТИСТИКА ПО ИГРАМ:
"""
    
    for game in games_data:
        games_count = game['games_count'] or 0
        wins_count = game['wins_count'] or 0
        total_wins = game['total_wins'] or 0
        win_rate = (wins_count / games_count * 100) if games_count > 0 else 0
        avg_win = total_wins / games_count if games_count > 0 else 0
        
        analytics_text += f"\n🎮 {game['game_name']}:"
        analytics_text += f"\n   📊 Игр: {games_count}"
        analytics_text += f"\n   ✅ Побед: {wins_count} ({win_rate:.1f}%)"
        analytics_text += f"\n   💰 Выиграно: {total_wins:,} очков"
        analytics_text += f"\n   📈 Средний выигрыш: {avg_win:.0f} очков"
    
    if daily_stats:
        analytics_text += "\n\n📅 АКТИВНОСТЬ ПО ДНЯМ (последние 7 дней):"
        for day_stat in daily_stats:
            analytics_text += f"\n📅 {day_stat['date']}: {day_stat['games_count']} игр"
    
    # Отправляем частями если слишком длинное
    if len(analytics_text) > 4000:
        parts = [analytics_text[i:i+4000] for i in range(0, len(analytics_text), 4000)]
        for part in parts:
            await message.answer(part)
    else:
        await message.answer(analytics_text)

@dp.message(lambda message: message.text == "🔄 РЕЖИМ ИГРОКА")
async def player_mode_handler(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    
    await message.answer("🔄 Переключен в режим игрока", reply_markup=get_main_menu(True))

# ========== ЗАПУСК БОТА ==========
async def main():
    logger.info("=" * 50)
    logger.info("🤖 NFT GIVEAWAY BOT STARTING")
    logger.info(f"📅 Start time: {datetime.datetime.now()}")
    logger.info(f"👑 Admin ID: {ADMIN_ID}")
    logger.info("=" * 50)
    
    # Инициализация базы данных
    try:
        users_count = db.get_all_users_count()
        logger.info(f"✅ Database initialized. Total users: {users_count}")
    except Exception as e:
        logger.error(f"❌ Database error: {e}")
    
    # Отправляем уведомление админу
    try:
        await bot.send_message(
            ADMIN_ID,
            f"""
🤖 NFT Giveaway Bot ЗАПУЩЕН!

📅 {datetime.datetime.now().strftime('%d.%m.%Y %H:%M:%S')}
✅ Бот работает в облаке
🔄 Готов принимать команды

👥 Пользователей: {users_count}
🎮 Игр сыграно: {db.get_game_statistics()['total_games']}
"""
        )
        logger.info("✅ Startup message sent to admin")
    except Exception as e:
        logger.warning(f"⚠️ Could not send startup message to admin: {e}")
    
    # Запускаем поллинг
    logger.info("🔄 Starting polling...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("🛑 Bot stopped by user (KeyboardInterrupt)")
    except Exception as e:
        logger.error(f"❌ Critical error: {e}")
        
        # Пытаемся уведомить админа об ошибке
        try:
            bot_token = BOT_TOKEN
            admin_id = ADMIN_ID
            
            # Создаем временного бота для отправки ошибки
            from aiogram import Bot as TempBot
            temp_bot = TempBot(token=bot_token)
            
            asyncio.run(temp_bot.send_message(
                admin_id,
                f"🚨 БОТ УПАЛ С ОШИБКОЙ:\n\n{str(e)[:300]}"
            ))
            asyncio.run(temp_bot.session.close())
        except:
            pass