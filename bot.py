# -*- coding: utf-8 -*-
"""
FULL FINAL — Single File Telegram Bot

Includes:
- Original features (menus, join check, deposit, withdraw, spin, blindbox, double)
- Owner commands (approve_entry, approve, reject, setwave, setkpay, setphoto, sendtousers, getdata,
                  loaddata, giveusermoney, setwinrate, getwinrate, setspinrate, setblindboxrate,
                  tree, ban, unban, allusers, checkbalance, generateairdropcode)
- Referral: inviter gets 5000 ONLY when referred user becomes PAID; ENTRY_FEE NOT credited to paid user
- Referral milestone bonuses (REFERRAL_BONUSES)
- Real announcements (Withdraw/Big Wins) with masked last-name + masked phone
- Fake post commands: /setfakewithdraw, /setfakespinwin, /setfakeblindbox
- Fake names store: user names vs payment names (separate) + commands to set/see/delete
- Auto fake posting scheduler: up to 8 fake withdraws every 2 hours (randomized) per day, and up to 7 big wins/day (randomized)
- Join-check for two channels (id + link)
- Data persistence to data.json
"""

# -------------------- IMPORTS --------------------
import asyncio
import logging
import json
import os
import random
import re
from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup, BotCommand
)
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters, ContextTypes
)

# -------------------- CONFIG --------------------
BOT_TOKEN = "8402733174:AAHG1y-O_zF94d5ks-ZIiS3cvhKz8GTMdlg"  # <— REPLACE
OWNER_ID = 1896158899
ANNOUNCE_CHANNEL = -1002556329150

# Channels to join (id + link)
JOIN_CHANNELS = [
    {"id": -1002991435813, "link": "https://t.me/MM_CASHKING_OFFICIAL"},
    {"id": -1002556329150, "link": "https://t.me/MM_CASHKING_WITHDRAW"},
]

# Pricing & Game Config
ENTRY_FEE = 10000
REF_COMMISSION = 5000
MIN_WITHDRAW = 25000


SPIN_PRICE = 3000
SPIN_PRIZES = [0, 2000, 5000, 10000, 20000, 30000]
SPIN_RATES  = [1, 95, 1, 1, 1, 1]   # default % sum=100
SPIN_BIGWIN_THRESHOLD = 20000
WHEEL_EMOJIS: List[str] = ["🍒", "🍋", "🍉", "🍇", "🍎", "⭐"]  # used in Part 2
PRIZE_MAP = dict(zip(WHEEL_EMOJIS, SPIN_PRIZES))
SPIN_LEGEND_TEXT = "\n".join([f"{e} = {'ဗလာ' if p==0 else p}" for e, p in PRIZE_MAP.items()])

WIN_RATE = 30  # % for Double Or Nothing (win if randint<=WIN_RATE)

BLIND_BOX_PRICE  = 5000
BLIND_BOX_PRIZES = [0, 5000, 10000, 20000, 50000]
BLIND_BOX_RATES  = [45,  30,    15,    8,     2]  # % sum=100

DATA_FILE = "data.json"


# Auto-fake config (per day maxima)
AUTO_FAKE_WITHDRAW_MAX = 95     # up to 8/day
AUTO_FAKE_BIGWIN_MAX   = 30    # up to 7/day
AUTO_FAKE_ENABLED = True       # toggle with /autofakeon /autofakeoff
AUTO_FAKE_MIN_GAP_MIN = 20     # random gap (min)
AUTO_FAKE_MAX_GAP_MIN = 60    # random gap (max)

# -------------------- STATE --------------------
users: Dict[int, Dict[str, Any]] = {}
pending_withdraws: Dict[int, int] = {}
referrals: Dict[int, list] = {}

payment_accounts = {  # owner display accounts for deposit
    "wave": None,   # text like: "WAVE | Ko Aung | 09xxxxxxx"
    "kpay": None,   # text like: "KPAY | Ma Ei | 09yyyyyyy"
}

channel_photo_id: Optional[str] = None  # announce header image (optional)

# Airdrop codes simple (single-use)
airdrops_codes: Dict[str, int] = {}  # {"CODE": amount}

# Fake name pools (separate)
fake_user_names: List[str] = []      # for display username (winners/withdraw)
fake_payment_names: List[str] = []   # for payment name (account holder)

# Auto-fake counters
auto_fake_counters = {
    "date": datetime.now().date().isoformat(),
    "withdraw_count": 0,
    "bigwin_count": 0,
}

# Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("bot")


