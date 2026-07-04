pip install aiogram aiosqlite

import asyncio
import random
import time
import aiosqlite

from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State

TOKEN = "PASTE_TOKEN_HERE"

START_BALANCE = 1000
DB = "casino.db"

import os
bot = (token=os.getenv('8793853271:AAE19QNVxrZMwvGokPuXMsJ71DpJ5sXpyGM'))
dp = Dispatcher()

current_game = {}
last_message = {}


# ───────────────── DATABASE ─────────────────
async def init():
    async with aiosqlite.connect(DB) as db:
        await db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            balance INTEGER DEFAULT 1000,
            locked INTEGER DEFAULT 0,
            turnover INTEGER DEFAULT 0,
            ref_id INTEGER,
            last_bonus INTEGER DEFAULT 0
        )
        """)
        await db.execute("""
        CREATE TABLE IF NOT EXISTS logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            game TEXT,
            bet INTEGER,
            result TEXT,
            win INTEGER
        )
        """)
        await db.commit()


async def add_user(uid):
    async with aiosqlite.connect(DB) as db:
        await db.execute("INSERT OR IGNORE INTO users(user_id) VALUES(?)", (uid,))
        await db.commit()


async def user(uid):
    async with aiosqlite.connect(DB) as db:
        cur = await db.execute("SELECT * FROM users WHERE user_id=?", (uid,))
        return await cur.fetchone()


async def update_balance(uid, amount):
    async with aiosqlite.connect(DB) as db:
        await db.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amount, uid))
        await db.commit()


async def lock(uid, val):
    async with aiosqlite.connect(DB) as db:
        await db.execute("UPDATE users SET locked=? WHERE user_id=?", (val, uid))
        await db.commit()


async def add_log(uid, game, bet, result, win):
    async with aiosqlite.connect(DB) as db:
        await db.execute("INSERT INTO logs(user_id,game,bet,result,win) VALUES(?,?,?,?,?)",
                         (uid, game, bet, result, win))
        await db.commit()


async def top():
    async with aiosqlite.connect(DB) as db:
        cur = await db.execute("SELECT user_id,balance FROM users ORDER BY balance DESC LIMIT 10")
        return await cur.fetchall()


async def add_turnover(uid, bet):
    async with aiosqlite.connect(DB) as db:
        await db.execute("UPDATE users SET turnover = turnover + ? WHERE user_id=?", (bet, uid))
        await db.commit()


async def all_users():
    async with aiosqlite.connect(DB) as db:
        cur = await db.execute("SELECT user_id FROM users")
        return await cur.fetchall()


async def get_turnover(uid):
    async with aiosqlite.connect(DB) as db:
        cur = await db.execute("SELECT turnover, ref_id FROM users WHERE user_id=?", (uid,))
        return await cur.fetchone()


async def reset_turnover(uid):
    async with aiosqlite.connect(DB) as db:
        await db.execute("UPDATE users SET turnover=0 WHERE user_id=?", (uid,))
        await db.commit()


async def set_ref(uid, ref):
    async with aiosqlite.connect(DB) as db:
        await db.execute("UPDATE users SET ref_id=? WHERE user_id=?", (ref, uid))
        await db.commit()


# ───────────────── UI ─────────────────
MAIN = InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text="🎲 Dice", callback_data="game:dice")],
    [InlineKeyboardButton(text="⚽ Football", callback_data="game:football"),
     InlineKeyboardButton(text="🏀 Basket", callback_data="game:basket")],
    [InlineKeyboardButton(text="🎯 Darts", callback_data="game:darts"),
     InlineKeyboardButton(text="🎳 Bowling", callback_data="game:bowling")],
    [InlineKeyboardButton(text="🎰 Slots", callback_data="game:slots")],
    [InlineKeyboardButton(text="💰 Balance", callback_data="balance"),
     InlineKeyboardButton(text="🏆 Top", callback_data="top")],
    [InlineKeyboardButton(text="🎁 Bonus", callback_data="bonus")]
])

BET = InlineKeyboardMarkup(inline_keyboard=[
    [
        InlineKeyboardButton(text="100", callback_data="bet:100"),
        InlineKeyboardButton(text="500", callback_data="bet:500"),
    ],
    [
        InlineKeyboardButton(text="1000", callback_data="bet:1000"),
        InlineKeyboardButton(text="5000", callback_data="bet:5000"),
    ],
])


# ───────────────── FSM ─────────────────
class Game(StatesGroup):
    bet = State()


# ───────────────── SLOT ENGINE ─────────────────
SYMBOLS = ["🍒", "🍋", "🍇", "⭐", "7️⃣"]
WEIGHTS = [30, 30, 25, 10, 5]


def spin():
    return [
        random.choices(SYMBOLS, WEIGHTS)[0],
        random.choices(SYMBOLS, WEIGHTS)[0],
        random.choices(SYMBOLS, WEIGHTS)[0],
    ]


def eval_slots(r):
    if r[0] == r[1] == r[2] == "7️⃣":
        return 64
    if r[0] == r[1] == r[2]:
        return 16
    if len(set(r)) == 2:
        return 4
    return 0


# ───────────────── UI HELPERS ─────────────────
async def show_menu(chat_id, text="🎰 Casino"):
    msg = await bot.send_message(chat_id, text, reply_markup=MAIN)
    last_message[chat_id] = msg.message_id


async def edit(chat_id, text, kb=None):
    await bot.edit_message_text(text, chat_id, last_message[chat_id], reply_markup=kb)


# ───────────────── START ─────────────────
@dp.message(CommandStart())
async def start(msg: Message):
    await add_user(msg.from_user.id)

    args = msg.text.split()
    if len(args) > 1:
        await set_ref(msg.from_user.id, int(args[1]))

    await show_menu(msg.chat.id)


# ───────────────── GAME SELECT ─────────────────
@dp.callback_query(F.data.startswith("game:"))
async def game(call: CallbackQuery):
    current_game[call.from_user.id] = call.data.split(":")[1]
    await edit(call.message.chat.id, "💵 Choose bet:", BET)


# ───────────────── BET ─────────────────
@dp.callback_query(F.data.startswith("bet:"))
async def bet(call: CallbackQuery):
    uid = call.from_user.id
    u = await user(uid)

    bet = int(call.data.split(":")[1])
    if u[1] < bet:
        return await call.answer("No money", show_alert=True)

    await lock(uid, 1)
    game = current_game.get(uid)

    win = 0
    result = ""

    # ─ DICE
    if game == "dice":
        d = await call.message.answer_dice("🎲")
        v = d.dice.value
        win = bet * 2 if v >= 4 else -bet
        result = str(v)

    # ─ FOOTBALL
    elif game == "football":
        d = await call.message.answer_dice("⚽")
        win = int(bet * 1.6) if d.dice.value == 5 else -bet
        result = str(d.dice.value)

    # ─ BASKET
    elif game == "basket":
        d = await call.message.answer_dice("🏀")
        win = int(bet * 2.5) if d.dice.value == 5 else -bet
        result = str(d.dice.value)

    # ─ DARTS
    elif game == "darts":
        d = await call.message.answer_dice("🎯")
        win = int(bet * 6) if d.dice.value == 6 else -bet
        result = str(d.dice.value)

    # ─ BOWLING
    elif game == "bowling":
        d = await call.message.answer_dice("🎳")
        win = int(bet * 6) if d.dice.value == 6 else -bet
        result = str(d.dice.value)

    # ─ SLOTS (PRO)
    elif game == "slots":
        m = await call.message.answer("🎰 Spinning...")
        r = spin()
        mult = eval_slots(r)
        win = bet * mult if mult else -bet
        result = " ".join(r)

        await m.edit_text(f"🎰 {' | '.join(r)}\nResult x{mult if mult else 0}")

    await update_balance(uid, win)
    await add_log(uid, game, bet, result, win)
    await add_turnover(uid, bet)
    await lock(uid, 0)

    await edit(call.message.chat.id, f"Result: {win}")


# ───────────────── TOP ─────────────────
@dp.callback_query(F.data == "top")
async def top_h(call: CallbackQuery):
    t = await top()
    text = "🏆 TOP:\n\n"
    for i, (uid, bal) in enumerate(t, 1):
        text += f"{i}. {uid} — {bal}\n"
    await call.message.answer(text)


# ───────────────── BONUS (200 / 24h) ─────────────────
async def bonus(uid):
    u = await user(uid)
    now = int(time.time())
    if now - u[5] > 86400:
        async with aiosqlite.connect(DB) as db:
            await db.execute("UPDATE users SET balance = balance + 200, last_bonus=? WHERE user_id=?",
                             (now, uid))
            await db.commit()
        return True
    return False


@dp.callback_query(F.data == "bonus")
async def bonus_h(call: CallbackQuery):
    ok = await bonus(call.from_user.id)
    await call.answer("🎁 +200" if ok else "Wait 24h", show_alert=True)


# ───────────────── REFERRAL LOOP ─────────────────
async def ref_loop():
    while True:
        users = await all_users()

        for (uid,) in users:
            t = await get_turnover(uid)
            if t and t[1]:
                reward = int(t[0] * 0.05)
                await update_balance(t[1], reward)

            await reset_turnover(uid)

        await asyncio.sleep(900)


# ───────────────── MAIN ─────────────────
async def main():
    await init()
    asyncio.create_task(ref_loop())
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