# -------------------- PERSISTENCE --------------------
def save_data():
    data = {
        "users": users,
         "banned": False,
        "pending_withdraws": pending_withdraws,
        "referrals": referrals,
        "payment_accounts": payment_accounts,
        "channel_photo_id": channel_photo_id,
        "airdrops_codes": airdrops_codes,
        "win_rate": WIN_RATE,
        "spin_rates": SPIN_RATES,
        "blind_box_rates": BLIND_BOX_RATES,
        "fake_user_names": fake_user_names,
        "fake_payment_names": fake_payment_names,
        "auto_fake_counters": auto_fake_counters,
        "auto_fake_enabled": AUTO_FAKE_ENABLED,
    }
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def load_data():
    global users, pending_withdraws, referrals, payment_accounts
    global channel_photo_id, airdrops_codes, WIN_RATE, SPIN_RATES, BLIND_BOX_RATES
    global fake_user_names, fake_payment_names, auto_fake_counters, AUTO_FAKE_ENABLED

    if not os.path.exists(DATA_FILE):
        return

    with open(DATA_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    users.clear()
    users.update({int(k): v for k, v in data.get("users", {}).items()})

    pending_withdraws.clear()
    pending_withdraws.update({int(k): v for k, v in data.get("pending_withdraws", {}).items()})

    referrals.clear()
    referrals.update({int(k): v for k, v in data.get("referrals", {}).items()})

    payment_accounts.update(data.get("payment_accounts", {"wave": None, "kpay": None}))
    globals()["channel_photo_id"] = data.get("channel_photo_id")

    airdrops_codes.clear()
    airdrops_codes.update(data.get("airdrops_codes", {}))

    globals()["WIN_RATE"] = int(data.get("win_rate", WIN_RATE))
    globals()["SPIN_RATES"] = list(map(int, data.get("spin_rates", SPIN_RATES)))
    globals()["BLIND_BOX_RATES"] = list(map(int, data.get("blind_box_rates", BLIND_BOX_RATES)))

    fake_user_names[:] = data.get("fake_user_names", [])
    fake_payment_names[:] = data.get("fake_payment_names", [])

    if "auto_fake_counters" in data:
        auto_fake_counters.update(data["auto_fake_counters"])
    AUTO_FAKE_ENABLED = bool(data.get("auto_fake_enabled", True))


# -------------------- HELPERS --------------------
async def require_paid(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    uid = update.effective_user.id
    ensure_user(uid)
    if users[uid].get("paid"):
        return True
    await (update.message or update.callback_query.message).reply_text(
        "⚠️ ဝင်ကြေးမပေးသေးပါ ❌\n\n💳 အရင်ဝင်ကြေးပေးသွင်းပြီးမှ အသုံးပြုနိုင်မည်",
        reply_markup=build_main_menu(context.bot.username)
    )
    return False
    
def ensure_user(uid: int):
    if uid not in users:
        users[uid] = {
            "name": "",
            "username": None,
            "paid": False,
            "balance": 0,
            "ref": None,          # inviter id
            "banned": False,
            "payout_method": None,  # "wave" | "kpay"
            "payout_name": None,
            "payout_phone": None,
            "double_amount": 5000,
            "blindbox_count": 0,
            "last_blindbox_date": None,
            "spin_count": 0,
            "last_spin_date": None,
        }

def get_name(uobj) -> str:
    return (getattr(uobj, "first_name", None) or "").strip() or str(getattr(uobj, "id", ""))

def mask_phone(phone: Optional[str]) -> str:
    if not phone:
        return "-"
    digits = re.sub(r"\D", "", phone)
    if len(digits) <= 4:
        return "*" * len(digits)
    return digits[:4] + "****" + digits[-2:]

def mask_last_name(name: str) -> str:
    if not name:
        return "-"
    parts = name.split()
    if len(parts) == 1:
        # single word → keep first letter + ***
        return parts[0][0] + "****"
    # last token masked
    parts[-1] = parts[-1][0] + "***"
    return " ".join(parts)

def get_paid_referrals_count(uid: int) -> int:
    my_refs = referrals.get(uid, [])
    return sum(1 for r in my_refs if users.get(r, {}).get("paid"))

async def check_referral_milestone(bot, ref_id: int):
    """When referrer reaches a milestone, add bonus and notify."""
    count = get_paid_referrals_count(ref_id)
    if count in REFERRAL_BONUSES:
        bonus = REFERRAL_BONUSES[count]
        users.setdefault(ref_id, {})
        users[ref_id]["balance"] = users[ref_id].get("balance", 0) + bonus
        save_data()
        try:
            await bot.send_message(
                ref_id,
                (
                    "🎉 အထူးပရိုမိုရှင်း Bonus!\n\n"
                    f"သင့် Paid Referrals = {count}\n"
                    f"🎁 Bonus = {bonus} ကျပ် ထည့်ပေးပြီးပါပြီ 💸\n"
                    f"Balance = {users[ref_id]['balance']}"
                )
            )
        except Exception:
            pass

async def check_join(bot, user_id: int) -> bool:
    for ch in JOIN_CHANNELS:
        try:
            member = await bot.get_chat_member(ch["id"], user_id)
            if member.status not in ("member", "administrator", "creator"):
                return False
        except Exception:
            return False
    return True

async def send_to_channel(bot, text: str, reply_markup=None, parse_mode: Optional[str] = None):
    if channel_photo_id:
        await bot.send_photo(
            chat_id=ANNOUNCE_CHANNEL,
            photo=channel_photo_id,
            caption=text or " ",
            reply_markup=reply_markup,
            parse_mode=parse_mode
        )
    else:
        await bot.send_message(
            chat_id=ANNOUNCE_CHANNEL,
            text=text,
            reply_markup=reply_markup,
            parse_mode=parse_mode
        )

def pick_fake_username() -> str:
    if fake_user_names:
        return random.choice(fake_user_names)
    # fallback random
    samples = [
    "Moe Thu",
    "Pyae Thet",
    "Sandi Naing",
    "Yoon Thet",
    "Zayar Hlaing",
    "Pyae Phyo",
    "Sandi Mon",
    "Zayar Kyaw",
    "Shwe Htwe",
    "Khine Thu",
    "Thura Yee",
    "Nandar Oo",
    "Sin Mon",
    "Phyo Kyaw",
    "Khant Hlaing",
    "Honey Aye",
    "Su Thet",
    "Ko Mon",
    "Nandar Win",
    "Cherry Lwin",
    "May Htike",
    "Aye Kyaw",
    "Toe Naing",
    "Wai Mon",
    "Thu Lin",
    "Ei Myint",
    "Pwint Zaw",
    "Khine Aye",
    "Moe Phyo",
    "Thazin Soe",
    "Ko Naing",
    "Pyae Kyaw",
    "Su Mon",
    "Hnin Tun",
    "Min Hlaing",
    "Nay Thet",
    "Swan Htut",
    "Aung Win",
    "Htike Phyo",
    "Htoo Zaw",
    "Shwe Yee",
    "Khant Htike",
    "Sin Thu",
    "Hla Myint",
    "Thura Lwin",
    "Cherry Mon",
    "Ei Zaw",
    "May Aye",
    "Phyu Naing",
    "Pwint Hlaing",
    "Zayar Oo",
    "Ko Lin",
    "Nay Thu",
    "Thida Aye",
    "Honey Win",
    "Khine Phyo",
    "Hnin Lwin",
    "Pyae Htwe",
    "Moe Soe",
    "Su Naing",
    "Toe Kyaw",
    "Htike Mon",
    "Htoo Hlaing",
    "Phyo Htut",
    "Min Zaw",
    "Pwint Thet",
    "Thazin Lin",
    "Khant Myint",
    "Aung Kyaw",
    "Swan Lwin",
    "Yoon Mon",
    "Thura Aye",
    "Sin Htwe",
    "Nandar Lin",
    "Ko Win",
    "Cherry Htut",
    "May Naing",
    "Hnin Yee",
    "Khine Htut",
    "Moe Lin",
    "Sandi Phyo",
    "Shwe Mon",
    "Ei Naing",
    "Htike Thet",
    "Su Kyaw",
    "Toe Htwe",
    "Min Htut",
    "Pyae Htike",
    "Honey Lin",
    "Aye Lwin",
    "Pwint Mon",
    "Nay Kyaw",
    "Khant Thet",
    "Moe Myint",
    "Yoon Lin",
    "Thida Kyaw",
    "Cherry Hlaing",
    "Khine Zaw",
    "Aung Lwin",
    "Hlaing Win",
    "Ei Thu",
    "Hnin Phyo",
    "Swan Kyaw",
    "Shwe Htike",
    "Htike Zaw",
    "May Lin",
    "Phyo Lwin",
    "Toe Phyo",
    "Pwint Aye",
    "Moe Kyaw",
    "Honey Phyo",
    "Khine Lin",
    "Nay Myint",
    "Thura Naing",
    "Su Lin",
    "Yoon Aye",
    "Cherry Kyaw",
    "Htike Lwin",
    "Ko Zaw",
    "Sin Naing",
    "Khant Kyaw",
    "Moe Lwin",
    "Ei Soe",
    "Pyae Naing",
    "Pwint Kyaw",
    "Swan Naing",
    "Shwe Aye",
    "Hnin Zaw",
    "Toe Aye",
    "Min Lin",
    "Honey Naing",
    "Cherry Aye",
    "Khine Win",
    "Su Win",
    "Htike Naing",
    "Pwint Htike",
    "Khant Aye",
    "Nandar Aye",
    "May Win",
    "Sandi Win",
    "Thida Win",
    "Shwe Win",
    "Toe Win",
    "Min Win",
    "Phyo Win",
    "Khine Win",
    "Pwint Win",
    "Aung Win",
    "Ei Win",
    "Ko Win",
    "Nay Win",
    "Hnin Win",
    "Cherry Win",
    "Sin Win",
    "Khant Win",
    "Yoon Win",
    "Honey Win",
    "Moe Win",
    "Su Win",
    "Thura Win",
    "Htike Win",
    "Pyae Win",
    "Pwint Naing",
    "Min Naing",
    "Aung Naing",
    "Ko Naing",
    "Hla Naing",
    "Swan Naing",
    "Yoon Naing",
    "Thura Naing",
    "Khant Naing",
    "Honey Naing",
    "Moe Naing",
    "Su Naing",
    "Htike Naing",
    "Pyae Naing",
    "Ei Naing",
    "Sin Naing",
    "Nandar Naing",
    "Cherry Naing",
    "May Naing",
    "Phyu Naing",
    "Thida Naing",
    "Pwint Naing",
    "Khine Naing",
    "Phyo Naing",
    "Hnin Naing",
    "Toe Naing",
    "Min Naing",
    "Win Naing",
    "Lin Naing",
    "Sandi Naing",
    "Aye Naing",
    "Mon Naing",
    "Htut Naing",
    "Thet Naing",
    "Yee Naing",
    "Htike Lin",
    "Pwint Lin",
    "Khant Lin",
    "Nandar Lin",
    "May Lin",
    "Sandi Lin",
    "Thida Lin",
    "Shwe Lin",
    "Toe Lin",
    "Min Lin",
    "Phyo Lin",
    "Khine Lin",
    "Aung Lin",
    "Ei Lin",
    "Ko Lin",
    "Nay Lin",
    "Hnin Lin",
    "Cherry Lin",
    "Sin Lin",
    "Honey Lin",
    "Moe Lin",
    "Su Lin",
    "Thura Lin",
    "Htike Lin",
    "Pyae Lin",
    "Pwint Kyaw",
    "Khant Kyaw",
    "Nandar Kyaw",
    "May Kyaw",
    "Sandi Kyaw",
    "Thida Kyaw",
    "Shwe Kyaw",
    "Toe Kyaw",
    "Min Kyaw",
    "Phyo Kyaw",
    "Khine Kyaw",
    "Aung Kyaw",
    "Ei Kyaw",
    "Ko Kyaw",
    "Nay Kyaw",
    "Hnin Kyaw",
    "Cherry Kyaw",
    "Sin Kyaw",
    "Honey Kyaw",
    "Moe Kyaw",
    "Su Kyaw",
    "Thura Kyaw",
    "Htike Kyaw",
    "Pyae Kyaw",
    "Pwint Hlaing",
    "Khant Hlaing",
    "Nandar Hlaing",
    "May Hlaing",
    "Sandi Hlaing",
    "Thida Hlaing",
    "Shwe Hlaing",
    "Toe Hlaing",
    "Min Hlaing",
    "Phyo Hlaing",
    "Khine Hlaing",
    "Aung Hlaing",
    "Ei Hlaing",
    "Ko Hlaing",
    "Nay Hlaing",
    "Hnin Hlaing",
    "Cherry Hlaing",
    "Sin Hlaing",
    "Honey Hlaing",
    "Moe Hlaing",
    "Su Hlaing",
    "Thura Hlaing",
    "Htike Hlaing",
    "Pyae Hlaing"
    ".CrazyPrincess~",
    ".LionStar.",
    "-DrKiller-",
    "BigEagle-",
    "xDogLady-",
    "-DragonPrincessxx",
    ".DarkDemon.",
    "-CuteSlayerx",
    "~AngryGirl",
    "XxStarCatx",
    ".BearMasterXx",
    "_IceDragon",
    ".WildLadyx",
    "_EpicBoyx",
    ".EpicBoy~",
    "EpicCat-",
    "MightyWolfxx",
    "xIceCatx",
    "xxMsHunter_",
    "-LionWizardxx",
    "BabyPrincess",
    "HotTiger-",
    "CoolDragon.",
    "ShadowLord",
    "LightAngel",
    "StarHero",
    "MoonQueen",
    "WolfHunter",
    "TigerSlayer",
    "DragonBoss",
    "CatLady",
    "DogMaster",
    "BearKing",
    "LionPrince",
    "FoxBaby",
    "EagleZero",
    "HappyGirl",
    "LonelyBoy",
    "SilentMan",
    "SweetHeart",
    "CrazyAngel",
    "DarkDevil",
    "FireWizard",
    "IceGhost",
    "WildDemon",
    "CuteStar",
    "AngryLady",
    "MrCool",
    "MsLovely",
    "DrMagic",
    "ProKiller",
    "EpicLord",
    "HotQueen",
    "BabyStar",
    "WolfPrince",
    "DragonHeart",
    "TigerGirl",
    "ShadowKing",
    "LightPrincess",
    "MoonCat",
    "StarDog",
    "LionHero",
    "FoxLady",
    "BearSlayer",
    "WolfMaster",
    "AngelBoy",
    "DevilGirl",
    "GhostHunter",
    "DemonLord",
    "HeroKing",
    "ZeroQueen",
    "HunterStar",
    "WizardFox",
    "AngelCat",
    "DevilDog",
    "PrincessWolf",
    "PrinceDragon",
    "BabyTiger",
    "StarLion",
    "MoonBear",
    "FireCat",
    "IceWolf",
    "DarkTiger",
    "LightDragon",
    "WildFox",
    "HappyEagle",
    "SilentLion",
    "CuteDog",
    "SweetCat",
    "CrazyBear",
    "AngryWolf",
    "LonelyDragon",
    "MightyTiger",
    "HotAngel",
    "CoolDevil",
    "EpicHunter",
    "ProWizard",
    "BabyPrincess",
    "MrShadow",
    "MsStar",
    "DrMoon",
    "XxDarkAngelxX",
    "~FireDragon~",
    "-CoolBoy-",
    "_EpicGirl_",
    "xxWolfKingxx",
    ".TigerQueen.",
    "~MoonStar~",
    "LightHero",
    "ShadowPrincess",
    "HappyWolf",
    "LonelyTiger",
    "SilentFox",
    "SweetEagle",
    "CrazyLion",
    "AngryBear",
    "CuteCat",
    "WildDog",
    "MightyDragon",
    "HotWolf",
    "CoolTiger",
    "DarkHero",
    "LightAngel",
    "StarLord",
    "MoonQueen",
    "WolfHunter",
    "TigerSlayer",
    "DragonBoss",
    "CatLady",
    "DogMaster",
    "BearKing",
    "LionPrince",
    "FoxBaby",
    "EagleZero",
    "HappyGirl",
    "LonelyBoy",
    "SilentMan",
    "SweetHeart",
    "CrazyAngel",
    "DarkDevil",
    "FireWizard",
    "IceGhost",
    "WildDemon",
    "CuteStar",
    "AngryLady",
    "MrCool",
    "MsLovely",
    "DrMagic",
    "ProKiller",
    "EpicLord",
    "HotQueen",
    "BabyStar",
    "WolfPrince",
    "DragonHeart",
    "TigerGirl",
    "ShadowKing",
    "LightPrincess",
    "MoonCat",
    "StarDog",
    "LionHero",
    "FoxLady",
    "BearSlayer",
    "WolfMaster",
    "AngelBoy",
    "DevilGirl",
    "GhostHunter",
    "DemonLord",
    "HeroKing",
    "ZeroQueen",
    "HunterStar",
    "WizardFox",
    "AngelCat",
    "DevilDog",
    "PrincessWolf",
    "PrinceDragon",
    "BabyTiger",
    "StarLion",
    "MoonBear",
    "FireCat",
    "IceWolf",
    "DarkTiger",
    "LightDragon",
    "WildFox",
    "HappyEagle",
    "SilentLion",
    "CuteDog",
    "SweetCat",
    "CrazyBear",
    "AngryWolf",
    "LonelyDragon",
    "MightyTiger",
    "HotAngel",
    "CoolDevil",
    "EpicHunter",
    "ProWizard",
    "BabyPrincess",
    "MrShadow",
    "MsStar",
    "DrMoon"
]
    return random.choice(samples)

def pick_fake_payname() -> str:
    if fake_payment_names:
        return random.choice(fake_payment_names)
    samples = [
    "Daw Hnin",
    "Daw Cherry Kyaw",
    "U Khant",
    "Su",
    "Hnin Myint",
    "U Nay Lwin",
    "Daw Hla",
    "Thura Oo",
    "U Cherry Min",
    "Daw May Kyaw",
    "U Zaw",
    "Yoon",
    "Daw Ei",
    "U Htet San",
    "Moe",
    "Daw Phyo Aung",
    "U Swan",
    "Khant Zaw",
    "U Phyo",
    "Daw Su Naing",
    "U Hlaing",
    "Aung Kyaw",
    "Daw May",
    "Pyae Lwin",
    "U Ei",
    "Daw Thura",
    "U Hnin Zaw",
    "May",
    "U Moe",
    "Daw Su Htwe",
    "Phyo Naing",
    "Daw Swan",
    "Ei Htut",
    "U Htet",
    "Daw Hnin Lwin",
    "U Nay",
    "Daw Cherry",
    "Su Lwin",
    "U Aung Myint",
    "Hla Naing",
    "Daw Yoon Zaw",
    "U Htet Oo",
    "Thura Kyaw",
    "Daw Swan Naing",
    "U Pyae San",
    "Cherry",
    "Daw Hla Htwe",
    "U Min",
    "Daw Ei Naing",
    "Yoon Myint",
    "U Phyo San",
    "Daw Pyae",
    "U Zaw Oo",
    "Daw Nay San",
    "Pyae",
    "Daw May Oo",
    "U Thura",
    "Hnin Lwin",
    "Daw Khant Kyaw",
    "U Moe Kyaw",
    "Daw Phyo Myint",
    "Su",
    "U Cherry",
    "Daw Min Naing",
    "U Nay Oo",
    "Ei",
    "Daw Hnin Kyaw",
    "U Phyo Naing",
    "Daw Yoon",
    "Aung",
    "U Swan Oo",
    "Daw Khant Lwin",
    "U Hla San",
    "Daw Htet",
    "Nay Naing",
    "U Cherry Zaw",
    "Daw May Lwin",
    "Zaw",
    "U Pyae",
    "Daw Ei Kyaw",
    "U Moe San",
    "Daw Phyu Kyaw",
    "Khant",
    "U Aung",
    "Daw Hnin Aung",
    "U Zaw San",
    "Daw Swan Kyaw",
    "Thura",
    "U Htet Lwin",
    "Daw Ei Sone",
    "U Min Oo",
    "Cherry Htwe",
    "Daw Nay Kyaw",
    "U Hla Oo",
    "May Htut",
    "Daw Htet Aung",
    "U Su",
    "Daw Yoon Lwin",
    "U Khant Min",
    "Daw Hnin Min",
    "Aung Naing",
    "U Phyo Lwin",
    "Daw Su",
    "U Zaw Kyaw",
    "Hla",
    "Daw Pyae Naing",
    "U Nay Kyaw",
    "Ei San",
    "Daw Moe Kyaw",
    "U Thura San",
    "Daw Khant",
    "Swan",
    "U Cherry San",
    "Daw Hla Min",
    "U Aung Oo",
    "Daw Ei Lwin",
    "U May",
    "Daw Su Lwin",
    "Zaw Lwin",
    "U Hnin",
    "Daw Pyae San",
    "U Moe Oo",
    "Daw Swan Aung",
    "U Khant San",
    "Daw May Aung",
    "Su Aung",
    "U Htet Kyaw",
    "Daw Hlaing",
    "U Nay San",
    "Daw Ei Oo",
    "Thura Htut",
    "U Phyo Oo",
    "Daw Cherry Lwin",
    "U Hla",
    "Daw Su Kyaw",
    "U Zaw Min",
    "Daw May Myint",
    "Moe Htut",
    "U Ei San",
    "Daw Htet Min",
    "U Pyae Kyaw",
    "Daw Swan Lwin",
    "U Hnin Kyaw",
    "Daw Nay Oo",
    "Cherry Zaw",
    "U Aung Lwin",
    "Daw Min Lwin",
    "U Su Naing",
    "Daw Phyo Zaw",
    "Aung Myint",
    "U Khant Lwin",
    "Daw May San",
    "U Htet Naing",
    "Daw Pyae Lwin",
    "Su Min",
    "U Nay Min",
    "Daw Yoon Oo",
    "U Moe Naing",
    "Daw Hnin Oo",
    "Yoon Kyaw",
    "U Phyo Kyaw",
    "Daw Htet Zaw",
    "U Cherry Lwin",
    "Daw Khant Htut",
    "U Hla Min",
    "Daw Su San",
    "Pyae Kyaw",
    "U Ei Lwin",
    "Daw Swan Oo",
    "U Aung San",
    "Daw Hnin San",
    "U Min San",
    "Daw May Naing",
    "Khant Myint",
    "U Nay Htwe",
    "Daw Phyo San",
    "U Zaw Lwin",
    "Daw Cherry San",
    "U Htet Myint",
    "Daw Su Oo",
    "Thura San",
    "U Moe Lwin",
    "Daw Hnin Lwin",
    "U Pyae Lwin",
    "Daw Aung",
    "U Hla Naing",
    "Daw Khant San",
    "U Ei Oo",
    "Daw Min Kyaw",
    "U Zaw Htwe",
    "Daw Su Min",
    "U May Naing",
    "Daw Yoon San",
    "U Htet Htwe",
    "Daw Ei Min",
    "U Aung Kyaw",
    "Daw Pyae Kyaw",
    "U Phyo Min",
    "Daw Swan San",
    "U Hnin San",
    "Daw Cherry Oo",
    "U Nay Oo",
    "Daw Aung Kyaw",
    "U Khant Kyaw",
    "Daw Htet Kyaw",
    "U Hla Kyaw",
    "Daw Su Htwe"
]
    return random.choice(samples)

def rand_amount(ranges= (25000, 30000, 40000, 50000, 100000)) -> int:
    a = random.choice(ranges)
    return a + random.choice([0, 500, 1000, 2500, 2000, 4000, 5000,])  # အနည်းငယ် variation

# -------------------- MENUS --------------------
def build_main_menu(bot_username: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💳 ဝင်ကြေးပေးသွင်းရန်", callback_data="pay")],
        [
            InlineKeyboardButton("📊 Balance", callback_data="balance"),
            InlineKeyboardButton("💵 ငွေသွင်း", callback_data="deposit"),
            InlineKeyboardButton("💰 ငွေထုတ်", callback_data="withdraw"),
        ],
        [
            InlineKeyboardButton("👥 Invite Link", callback_data="invite"),
            InlineKeyboardButton("🌳 My Referrals", callback_data="myrefs"),
        ],
        [
            InlineKeyboardButton("🎁 Airdrop", callback_data="airdrop_info"),
            InlineKeyboardButton("🎰 Spin Wheel", callback_data="spinwheel"),
            InlineKeyboardButton("🎲 Double or Nothing", callback_data="double"),
        ],
        [InlineKeyboardButton("📦 Blind Box", callback_data="blindbox")],
        [InlineKeyboardButton("⚙️ Payout Setup", callback_data="payout_setup")],
    ])

def build_blindbox_menu():
    prizes = "\n".join([f"- {p} ကျပ်" if p > 0 else "- ❌ ဗလာ" for p in BLIND_BOX_PRIZES])
    text = (
        f"📦 Blind Box\n\n"
        f"💵 ကြေး: {BLIND_BOX_PRICE} ကျပ်\n\n"
        f"🏆 ဆုများ:\n{prizes}\n\n"
        f"📌 တစ်နေ့ 3 ပုံး အများဆုံး"
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ ဝယ်မယ်", callback_data="blindbox_buy")],
        [InlineKeyboardButton("❌ မဝယ်ဘူး", callback_data="cancel_to_menu")]
    ])
    return text, kb

def build_double_keyboard(selected: Optional[int]):
    def label(x): return f"🟢 {x}" if selected == x else f"{x}"
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(label(5000), callback_data="double_amt_5000"),
         InlineKeyboardButton(label(10000), callback_data="double_amt_10000")],
        [InlineKeyboardButton("🎲 ဆော့မယ်", callback_data="double_play"),
         InlineKeyboardButton("🚫 မဆော့ဘူး", callback_data="cancel_to_menu")]
    ])

def build_deposit_menu() -> InlineKeyboardMarkup:
    rows = []
    if payment_accounts.get("wave"):
        rows.append([InlineKeyboardButton("🟡 Wave အကောင့်ကြည့်မယ်", callback_data="see_wave")])
    if payment_accounts.get("kpay"):
        rows.append([InlineKeyboardButton("🔵 KPay အကောင့်ကြည့်မယ်", callback_data="see_kpay")])
    rows.append([InlineKeyboardButton("📤 ငွေလွှဲ Screenshot ပို့မယ်", callback_data="deposit_send_ss")])
    rows.append([InlineKeyboardButton("⬅️ Back", callback_data="cancel_to_menu")])
    return InlineKeyboardMarkup(rows)

# -------------------- BOT MENU COMMANDS --------------------
async def set_menu(bot):
    await bot.set_my_commands([
        BotCommand("start", "Main Menu"),
        BotCommand("double", "Play Double Or Nothing"),
        BotCommand("airdrop", "Claim Airdrop by CODE"),
    ])


# ==================== USER HANDLERS ====================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    uid = user.id

    # Join-check
    if not await check_join(context.bot, uid):
        text = "⚠️ Bot သုံးရန် အောက်ပါ Channel များ Join လုပ်ပါ:\n\n"
        for ch in JOIN_CHANNELS:
            try:
                chat = await context.bot.get_chat(ch["id"])
                text += f"👉 <a href=\"{ch['link']}\">{chat.title}</a>\n"
            except:
                text += f"👉 <a href=\"{ch['link']}\">Join Here</a>\n"
        text += "\n✅ Join ပြီးရင် /start နိပ်ပါ"
        return await (update.message or update.callback_query.message).reply_text(text, parse_mode="HTML")

    ensure_user(uid)

    # ✅ Always save name & username
    users[uid]["name"] = get_name(user) or users[uid].get("name") or "Unknown"
    users[uid]["username"] = user.username or users[uid].get("username")
    save_data()

    # Referral catch
    if update.message and update.message.text and " " in update.message.text:
        try:
            ref_id = int(update.message.text.split(" ", 1)[1])
            if ref_id in users and ref_id != uid and users[uid].get("ref") is None:
                users[uid]["ref"] = ref_id
                referrals.setdefault(ref_id, [])
                if uid not in referrals[ref_id]:
                    referrals[ref_id].append(uid)
                try:
                    await context.bot.send_message(
                        ref_id, f"🎉 သင်ခေါ်သူ {get_name(user)} ဝင်လာပါပြီ!"
                    )
                except:
                    pass
                save_data()
        except:
            pass

    return await (update.message or update.callback_query.message).reply_text(
        "👋 ကြိုဆိုပါတယ်!\n\nလူတစ်ယောက် Paid ဖြစ်သွားတာနဲ့ 5000 ကျပ်ရ 💸",
        reply_markup=build_main_menu(context.bot.username)
    )

# /double
async def double_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await require_paid(update, context):  # <-- add this line
        return
    uid = update.effective_user.id
    ensure_user(uid)
    amt = users[uid].get("double_amount", 5000)
    await update.message.reply_text(
        "🎲 DOUBLE OR NOTHING\n\n"
        "Amount ရွေးပြီး \"ဆော့မယ်\" ကိုနှိပ်ပါ။",
        reply_markup=build_double_keyboard(amt)
    )


# Spin core
async def spinwheel_play(query, uid, context):
    if users[uid]["balance"] < SPIN_PRICE:
        return await query.edit_message_text(
            f"❌ Spin Wheel ကစားရန် {SPIN_PRICE} ကျပ် လိုအပ်",
            reply_markup=build_main_menu(context.bot.username)
        )

    # balance လျော့ + spin count တိုး
    users[uid]["balance"] -= SPIN_PRICE
    users[uid]["spin_count"] = users[uid].get("spin_count", 0) + 1

    # အနိုင်/အရှုံး logic
    force_win = users[uid]["spin_count"] in (1, 2, 3)
    force_lose = users[uid]["spin_count"] > 10
    if force_win:
        prize = random.choice([2000, 5000, 10000])
    elif force_lose:
        prize = 0
    else:
        # 👉 ဒီမှာ SPIN_RATES ကို အတိုင်း weighted random ရွေးမယ်
        prize = random.choices(SPIN_PRIZES, weights=SPIN_RATES, k=1)[0]

    # ထွက်တဲ့ symbol
    idx = SPIN_PRIZES.index(prize)
    symbol = WHEEL_EMOJIS[idx]

    # animation (လည်ပြီးနောက် သတ်မှတ်ထားတဲ့ symbol အပေါ်ရပ်အောင်)
    wheel = WHEEL_EMOJIS.copy()
    pointer = "⬆️"
    for i in range(10):
        show = " ".join(wheel)
        try:
            await query.edit_message_text(f"{show}\n\n   {pointer}")
        except Exception:
            pass
        await asyncio.sleep(0.2 if i < 7 else 0.4)
        wheel = wheel[1:] + wheel[:1]

    # နောက်ဆုံး frame => pointer ကို ပေါက်မယ့် symbol အပေါ်ရပ်အောင် လှန်
    final_wheel = WHEEL_EMOJIS.copy()
    while final_wheel[0] != symbol:
        final_wheel = final_wheel[1:] + final_wheel[:1]

    try:
        await query.edit_message_text(f"{' '.join(final_wheel)}\n\n   {pointer}")
    except Exception:
        pass
    await asyncio.sleep(0.4)

    # ရလဒ်
    if prize > 0:
        users[uid]["balance"] += prize
        result = f"🎉 သင် {symbol} ထွက်ပြီး {prize} ကျပ် ရရှိခဲ့သည်!"
        if prize >= SPIN_BIGWIN_THRESHOLD:
            m = (users[uid].get("payout_method") or "-").upper()
            pay_name = users[uid].get("payout_name") or "-"
            masked = mask_phone(users[uid].get("payout_phone"))
            text = (
                "🏆 BIG WIN SPIN WHEEL\n\n"
                f"{mask_last_name(users[uid]['name'])} သည် {symbol} ထွက်ပြီး {prize} ကျပ် အနိုင်ရခဲ့သည်!\n\n"
                f"🆔 Telegram ID: {uid}\n"
                f"👤 {m} Name : {mask_last_name(pay_name)}\n"
                f"📱 {m} Phone : {masked}"
            )
            await send_to_channel(
                context.bot,
                text,
                reply_markup=InlineKeyboardMarkup(
                    [[InlineKeyboardButton("လူခေါ်ပြီးငွေရှာကြမယ် 💲", url=f"https://t.me/{context.bot.username}")]]
                )
            )
    else:
        result = f"😢 {symbol} (ဗလာ) ထွက်"

    save_data()
    return await query.edit_message_text(
        f"{result}\n\n"
        "📋 WIN PRICES:\n"
        f"{SPIN_LEGEND_TEXT}\n\n"
        f"💰 Balance = {users[uid]['balance']}",
        reply_markup=build_main_menu(context.bot.username)
    )

# Button handler
# Global flag
MAINTENANCE_MODE = False

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global MAINTENANCE_MODE
    query = update.callback_query
    uid = update.effective_user.id
    await query.answer()

    # ✅ Maintenance check သည် function အတွင်းမှာ 4 space နဲ့သာ indent လုပ်ရမယ်
    if MAINTENANCE_MODE:
        return await query.edit_message_text(
            "⏸ Bot under maintenance. Bot ကိုပြန်လည်ပြင်ဆင်နေပါသဖြင့်ယာယီရပ်ထားပါသည် လူကြီးမင်းတို့၏ Data များမပျောက်ဆုံးပါ 🙏"
        )

    data = query.data
    # ... ကျန်တဲ့ logic

    # ... normally handle buttons here
    if data == "pay":
        # Paid ဖြစ်ပြီးသား user ဆိုရင်
        if users[uid].get("paid"):
            return await query.edit_message_text(
                "✅ သင်သည် ဝင်ကြေးပေးပြီးသားဖြစ်ပါသည်",
                reply_markup=build_main_menu(context.bot.username)
            )

        # မပေးသေးရင် wave/kpay အကောင့်ပြမယ်
        wave_acc = payment_accounts.get("wave") or "မတင်ရသေး"
        kpay_acc = payment_accounts.get("kpay") or "မတင်ရသေး"
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🟡 Wave", callback_data="pay_wave")],
            [InlineKeyboardButton("🔵 KPay", callback_data="pay_kpay")],
            [InlineKeyboardButton("⬅️ Back", callback_data="cancel_to_menu")]
        ])
        return await query.edit_message_text(
            f"💳 ဝင်ကြေး {ENTRY_FEE} ကျပ်\n\n"
            f"🟡 Wave : {wave_acc}\n"
            f"🔵 KPay : {kpay_acc}\n\n"
            "ရွေးချယ်ပါ",
            reply_markup=kb
        )

    if data in ("pay_wave", "pay_kpay"):
        if users[uid].get("paid"):
            return await query.edit_message_text(
                "✅ သင်သည် ဝင်ကြေးပေးပြီးသားဖြစ်ပါသည်",
                reply_markup=build_main_menu(context.bot.username)
            )

        method = "Wave" if data == "pay_wave" else "KPay"
        context.user_data["awaiting"] = "entry_screenshot"
        context.user_data["pay_method"] = method
        return await query.edit_message_text(
            f"📥 {method} ဖြင့် ဝင်ကြေး {ENTRY_FEE} ကျပ် လွှဲပြီး Screenshot ပေးပို့ပါ\n\n"
            "⏳ Admin စစ်ဆေးပြီး 24 နာရီအတွင်း အတည်ပြုမည်",
            reply_markup=build_main_menu(context.bot.username)
        )

    # ...ကျန်တဲ့ data check တွေ

    # ===== Balance Button =====
    if data == "balance":
        bal = users[uid].get("balance", 0)
        status = "✅ Paid" if users[uid].get("paid") else "❌ Not Paid"
        return await query.edit_message_text(
            f"💰 Current Balance: {bal} ကျပ်\n{status}",
            reply_markup=build_main_menu(context.bot.username)
        )

    # ... ကျန်တဲ့ spin / double / etc handler logic

    # banned check
    if users.get(uid, {}).get("banned"):
        return await query.edit_message_text(
            "🚫 သင့်အကောင့်ကို Ban လုပ်ထားပါသည်\n\n"
            "❌ Bot ရဲ့ menu ကို အသုံးပြုခွင့်မရှိပါ",
            reply_markup=None
        )

    data = query.data

    # ======== ENTRY FEE GATE (TOP-LEVEL) ========
    ALLOW_FREE = {
        "pay","pay_wave","pay_kpay","deposit","see_wave","see_kpay","deposit_send_ss",
        "balance","invite","myrefs","airdrop_info","cancel_to_menu"
    }
    if data not in ALLOW_FREE and not users[uid].get("paid"):
        return await query.edit_message_text(
            "⚠️ ဝင်ကြေးမပေးသေးပါ ❌\n\n💳 အရင်ဝင်ကြေးပေးသွင်းပြီးမှ အသုံးပြုနိုင်မည်",
            reply_markup=build_main_menu(context.bot.username)
        )
    # ============================================

    # (ပြီးမှ အောက်က branch တွေ ဆက်မိုက်ပါ)
    # Spin Wheel
    if data == "spinwheel":
        return await query.edit_message_text(
            f"🎰 Spin Wheel ကစားရန် {SPIN_PRICE} ကျပ် လိုအပ်ပါသည်\n\n"
            "📋 WIN PRICES:\n"
            f"{SPIN_LEGEND_TEXT}\n\n"
            "❗ ကစားမယ်ဆိုရင် အဆင်သင့်လျှင် \"Start Spin\" ကိုနှိပ်ပါ။",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("▶️ Start Spin", callback_data="spinwheel_play")],
                [InlineKeyboardButton("⬅️ Back", callback_data="cancel_to_menu")]
            ])
        )
    if data == "spinwheel_play":
        await spinwheel_play(query, uid, context)
        return
    # -------------------------
    # အောက်မှာ သင့် Bot ရဲ့ original deposit / balance / paid check gate တွေ
    # -------------------------
    ALLOW_FREE = {
        "pay","pay_wave","pay_kpay","deposit","see_wave","see_kpay","deposit_send_ss",
        "balance","invite","myrefs","airdrop_info"
    }
    if data not in ALLOW_FREE:
        if not users[uid].get("paid"):
            return await query.edit_message_text(
                "⚠️ ဝင်ကြေးမပေးသေးပါ ❌\n\n"
                "💳 အရင်ဝင်ကြေးပေးသွင်းပြီးမှ အသုံးပြုနိုင်မယ်",
                reply_markup=build_main_menu(context.bot.username)
            )

    # Deposit hub
    if data == "deposit":
        parts = []
        if payment_accounts.get("wave"): parts.append(f"🟡 Wave: {payment_accounts['wave']}")
        if payment_accounts.get("kpay"): parts.append(f"🔵 KPay: {payment_accounts['kpay']}")
        acc_text = "\n".join(parts) if parts else "⚠️ Owner က Wave/KPay မသတ်မှတ်ရသေးပါ"
        text = (
            "📥 ငွေသွင်းရန် အကောင့်များ:\n\n"
            f"{acc_text}\n\n"
            "✅ လွှဲပြီး Screenshot ပို့ရန် \"📤 ငွေလွှဲ Screenshot ပို့မယ်\" ကိုနှိပ်ပါ"
        )
        return await query.edit_message_text(text, reply_markup=build_deposit_menu())

    # Blind Box info
    if data == "blindbox":
        text, kb = build_blindbox_menu()
        return await query.edit_message_text(text, reply_markup=kb)

    if data == "blindbox_buy":
        today = datetime.now().date()
        last_date = users[uid].get("last_blindbox_date")
        if not last_date or datetime.fromisoformat(last_date).date() != today:
            users[uid]["blindbox_count"] = 0
            users[uid]["last_blindbox_date"] = today.isoformat()
        if users[uid]["blindbox_count"] >= 3:
            return await query.edit_message_text("⚠️ တစ်နေ့ 3 ပုံးကန့်သတ်", reply_markup=build_main_menu(context.bot.username))
        if users[uid]["balance"] < BLIND_BOX_PRICE:
            return await query.edit_message_text(f"❌ Blind Box {BLIND_BOX_PRICE} ကျပ် လိုအပ်", reply_markup=build_main_menu(context.bot.username))

        users[uid]["balance"] -= BLIND_BOX_PRICE
        users[uid]["blindbox_count"] += 1
        users[uid]["last_blindbox_date"] = today.isoformat()
        prize = random.choices(BLIND_BOX_PRIZES, weights=BLIND_BOX_RATES, k=1)[0]

        if prize > 0:
            users[uid]["balance"] += prize
            result = f"🎉 Blind Box → +{prize}"
            if prize >= 20000:
                m = (users[uid].get("payout_method") or "-").upper()
                pay_name = users[uid].get("payout_name") or "-"
                masked = mask_phone(users[uid].get("payout_phone"))
                text = (
                    "🏆 BIG WIN BLIND BOX\n\n"
                    f"{mask_last_name(users[uid]['name'])} သည် {prize} ကျပ် အနိုင်ရရှိခဲ့သည်!\n\n"
                    f"🆔 Telegram ID: {uid}\n"
                    f"👤 {m} Name : {mask_last_name(pay_name)}\n"
                    f"📱 {m} Phone : {masked}"
                )
                await send_to_channel(
                    context.bot, text,
                    reply_markup=InlineKeyboardMarkup(
                        [[InlineKeyboardButton("လူခေါ်ပြီးငွေရှာကြမယ် 💲", url=f"https://t.me/{context.bot.username}")]]
                    )
                )
        else:
            result = "😢 ဗလာထွက်"

        save_data()
        return await query.edit_message_text(
            f"{result}\n\n💰 Balance = {users[uid]['balance']}\n📦 ဒီနေ့ ဝယ်ပြီး = {users[uid]['blindbox_count']}/3",
            reply_markup=build_main_menu(context.bot.username)
        )

    # Invite
    if data == "invite":
        link = f"https://t.me/{context.bot.username}?start={uid}"
        return await query.edit_message_text(f"👥 Invite Link:\n{link}", reply_markup=build_main_menu(context.bot.username))

    # My referrals
    if data == "myrefs":
        my_refs = referrals.get(uid, [])
        paid = sum(1 for r in my_refs if users.get(r, {}).get("paid"))
        text = f"🌳 ခေါ်ထားသူစုစုပေါင်း: {len(my_refs)} | Paid: {paid}"
        return await query.edit_message_text(text, reply_markup=build_main_menu(context.bot.username))

    # Airdrop info
    if data == "airdrop_info":
        return await query.edit_message_text("🎁 /airdrop CODE စာရိုက်ပြီး claim လုပ်ပါ", reply_markup=build_main_menu(context.bot.username))

    # Withdraw
    if data == "withdraw":
        if users[uid]["balance"] < MIN_WITHDRAW:
            return await query.edit_message_text(f"❌ အနည်းဆုံး {MIN_WITHDRAW} ကျပ် လိုအပ်", reply_markup=build_main_menu(context.bot.username))
        if not users[uid].get("payout_method") or not users[uid].get("payout_phone"):
            kb = InlineKeyboardMarkup([
                [InlineKeyboardButton("⚙️ Payout Setup", callback_data="payout_setup")],
                [InlineKeyboardButton("⬅️ Back", callback_data="cancel_to_menu")]
            ])
            return await query.edit_message_text("⚠️ Withdraw မလုပ်ခင် Payout ကို Setup လုပ်ပါ", reply_markup=kb)

        pending_withdraws[uid] = users[uid]["balance"]
        save_data()
        m = (users[uid]["payout_method"] or "-").upper()
        await context.bot.send_message(
            OWNER_ID,
            f"💸 Withdraw Request\n\n"
            f"User: {users[uid]['name']} ({uid})\n"
            f"Amount: {users[uid]['balance']}\n"
            f"{m} Name: {users[uid].get('payout_name')}\n"
            f"{m} Phone: {users[uid].get('payout_phone')}\n\n"
            f"/approve {uid}\n/reject {uid}"
        )
        return await query.edit_message_text("✅ Withdraw request ကို Owner ဆီသို့ ပို့ပြီးပါပြီ", reply_markup=build_main_menu(context.bot.username))

    # Payout setup
    if data == "payout_setup":
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("Wave", callback_data="payout_method_wave"),
             InlineKeyboardButton("KPay", callback_data="payout_method_kpay")],
            [InlineKeyboardButton("⬅️ Back", callback_data="cancel_to_menu")]
        ])
        return await query.edit_message_text("💳 Payout Method ရွေးပါ", reply_markup=kb)

    if data.startswith("payout_method_"):
        method = "wave" if data.endswith("wave") else "kpay"
        users[uid]["payout_method"] = method
        save_data()
        context.user_data["awaiting"] = "payout_name"
        return await query.edit_message_text(f"✅ Method = {method.upper()}\n\n👤 အမည် (text) ပေးပါ")

    # Double UI
    if data == "double":
        amt = users[uid].get("double_amount", 5000)
        return await query.edit_message_text(
            "🎲 DOUBLE OR NOTHING\n\nAmount ရွေးပြီး \"ဆော့မယ်\" ကိုနှိပ်ပါ။",
            reply_markup=build_double_keyboard(amt)
        )

    if data.startswith("double_amt_"):
        amt = int(data.split("_")[-1])
        users[uid]["double_amount"] = amt
        save_data()
        try:
            await query.edit_message_text(
                f"🎲 DOUBLE OR NOTHING\nရွေးထားသော Amount = {amt}",
                reply_markup=build_double_keyboard(amt)
            )
        except Exception:
            await query.message.edit_reply_markup(build_double_keyboard(amt))
        return

    if data == "double_play":
        amt = users[uid].get("double_amount", 0)
        if amt <= 0:
            return await query.edit_message_text("❌ Amount မရွေးရသေးပါ", reply_markup=build_double_keyboard(amt))
        if users[uid]["balance"] < amt:
            return await query.edit_message_text("❌ Balance မလုံလောက်", reply_markup=build_double_keyboard(amt))
        roll = random.randint(1, 100)
        if roll <= WIN_RATE:
            users[uid]["balance"] += amt
            result = f"🎉 WIN +{amt}"
            # announce
            m = (users[uid].get("payout_method") or "-").upper()
            masked = mask_phone(users[uid].get("payout_phone"))
            text = (
                "🏆 DOUBLE OR NOTHING\n\n"
                f"{mask_last_name(users[uid]['name'])} သည် {amt} ကိုအနိုင်ရရှိခဲ့ပါသည်\n\n"
                f"🆔 Telegram ID: {uid}\n"
                f"👤 {m} နာမည် : {mask_last_name(users[uid].get('payout_name') or '-')}\n"
                f"📱 {m} နံပါတ် : {masked}"
            )
            await send_to_channel(
                context.bot, text,
                reply_markup=InlineKeyboardMarkup(
                    [[InlineKeyboardButton("လူခေါ်ပြီးငွေရှာကြမယ် 💲", url=f"https://t.me/{context.bot.username}")]]
                )
            )
        else:
            users[uid]["balance"] -= amt
            result = f"❌ LOST -{amt}"
        save_data()
        return await query.edit_message_text(f"{result}\n\n💰 Balance = {users[uid]['balance']}", reply_markup=build_main_menu(context.bot.username))

    if data == "cancel_to_menu":
        return await query.edit_message_text("↩️ Main menu", reply_markup=build_main_menu(context.bot.username))

# Spin core
async def spinwheel_play(query, uid, context):
    if users[uid]["balance"] < SPIN_PRICE:
        return await query.edit_message_text(
            f"❌ Spin Wheel ကစားရန် {SPIN_PRICE} ကျပ် လိုအပ်",
            reply_markup=build_main_menu(context.bot.username)
        )

    # balance လျော့ + spin count တိုး
    users[uid]["balance"] -= SPIN_PRICE
    users[uid]["spin_count"] = users[uid].get("spin_count", 0) + 1

    # အနိုင်/အရှုံး logic (SPIN_RATES အတိုင်းပဲ သုံးမယ်)
    prize = random.choices(SPIN_PRIZES, weights=SPIN_RATES, k=1)[0]

    # ထွက်တဲ့ symbol
    idx = SPIN_PRIZES.index(prize)
    symbol = WHEEL_EMOJIS[idx]

    # animation …
    # (အောက်က animation/result က code မပြောင်းဘဲ အပြန်တင်သုံးပါ)

    # animation (လည်ပြီးနောက် သတ်မှတ်ထားတဲ့ symbol အပေါ်ရပ်အောင်)
    wheel = WHEEL_EMOJIS.copy()
    pointer = "⬆️"
    for i in range(10):
        show = " ".join(wheel)
        try:
            await query.edit_message_text(f"{show}\n\n   {pointer}")
        except Exception:
            pass
        await asyncio.sleep(0.2 if i < 7 else 0.4)
        wheel = wheel[1:] + wheel[:1]

    # နောက်ဆုံး frame => pointer ကို ပေါက်မယ့် symbol အပေါ်ရပ်အောင် လှန်
    final_wheel = WHEEL_EMOJIS.copy()
    while final_wheel[0] != symbol:
        final_wheel = final_wheel[1:] + final_wheel[:1]

    try:
        await query.edit_message_text(f"{' '.join(final_wheel)}\n\n   {pointer}")
    except Exception:
        pass
    await asyncio.sleep(0.4)

    # ရလဒ်
    if prize > 0:
        users[uid]["balance"] += prize
        result = f"🎉 သင် {symbol} ထွက်ပြီး {prize} ကျပ် ရရှိခဲ့သည်!"
        if prize >= SPIN_BIGWIN_THRESHOLD:
            m = (users[uid].get("payout_method") or "-").upper()
            pay_name = users[uid].get("payout_name") or "-"
            masked = mask_phone(users[uid].get("payout_phone"))
            text = (
                "🏆 BIG WIN SPIN WHEEL\n\n"
                f"{mask_last_name(users[uid]['name'])} သည် {symbol} ထွက်ပြီး {prize} ကျပ် အနိုင်ရခဲ့သည်!\n\n"
                f"🆔 Telegram ID: {uid}\n"
                f"👤 {m} Name : {mask_last_name(pay_name)}\n"
                f"📱 {m} Phone : {masked}"
            )
            await send_to_channel(
                context.bot,
                text,
                reply_markup=InlineKeyboardMarkup(
                    [[InlineKeyboardButton("လူခေါ်ပြီးငွေရှာကြမယ် 💲", url=f"https://t.me/{context.bot.username}")]]
                )
            )
    else:
        result = f"😢 {symbol} (ဗလာ) ထွက်"

    save_data()
    return await query.edit_message_text(
        f"{result}\n\n"
        "📋 WIN PRICES:\n"
        f"{SPIN_LEGEND_TEXT}\n\n"
        f"💰 Balance = {users[uid]['balance']}",
        reply_markup=build_main_menu(context.bot.username)
    )

# Text router (payout info fields)
async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.effective_user.id
    ensure_user(uid)

    # banned check
    if users.get(uid, {}).get("banned"):
        return await update.message.reply_text(
            "🚫 သင့်အကောင့်ကို Ban လုပ်ထားပါသည်\n\n"
            "❌ Bot ကိုအသုံးပြုခွင့်မရှိပါ"
        )

    awaiting = context.user_data.get("awaiting")

    if awaiting == "payout_name":
        name = (update.message.text or "").strip()
        if not name:
            return await update.message.reply_text("❌ အမည်မမှန် — ထပ်ထည့်ပါ")
        users[uid]["payout_name"] = name
        context.user_data["awaiting"] = "payout_phone"
        save_data()
        return await update.message.reply_text("📱 ဖုန်းနံပါတ် (09… ) ထည့်ပါ")

    if awaiting == "payout_phone":
        phone = re.sub(r"\D", "", (update.message.text or ""))
        if not re.fullmatch(r"09\d{7,9}", phone):
            return await update.message.reply_text("❌ ဖုန်းနံပါတ် မမှန် — 09 နဲ့စပြီး ဂဏန်းသာ ထည့်ပါ")
        users[uid]["payout_phone"] = phone
        context.user_data["awaiting"] = None
        save_data()
        return await update.message.reply_text("✅ Payout Info သိမ်းပြီး", reply_markup=build_main_menu(context.bot.username))


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    uid = user.id

    # Join-check
    if not await check_join(context.bot, uid):
        text = "⚠️ Bot သုံးရန် အောက်ပါ Channel များ Join လုပ်ပါ:\n\n"
        for ch in JOIN_CHANNELS:
            try:
                chat = await context.bot.get_chat(ch["id"])
                text += f"👉 <a href=\"{ch['link']}\">{chat.title}</a>\n"
            except:
                text += f"👉 <a href=\"{ch['link']}\">Join Here</a>\n"
        text += "\n✅ Join ပြီးရင် /start နိပ်ပါ"
        return await (update.message or update.callback_query.message).reply_text(
            text, parse_mode="HTML"
        )

    ensure_user(uid)

    # Name မရှိသေးရင် သိမ်း, Username ကို အမြဲ update
    if not users[uid].get("name"):
        users[uid]["name"] = get_name(user) or "Unknown"

    users[uid]["username"] = user.username or "NoUsername"
    save_data()

    # Referral catch (t.me/BOT?start=<ref>)
    if update.message and update.message.text and " " in update.message.text:
        try:
            ref_id = int(update.message.text.split(" ", 1)[1])
            if ref_id in users and ref_id != uid and users[uid].get("ref") is None:
                users[uid]["ref"] = ref_id
                referrals.setdefault(ref_id, [])
                if uid not in referrals[ref_id]:
                    referrals[ref_id].append(uid)
                try:
                    await context.bot.send_message(
                        ref_id, f"🎉 သင်ခေါ်သူ {get_name(user)} ဝင်လာပါပြီ!"
                    )
                except:
                    pass
                save_data()
        except:
            pass

    return await (update.message or update.callback_query.message).reply_text(
        "👋 ကြိုဆိုပါတယ်!\n\nလူတစ်ယောက် Paid ဖြစ်သွားတာနဲ့ 5000 ကျပ်ရ 💸",
        reply_markup=build_main_menu(context.bot.username)
    )
    
# Photo router (deposit/entry screenshots)
async def photo_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    ensure_user(uid)

    # banned check
    if users.get(uid, {}).get("banned"):
        return await update.message.reply_text(
            "🚫 သင့်အကောင့်ကို Ban လုပ်ထားပါသည်\n\n"
            "❌ Bot ကိုအသုံးပြုခွင့်မရှိပါ"
        )

    # Entry fee screenshot
    if context.user_data.get("awaiting") == "entry_screenshot" and update.message.photo:
        file_id = update.message.photo[-1].file_id
        method = context.user_data.get("pay_method")
        await context.bot.send_photo(
            chat_id=OWNER_ID,
            photo=file_id,
            caption=(
                f"💳 Entry Fee Screenshot\n\n"
                f"User: {users[uid]['name']} ({uid})\n"
                f"Method: {method}\n"
                f"Amount: {ENTRY_FEE}\n\n"
                f"/approve_entry {uid}\n/reject {uid}"
            )
        )
        context.user_data["awaiting"] = None
        return await update.message.reply_text("✅ Screenshot လက်ခံပြီးပါပြီ\n⏳ Admin စစ်ဆေးမည်")

    # Deposit screenshot to owner
    if context.user_data.get("awaiting") == "deposit_screenshot" and update.message.photo:
        try:
            await update.message.forward(OWNER_ID)
            await context.bot.send_message(
                OWNER_ID,
                f"💵 Deposit Request (screenshot)\nUser: {users[uid].get('name','-')} ({uid})\n"
                f"/giveusermoney {uid} <amount>"
            )
            context.user_data["awaiting"] = None
            await update.message.reply_text("✅ Admin ဆီသို့ ပို့ပြီးပါပြီ — စစ်ဆေးပြီးတင်ပေးမည်")
        except Exception as e:
            await update.message.reply_text(f"❌ Error: {e}")


# ==================== OWNER COMMANDS ====================

async def owner_guard(update: Update):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text("❌ Owner သာသုံးနိုင်သည်")
        return False
    return True

async def approve_entry(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # ✅ ကမော်မကွက် Owner စစ်
    if not await owner_guard(update): 
        return

    # ✅ Argument မထည့်ရင် usage ပြ
    if not context.args:
        return await update.message.reply_text("❌ Usage: /approve_entry USER_ID")

    # ✅ USER_ID စမ်းစစ်
    try:
        uid = int(context.args[0])
    except:
        return await update.message.reply_text("❌ USER_ID not valid")

    # ✅ User ရှိမရှိ စစ်
    if uid not in users:
        return await update.message.reply_text("❌ User not found")

    # ✅ User ကို Paid ပြောင်း
    users[uid]["paid"] = True
    save_data()

    # ✅ Referral reward (referrer bonus)
    ref_id = users[uid].get("ref")
    if ref_id and ref_id in users:
        users[ref_id]["balance"] = users[ref_id].get("balance", 0) + 5000
        save_data()
        try:
            await context.bot.send_message(
                ref_id,
                f"💸 သငင်ခေါ်ထားသူ {users[uid].get('name','User')} Paid ဖြစ်သွားသောကြောင့် "
                f"သင် 5000 ကျပ်ရရှိခဲ့ပါသည်!\n\n"
                f"💰 လက်ကျန်: {users[ref_id]['balance']}"
            )
        except Exception as e:
            print(f"❌ Error sending referral bonus: {e}")

    # ✅ Admin ကို confirm message
    await update.message.reply_text(f"✅ User {uid} ကို Paid အောင် အတည်ပြုပြီးပါပြီ!")

    # ✅ Paid ဖြစ်သွားသူကိုလည်း အသိပို့
    try:
        await context.bot.send_message(
            uid,
            "✅ သင့်ဝင်ကြေးကို အတည်ပြုပြီးပါပြီ!\n\n"
            "🎉 Bot ရဲ့ အားလုံးသော Menu များကို အသုံးပြုနိုင်ပါသည်"
        )
    except Exception as e:
        print(f"❌ Error notifying paid user {uid}: {e}")

# Step 1: /loaddata ခေါ်
async def loaddata_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): 
        return
    await update.message.reply_text("📂 data.json ဖိုင်ကို ယခု chat ထဲ upload ပေးပါ")

# Step 2: document handler
async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update):
        return
    doc = update.message.document
    if not doc.file_name.endswith("data.json"):
        return await update.message.reply_text("❌ data.json ဖိုင်ပဲ လိုအပ်ပါတယ်")
    
    file = await doc.get_file()
    await file.download_to_drive("data.json")

    try:
        with open("data.json", "r", encoding="utf-8") as f:
            data = json.load(f)
        global users, airdrops_codes
        users = data.get("users", {})
        airdrops_codes = data.get("airdrops_codes", {})
        await update.message.reply_text("✅ Data.json ကို reload လုပ်ပြီးပါပြီ")
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}")

async def approve(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    if not context.args:
        return await update.message.reply_text("Usage: /approve USERID")
    uid = int(context.args[0])
    if uid not in pending_withdraws:
        return await update.message.reply_text("❌ Pending withdraw မရှိပါ")

    amount = pending_withdraws.pop(uid)
    users[uid]["balance"] = 0
    save_data()

    m = (users[uid]["payout_method"] or "-").upper()
    pay_name = users[uid].get("payout_name") or "-"
    masked = mask_phone(users[uid].get("payout_phone"))

    try:
        await context.bot.send_message(uid, f"✅ Withdraw {amount} ကျပ် အောင်မြင်ပါသည်!")
    except:
        pass

    text = (
        "💸 WITHDRAW SUCCESS\n\n"
        f"{mask_last_name(users[uid]['name'])} သည် {amount} ကျပ် ထုတ်ယူပြီးပါပြီ!\n\n"
        f"🆔 Telegram ID: {uid}\n"
        f"👤 {m} Name : {mask_last_name(pay_name)}\n"
        f"📱 {m} Phone : {masked}"
    )
    await send_to_channel(
        context.bot, text,
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("လူခေါ်ပြီးငွေရှာကြမယ် 💲", url=f"https://t.me/{context.bot.username}")]]
        )
    )
    return await update.message.reply_text(f"✅ Approved & Posted Withdraw for {uid}")

async def reject(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    try:
        uid = int(context.args[0])
        if uid in pending_withdraws:
            amt = pending_withdraws.pop(uid)
            save_data()
            await context.bot.send_message(uid, f"❌ Withdraw {amt} ငြင်းပယ်ခံရပါသည်")
            await update.message.reply_text(f"Rejected {uid} {amt}")
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")

async def done(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    await update.message.reply_text("✅ Done")

async def ban(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        return
    if not context.args:
        return await update.message.reply_text("Usage: /ban user_id")
    uid = int(context.args[0])
    if uid in users:
        users[uid]["banned"] = True
        save_data()
        await update.message.reply_text(f"🚫 Banned {users[uid]['name']}")
        await context.bot.send_message(uid, "🚫 သင့်အကောင့်ကို Owner က Ban လိုက်ပါပြီ။")

async def unban(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        return
    if not context.args:
        return await update.message.reply_text("Usage: /unban user_id")
    uid = int(context.args[0])
    if uid in users:
        users[uid]["banned"] = False
        save_data()
        await update.message.reply_text(f"♻️ Unbanned {users[uid]['name']}")
        await context.bot.send_message(uid, "✅ သင့်အကောင့်ကို Unban လုပ်လိုက်ပါပြီ။")

async def allusers(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): 
        return
    if not users:
        return await update.message.reply_text("❌ User မရှိသေးပါ")

    text = "👥 All Users:\n\n"
    for uid, u in list(users.items())[:200]:
        uname = f"@{u.get('username')}" if u.get("username") else "-"

        # ✅ Name fallback + DB update
        name = u.get("name")
        if not name or name == "-":
            try:
                tg_user = await context.bot.get_chat(uid)
                name = get_name(tg_user)
                users[uid]["name"] = name   # update DB
                save_data()
            except:
                name = "Unknown"

        status = "✅ Paid" if u.get("paid") else "❌ Not Paid"
        text += f"🆔 {uid} | {uname}\n"
        text += f"👤 {name}\n"
        text += f"{status} | 💰 {u.get('balance',0)} ကျပ်\n\n"

    await update.message.reply_text(text[:4000])

async def set_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global channel_photo_id
    if update.effective_user.id != OWNER_ID:
        return
    if not update.message.photo:
        return await update.message.reply_text("❌ ပုံတစ်ပုံပို့ပါ")
    channel_photo_id = update.message.photo[-1].file_id
    save_data()
    await update.message.reply_text("✅ Channel post အတွက် default ပုံသတ်မှတ်ပြီးပါပြီ။")
    
async def checkbalance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    uid = int(context.args[0])
    bal = users.get(uid, {}).get("balance", 0)
    await update.message.reply_text(f"💰 User {uid} Balance = {bal}")

async def giveusermoney(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    uid = int(context.args[0]); amt = int(context.args[1])
    ensure_user(uid)
    users[uid]["balance"] += amt
    save_data()
    await update.message.reply_text(f"✅ Added {amt} to {uid} (bal={users[uid]['balance']})")
    try:
        await context.bot.send_message(uid, f"💰 Admin ထံမှ {amt} ထပ်မံထည့်ပေးပါသည်")
    except:
        pass

async def setwave(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    num = " ".join(context.args)
    payment_accounts["wave"] = num
    save_data()
    await update.message.reply_text(f"✅ Wave Pay set = {num}")

async def setkpay(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    num = " ".join(context.args)
    payment_accounts["kpay"] = num
    save_data()
    await update.message.reply_text(f"✅ KPay set = {num}")

async def setphoto(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    if not update.message.photo:
        return await update.message.reply_text("Send a photo with /setphoto")
    file = update.message.photo[-1].file_id
    globals()["channel_photo_id"] = file
    save_data()
    await update.message.reply_text("✅ Channel header photo saved")

async def sendtousers(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update):
        return
    if not context.args:
        return await update.message.reply_text("Usage: /sendtousers <user_id | all> <message>")

    # ပထမ argument က user_id (သို့) "all"
    target = context.args[0]
    msg = " ".join(context.args[1:]) if len(context.args) > 1 else None
    if not msg:
        return await update.message.reply_text("❌ Message မရှိပါ")

    if target.lower() == "all":
        sent, failed = 0, 0
        for uid, u in users.items():
            try:
                await context.bot.send_message(uid, f" {msg}")
                sent += 1
            except:
                failed += 1
        return await update.message.reply_text(f"✅ Broadcast Done!\nSent = {sent}, Failed = {failed}")
    else:
        try:
            uid = int(target)
        except:
            return await update.message.reply_text("❌ Invalid user_id")
        try:
            await context.bot.send_message(uid, f"{msg}")
            return await update.message.reply_text("✅ Sent")
        except Exception as e:
            return await update.message.reply_text(f"❌ Error sending to {uid}: {e}")

async def getdata(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    if not os.path.exists(DATA_FILE):
        return await update.message.reply_text("❌ data.json မရှိပါ")
    try:
        await update.message.reply_document(document=open(DATA_FILE, "rb"))
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")

async def setwinrate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    global WIN_RATE
    WIN_RATE = max(0, min(100, int(context.args[0])))
    save_data()
    await update.message.reply_text(f"✅ Double WIN_RATE = {WIN_RATE}%")

async def getwinrate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"🎲 Current WIN_RATE = {WIN_RATE}%")

async def tree(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    uid = int(context.args[0])
    if uid not in referrals:
        return await update.message.reply_text("No referrals")
    txt = f"🌳 Referrals of {uid}:\n"
    for rid in referrals[uid]:
        txt += f"- {rid} ({users.get(rid,{}).get('name','')})\n"
    await update.message.reply_text(txt[:4000])

async def setspinrate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    global SPIN_RATES
    vals = list(map(int, " ".join(context.args).split(",")))
    if len(vals) == len(SPIN_RATES) and sum(vals) > 0:
        SPIN_RATES = vals
        save_data()
        await update.message.reply_text("✅ Spin rates updated")
    else:
        await update.message.reply_text("❌ Invalid rates")

async def setblindboxrate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    global BLIND_BOX_RATES
    vals = list(map(int, " ".join(context.args).split(",")))
    if len(vals) == len(BLIND_BOX_RATES) and sum(vals) > 0:
        BLIND_BOX_RATES = vals
        save_data()
        await update.message.reply_text("✅ Blind Box rates updated")
    else:
        await update.message.reply_text("❌ Invalid rates")

async def generateairdropcode(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): 
        return

    if len(context.args) < 3:
        return await update.message.reply_text("Usage: /generateairdropcode <custom_code> <amount> <user_limit>")

    custom_code = context.args[0].upper().strip()
    try:
        amt = int(context.args[1])
        user_limit = int(context.args[2])
    except ValueError:
        return await update.message.reply_text("❌ amount နဲ့ user_limit က integer ဖြစ်ရမယ်")

    # code exists check (optional)
    if custom_code in airdrops_codes:
        return await update.message.reply_text("❌ Code นี้ရှိပြီးသားပါ — သာမန်မထပ်ပါနဲ့")

    airdrops_codes[custom_code] = {
        "amount": amt,
        "limit": user_limit,
        "used": 0
    }
    save_data()

    await update.message.reply_text(
        f"✅ Airdrop code ဖန်တီးပြီး!\n\n"
        f"🔑 Code: {custom_code}\n"
        f"💰 Amount: {amt}\n"
        f"👥 User Limit: {user_limit}"
    )

# Users တွေ claim လုပ်ထားတဲ့ codes ကို သိမ်းဖို့
user_claimed = {}

async def airdrop_claim(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await require_paid(update, context):   # 👈 ဝင်ကြေးမပေးရင် return
        return

    uid = update.effective_user.id
    ensure_user(uid)
    if not context.args:
        return await update.message.reply_text("❌ Usage: /airdrop CODE")

    code = context.args[0].upper().strip()
    if code not in airdrops_codes:
        return await update.message.reply_text("❌ Invalid or Used code")

    data = airdrops_codes[code]
    if data["used"] >= data["limit"]:
        return await update.message.reply_text("❌ Code is already fully used")

    # success
    users[uid]["balance"] += data["amount"]
    data["used"] += 1
    save_data()

    await update.message.reply_text(f"🎁 Airdrop Claim Success +{data['amount']}")

    # User claimed ထဲသိမ်း
    if uid not in user_claimed:
        user_claimed[uid] = []
    user_claimed[uid].append(code)

    save_data()

    return await update.message.reply_text(
        f"🎁 Airdrop Claim Success!\n"
        f"💰 You received +{data['amount']}\n"
        f"💵 Balance: {users[uid]['balance']}"
    )

# -------- Fake Posts + Fake Name Pools --------
async def setfakewithdraw(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    if len(context.args) < 5:
        return await update.message.reply_text("Usage: /setfakewithdraw <Name> <UserID> <Amount> <PaymentMethod> <PaymentNumber>")
    custom_name = " ".join(context.args[0:-4])
    custom_id = context.args[-4]
    amount = context.args[-3]
    pay_method = context.args[-2]
    pay_number = context.args[-1]
    masked = mask_phone(pay_number)
    text = (
        "💸 WITHDRAW SUCCESS\n\n"
        f"{mask_last_name(custom_name)} သည် {amount} ကျပ် ထုတ်ယူပြီးပါပြီ!\n\n"
        f"🆔 Telegram ID: {custom_id}\n"
        f"👤 {pay_method.upper()} Name : {mask_last_name(pick_fake_payname())}\n"
        f"📱 {pay_method.upper()} Phone : {masked}"
    )
    await send_to_channel(
        context.bot, text,
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("လူခေါ်ပြီးငွေရှာကြမယ် 💲", url=f"https://t.me/{context.bot.username}")]]
        )
    )
    await update.message.reply_text("✅ Fake withdraw posted")

async def setfakeblindbox(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    if len(context.args) < 5:
        return await update.message.reply_text("Usage: /setfakeblindbox <Name> <UserID> <PrizeAmount> <PaymentMethod> <PaymentNumber>")
    custom_name = " ".join(context.args[0:-4])
    custom_id = context.args[-4]; prize = context.args[-3]
    pay_method = context.args[-2]; pay_number = context.args[-1]
    masked = mask_phone(pay_number)
    text = (
        "🏆 BIG WIN BLIND BOX\n\n"
        f"{mask_last_name(custom_name)} သည် Blind Box ထဲမှ {prize} ကျပ် အနိုင်ရရှိခဲ့သည်!\n\n"
        f"🆔 Telegram ID: {custom_id}\n"
        f"👤 {pay_method.upper()} Name : {mask_last_name(pick_fake_payname())}\n"
        f"📱 {pay_method.upper()} Phone : {masked}"
    )
    await send_to_channel(context.bot, text, reply_markup=InlineKeyboardMarkup(
        [[InlineKeyboardButton("လူခေါ်ပြီးငွေရှာကြမယ် 💲", url=f"https://t.me/{context.bot.username}")]]
    ))
    await update.message.reply_text("✅ Fake Blind Box BIG WIN posted")

async def setfakespinwin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    if len(context.args) < 5:
        return await update.message.reply_text("Usage: /setfakespinwin <Name> <UserID> <PrizeAmount> <PaymentMethod> <PaymentNumber>")
    custom_name = " ".join(context.args[0:-4])
    custom_id = context.args[-4]; prize = context.args[-3]
    pay_method = context.args[-2]; pay_number = context.args[-1]
    masked = mask_phone(pay_number)
    text = (
        "🏆 BIG WIN SPIN WHEEL\n\n"
        f"{mask_last_name(custom_name)} သည် Spin Wheel မှ {prize} ကျပ် အနိုင်ရခဲ့သည်!\n\n"
        f"🆔 Telegram ID: {custom_id}\n"
        f"👤 {pay_method.upper()} Name : {mask_last_name(pick_fake_payname())}\n"
        f"📱 {pay_method.upper()} Phone : {masked}"
    )
    await send_to_channel(context.bot, text, reply_markup=InlineKeyboardMarkup(
        [[InlineKeyboardButton("လူခေါ်ပြီးငွေရှာကြမယ် 💲", url=f"https://t.me/{context.bot.username}")]]
    ))
    await update.message.reply_text("✅ Fake SPIN big win posted")

# Fake User Names
async def setfakename(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    name = " ".join(context.args).strip()
    if not name: return await update.message.reply_text("Usage: /setfakename <name>")
    fake_user_names.append(name); save_data()
    await update.message.reply_text(f"✅ Added fake user name: {name}")

async def seefakename(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    if not fake_user_names: return await update.message.reply_text("No fake user names")
    await update.message.reply_text("Fake User Names:\n- " + "\n- ".join(fake_user_names[:200]))

async def deletefakename(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    name = " ".join(context.args).strip()
    try:
        fake_user_names.remove(name); save_data()
        await update.message.reply_text(f"✅ Removed: {name}")
    except ValueError:
        await update.message.reply_text("❌ Not found")

# Fake Payment Names
async def setfakepayname(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    name = " ".join(context.args).strip()
    if not name: return await update.message.reply_text("Usage: /setfakepayname <name>")
    fake_payment_names.append(name); save_data()
    await update.message.reply_text(f"✅ Added fake payment name: {name}")

async def seefakepayname(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    if not fake_payment_names: return await update.message.reply_text("No fake payment names")
    await update.message.reply_text("Fake Payment Names:\n- " + "\n- ".join(fake_payment_names[:200]))

async def deletefakepayname(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    name = " ".join(context.args).strip()
    try:
        fake_payment_names.remove(name); save_data()
        await update.message.reply_text(f"✅ Removed: {name}")
    except ValueError:
        await update.message.reply_text("❌ Not found")


# -------- Auto Fake Posting --------
async def auto_fake_task(app: Application):
    global auto_fake_counters
    bot = app.bot
    while True:
        try:
            # daily reset
            today = datetime.now().date().isoformat()
            if auto_fake_counters.get("date") != today:
                auto_fake_counters.update({"date": today, "withdraw_count": 0, "bigwin_count": 0})
                save_data()

            if not AUTO_FAKE_ENABLED:
                await asyncio.sleep(60)
                continue

            # decide what to post
            do_withdraw = auto_fake_counters["withdraw_count"] < AUTO_FAKE_WITHDRAW_MAX
            do_bigwin   = auto_fake_counters["bigwin_count"]   < AUTO_FAKE_BIGWIN_MAX

            if not do_withdraw and not do_bigwin:
                # hit daily limits; sleep until next day roughly
                await asyncio.sleep(60 * 30)
                continue

            # random choose type with weights
            typ = None
            if do_withdraw and do_bigwin:
                typ = random.choices(["withdraw", "bigwin"], weights=[60, 40], k=1)[0]
            elif do_withdraw:
                typ = "withdraw"
            else:
                typ = "bigwin"

            # craft fake post
            name = pick_fake_username()
            uid = random.randint(100000000000, 999999999999)
            mth = random.choice(["wave","kpay"])

            # ✅ Realistic Myanmar prefixes
            prefixes = ["97", "96", "95", "94", "92", "91", "99", "98"]  # Ooredoo, Telenor, MPT, Mytel
            prefix = random.choice(prefixes)
            phone = "09" + prefix + "".join(random.choice("0123456789") for _ in range(6))

            masked = mask_phone(phone)

            if typ == "withdraw":
                amt = rand_amount((25000, 30000, 35000, 40000, 45000, 50000, 60000, 70000, 80000, 90000, 100000, 200000, 300000, 400000, 500000))
                text = (
                    "💸 WITHDRAW SUCCESS\n\n"
                    f"{mask_last_name(name)} သည် {amt} ကျပ် ထုတ်ယူပြီးပါပြီ!\n\n"
                    f"🆔 Telegram ID: {uid}\n"
                    f"👤 {mth.upper()} Name : {mask_last_name(pick_fake_payname())}\n"
                    f"📱 {mth.upper()} Phone : {masked}"
                )
                await send_to_channel(
                    bot, text,
                    reply_markup=InlineKeyboardMarkup(
                        [[InlineKeyboardButton("လူခေါ်ပြီးငွေရှာကြမယ် 💲", url=f"https://t.me/{bot.username}")]]
                    )
                )
                auto_fake_counters["withdraw_count"] += 1
                save_data()

            else:
                game = random.choice(["BLIND BOX", "SPIN WHEEL", "DOUBLE OR NOTHING"])

                if game == "BLIND BOX":
                    prize = random.choice([20000, 50000])
                    if prize >= 20000:
                        title = f"🏆 BIG WIN {game}"
                    else:
                        title = f"🎮 {game} RESULT"

                elif game == "SPIN WHEEL":
                    prize = random.choice([20000, 30000])
                    title = f"🏆 BIG WIN {game}"

                elif game == "DOUBLE OR NOTHING":
                    prize = random.choice([10000, 20000])
                    title = "🏆 DOUBLE OR NOTHING"   # 👉 အမြဲ ဒီပုံစံ

                text = (
                    f"{title}\n\n"
                    f"{mask_last_name(name)} သည် {game} မှ {prize} ကျပ် အနိုင်ရခဲ့သည်!\n\n"
                    f"🆔 Telegram ID: {uid}\n"
                    f"👤 {mth.upper()} Name : {mask_last_name(pick_fake_payname())}\n"
                    f"📱 {mth.upper()} Phone : {masked}"
                )
                await send_to_channel(
                    bot, text,
                    reply_markup=InlineKeyboardMarkup(
                        [[InlineKeyboardButton("လူခေါ်ပြီးငွေရှာကြမယ် 💲", url=f"https://t.me/{bot.username}")]]
                    )
                )
                auto_fake_counters["bigwin_count"] += 1
                save_data()

            # random wait
            gap_min = random.randint(AUTO_FAKE_MIN_GAP_MIN, AUTO_FAKE_MAX_GAP_MIN)
            await asyncio.sleep(gap_min * 60)

        except Exception as e:
            logger.error(f"AUTO_FAKE ERROR: {e}")
            await asyncio.sleep(60)

async def autofakeon(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    global AUTO_FAKE_ENABLED
    AUTO_FAKE_ENABLED = True
    save_data()
    await update.message.reply_text("✅ Auto fake posting ENABLED")

async def autofakeoff(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update): return
    global AUTO_FAKE_ENABLED
    AUTO_FAKE_ENABLED = False
    save_data()
    await update.message.reply_text("⏸️ Auto fake posting DISABLED")

async def deleteuserbalance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        return await update.message.reply_text("❌ You are not allowed")

    if len(context.args) < 2:
        return await update.message.reply_text("❌ Usage: /deleteuserbalance <UserID> <Amount>")

    try:
        uid = int(context.args[0])
        amt = int(context.args[1])
    except ValueError:
        return await update.message.reply_text("❌ UserID နဲ့ Amount က integer ဖြစ်ရမယ်")

    if uid not in users:
        return await update.message.reply_text("❌ User မရှိပါ")

    if users[uid]["balance"] < amt:
        return await update.message.reply_text(
            f"⚠️ User (ID {uid}) ရဲ့ balance {users[uid]['balance']} ကျပ်ထက် မလျော့နိုင်ပါ"
        )

    # Deduct
    users[uid]["balance"] -= amt
    save_data()

    return await update.message.reply_text(
        f"✅ User {uid} ရဲ့ balance မှ {amt} ကျပ် လျော့ပြီးပါပြီ\n"
        f"👉 New Balance = {users[uid]['balance']} ကျပ်"
    )
async def maint_on(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global MAINTENANCE_MODE   # ✅ function အတွင်း 4 space ထည့်ထား
    if not await owner_guard(update):
        return
    MAINTENANCE_MODE = True
    await update.message.reply_text("✅ Maintenance mode ON (User မည်သည့်ခလုပ်မှ မသုံးနိုင်တော့ပါ)")

async def maint_off(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global MAINTENANCE_MODE
    if not await owner_guard(update):
        return
    MAINTENANCE_MODE = False
    await update.message.reply_text("✅ Maintenance mode OFF (Bot သုံးနိုင်ပါပြီ)")

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update):
        return

    total_users = len(users)
    paid_users = sum(1 for u in users.values() if u.get("paid"))
    total_balance = sum(u.get("balance", 0) for u in users.values())

    today = datetime.now().date().isoformat()
    today_withdraw = sum(
        u.get("withdraw_today", 0)
        for u in users.values()
        if u.get("last_withdraw_date") == today
    )

    text = (
        "📊 BOT STATS\n\n"
        f"👥 Total Users: {total_users}\n"
        f"✅ Paid Users: {paid_users}\n"
        f"💰 Total Balance: {total_balance} ကျပ်\n"
        f"💸 Withdraw Today: {today_withdraw} ကျပ်"
    )

    await update.message.reply_text(text)

async def userhistory(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update):  # ✅ check owner
        return
    
    if not context.args:
        return await update.message.reply_text("❌ Usage: /userhistory USER_ID")
    
    try:
        uid = int(context.args[0])   # 🔑 string → int
    except:
        return await update.message.reply_text("❌ USER_ID must be number")
    
    if uid not in users:
        return await update.message.reply_text("❌ User not found")
    
    u = users[uid]
    text = f"📜 History for User {uid}\n\n"

    deposits = u.get("deposits", [])
    text += "💰 Deposits:\n" + ("\n".join(map(str, deposits)) if deposits else "None") + "\n\n"

    withdrawals = u.get("withdrawals", [])
    text += "🏧 Withdrawals:\n" + ("\n".join(map(str, withdrawals)) if withdrawals else "None") + "\n\n"

    games = u.get("history", [])
    if games:
        text += "🎮 Game History:\n"
        for g in games:
            result = g.get("result")
            game = g.get("game")
            amount = g.get("amount")
            text += f"- {game}: {result} ({amount})\n"
    else:
        text += "🎮 Game History: None\n"

    await update.message.reply_text(text)
# ==================== MAIN ====================
def main():
    load_data()
    app = Application.builder().token(BOT_TOKEN).build()
    job_queue = app.job_queue

    # User commands
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("double", double_cmd))
    app.add_handler(CommandHandler("airdrop", airdrop_claim))
    app.add_handler(CommandHandler("getwinrate", getwinrate))

    # Owner commands
    app.add_handler(CommandHandler("userhistory", userhistory))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CommandHandler("maint_on", maint_on))
    app.add_handler(CommandHandler("maint_off", maint_off))
    app.add_handler(CommandHandler("deleteuserbalance", deleteuserbalance))
    app.add_handler(CommandHandler("approve_entry", approve_entry))
    app.add_handler(CommandHandler("approve", approve))
    app.add_handler(CommandHandler("reject", reject))
    app.add_handler(CommandHandler("done", done))
    app.add_handler(CommandHandler("ban", ban))
    app.add_handler(CommandHandler("unban", unban))
    app.add_handler(CommandHandler("allusers", allusers))
    app.add_handler(CommandHandler("checkbalance", checkbalance))
    app.add_handler(CommandHandler("giveusermoney", giveusermoney))
    app.add_handler(CommandHandler("setwave", setwave))
    app.add_handler(CommandHandler("setkpay", setkpay))
    app.add_handler(MessageHandler(filters.PHOTO & filters.CaptionRegex("^/setphoto"), set_photo))
    app.add_handler(CommandHandler("sendtousers", sendtousers))
    app.add_handler(CommandHandler("getdata", getdata))
    app.add_handler(CommandHandler("setwinrate", setwinrate))
    app.add_handler(CommandHandler("tree", tree))
    app.add_handler(CommandHandler("setspinrate", setspinrate))
    app.add_handler(CommandHandler("setblindboxrate", setblindboxrate))
    app.add_handler(CommandHandler("generateairdropcode", generateairdropcode))

    # Fake name pools & fake posts
    app.add_handler(CommandHandler("setfakename", setfakename))
    app.add_handler(CommandHandler("seefakename", seefakename))
    app.add_handler(CommandHandler("deletefakename", deletefakename))
    app.add_handler(CommandHandler("setfakepayname", setfakepayname))
    app.add_handler(CommandHandler("seefakepayname", seefakepayname))
    app.add_handler(CommandHandler("deletefakepayname", deletefakepayname))
    app.add_handler(CommandHandler("setfakewithdraw", setfakewithdraw))
    app.add_handler(CommandHandler("setfakeblindbox", setfakeblindbox))
    app.add_handler(CommandHandler("setfakespinwin", setfakespinwin))
    app.add_handler(CommandHandler("autofakeon", autofakeon))
    app.add_handler(CommandHandler("autofakeoff", autofakeoff))

    # Data reload
    app.add_handler(CommandHandler("loaddata", loaddata_cmd))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_document))

    # Callback + text/photo routers
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))
    app.add_handler(MessageHandler(filters.PHOTO, photo_router))

    # Background tasks
    async def on_startup(app_: Application):
        await set_menu(app_.bot)
        app_.job_queue.run_once(lambda *_: None, when=1)
        app_.create_task(auto_fake_task(app_))

    app.post_init = on_startup

    print("🤖 Bot started...")
    app.run_polling()


if __name__ == "__main__":
    main()