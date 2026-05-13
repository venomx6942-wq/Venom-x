import os
import sys
import sqlite3
import logging
import qrcode
import threading
import requests
from io import BytesIO
from datetime import datetime
from flask import Flask
from PIL import Image, ImageDraw, ImageFont
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

# ==================== CONFIG ====================
BOT_TOKEN = "8966313866:AAF5nEonMkQ_4Qsi1x3jmmej2DIIto78hnQ"
OWNER_ID = 8586849798
PORT = int(os.environ.get("PORT", 8080))

# 🖼️ BACKGROUND IMAGE - DIRECT LINK YAHAN DALO
# ✅ https://i.ibb.co/xxxxx/your-image.jpg  (Direct link)
# ❌ https://ibb.co/xxxxx  (Galat)
BACKGROUND_IMAGE_URL = "https://i.ibb.co/xxxxx/your-image.jpg"  # Empty = default gradient

# FONTS
FONT_BOLD_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REGULAR_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_STYLISH_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# ==================== DATABASE ====================
conn = sqlite3.connect('data.db', check_same_thread=False)
conn.execute('''CREATE TABLE IF NOT EXISTS approved (
    user_id INTEGER PRIMARY KEY,
    upi_id TEXT,
    keyword TEXT,
    is_admin INTEGER DEFAULT 0,
    added_by INTEGER
)''')
conn.execute('''CREATE TABLE IF NOT EXISTS qr_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    amount INTEGER,
    upi_id TEXT,
    keyword TEXT,
    group_id INTEGER,
    timestamp TEXT
)''')
conn.commit()

def is_approved(user_id):
    cur = conn.execute('SELECT user_id FROM approved WHERE user_id=?', (user_id,))
    return cur.fetchone() is not None

def get_admin(user_id):
    cur = conn.execute('SELECT is_admin FROM approved WHERE user_id=?', (user_id,))
    row = cur.fetchone()
    return row and row[0] == 1

def set_upi_keyword(user_id, upi_id, keyword, added_by=None):
    if added_by is None:
        added_by = OWNER_ID
    if is_approved(user_id):
        conn.execute('UPDATE approved SET upi_id=?, keyword=? WHERE user_id=?', (upi_id, keyword, user_id))
    else:
        conn.execute('INSERT INTO approved (user_id, upi_id, keyword, is_admin, added_by) VALUES (?,?,?,0,?)', 
                     (user_id, upi_id, keyword, added_by))
    conn.commit()

def add_admin(user_id, added_by):
    if is_approved(user_id):
        conn.execute('UPDATE approved SET is_admin=1, added_by=? WHERE user_id=?', (added_by, user_id))
    else:
        conn.execute('INSERT INTO approved (user_id, upi_id, keyword, is_admin, added_by) VALUES (?,?,?,1,?)', 
                     (user_id, "", "", added_by))
    conn.commit()

def remove_admin(user_id):
    conn.execute('DELETE FROM approved WHERE user_id=?', (user_id,))
    conn.commit()

def get_all_admins():
    cur = conn.execute('SELECT user_id, upi_id, keyword, is_admin FROM approved')
    return cur.fetchall()

def get_user_by_keyword(keyword):
    cur = conn.execute('SELECT user_id, upi_id, keyword FROM approved WHERE LOWER(keyword)=LOWER(?)', (keyword,))
    return cur.fetchone()

def log_qr(user_id, amount, upi_id, keyword, group_id=None):
    conn.execute('INSERT INTO qr_log (user_id, amount, upi_id, keyword, group_id, timestamp) VALUES (?,?,?,?,?,?)',
                 (user_id, amount, upi_id, keyword, group_id, datetime.now().isoformat()))
    conn.commit()


# ==================== LOAD BACKGROUND IMAGE ====================
def load_background_image():
    """Load background image from URL or create default stylish gradient"""
    if BACKGROUND_IMAGE_URL:
        try:
            logger.info(f"Loading background from URL: {BACKGROUND_IMAGE_URL}")
            resp = requests.get(BACKGROUND_IMAGE_URL, timeout=15)
            if resp.status_code == 200:
                bg = Image.open(BytesIO(resp.content)).convert("RGB")
                bg = bg.resize((800, 800), Image.LANCZOS)
                logger.info("✅ Background image loaded successfully!")
                return bg
            else:
                logger.warning(f"Failed to load image. Status: {resp.status_code}")
        except Exception as e:
            logger.warning(f"Failed to load background URL: {e}")
    else:
        logger.info("No URL set. Using default gradient background.")
    
    # Default: stylish dark gradient
    bg = Image.new("RGB", (800, 800), (10, 20, 40))
    draw = ImageDraw.Draw(bg)
    for i in range(800):
        r = int(10 + (i / 800) * 40)
        g = int(20 + (i / 800) * 70)
        b = int(50 + (i / 800) * 120)
        draw.line([(0, i), (800, i)], fill=(r, g, b))
    
    for cx, cy, rad in [(100, 100, 60), (700, 150, 80), (650, 700, 50), (150, 700, 70)]:
        draw.ellipse([(cx-rad, cy-rad), (cx+rad, cy+rad)], outline=(40, 40, 80), width=1)
    
    return bg


# ==================== QR GENERATION WITH "Owner-@venomx_here" ====================
def create_stylish_qr(amount, upi_id, keyword=""):
    """Generate a fully styled QR code image with Owner credit"""
    upi_string = f"upi://pay?pa={upi_id}&pn=PAYMENT&am={amount}&cu=INR"
    qr = qrcode.make(upi_string)
    
    bg = load_background_image()
    draw = ImageDraw.Draw(bg)
    
    # Borders
    draw.rectangle([(8, 8), (792, 792)], outline=(0, 255, 100, 180), width=4)
    draw.rectangle([(15, 15), (785, 785)], outline=(0, 200, 255, 100), width=1)
    
    # QR Code
    qr_size = 340
    qr_img = qr.resize((qr_size, qr_size))
    qr_x = (800 - qr_size) // 2
    qr_y = 85
    bg.paste(qr_img, (qr_x, qr_y))
    
    # Fonts
    font_large = None
    font_medium = None
    font_small = None
    font_tiny = None
    
    try:
        font_large = ImageFont.truetype(FONT_BOLD_PATH, 68)
        font_medium = ImageFont.truetype(FONT_BOLD_PATH, 44)
        font_small = ImageFont.truetype(FONT_REGULAR_PATH, 26)
        font_tiny = ImageFont.truetype(FONT_STYLISH_PATH, 22)
    except:
        try:
            font_large = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 68)
            font_medium = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 44)
            font_small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 26)
            font_tiny = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
        except:
            font_large = ImageFont.load_default()
            font_medium = ImageFont.load_default()
            font_small = ImageFont.load_default()
            font_tiny = ImageFont.load_default()
    
    # === 1. OWNER CREDIT (TOP LEFT) ===
    owner_text = "Owner-@venomx_here"
    draw.text((15, 8), owner_text, fill=(0, 255, 200, 200), font=font_tiny)
    
    # === 2. BIG KEYWORD NAME (TOP CENTER) ===
    if keyword:
        kw_text = keyword.upper()
        bbox_kw = draw.textbbox((0, 0), kw_text, font=font_large)
        kw_w = bbox_kw[2] - bbox_kw[0]
        kw_x = (800 - kw_w) // 2
        draw.text((kw_x+2, 440+2), kw_text, fill=(0, 0, 0, 150), font=font_large)
        draw.text((kw_x, 440), kw_text, fill=(0, 255, 180), font=font_large)
    
    # === 3. BIG AMOUNT ===
    amt_text = f"₹{amount}"
    bbox_amt = draw.textbbox((0, 0), amt_text, font=font_large)
    amt_w = bbox_amt[2] - bbox_amt[0]
    amt_x = (800 - amt_w) // 2
    amt_y = 505
    # Shadow effect
    for offset in [(3, 3), (2, 2), (1, 1)]:
        draw.text((amt_x+offset[0], amt_y+offset[1]), amt_text, fill=(0, 0, 0, 100), font=font_large)
    # Gold gradient effect
    draw.text((amt_x, amt_y), amt_text, fill=(255, 215, 0), font=font_large)
    draw.text((amt_x-1, amt_y-1), amt_text, fill=(255, 240, 150), font=font_large)
    
    # === 4. UPI ID ===
    upi_text = f"UPI: {upi_id}"
    bbox_upi = draw.textbbox((0, 0), upi_text, font=font_medium)
    upi_w = bbox_upi[2] - bbox_upi[0]
    upi_x = (800 - upi_w) // 2
    draw.text((upi_x+2, 570+2), upi_text, fill=(0, 0, 0, 150), font=font_medium)
    draw.text((upi_x, 570), upi_text, fill=(0, 255, 100), font=font_medium)
    
    # === 5. INSTRUCTIONS ===
    instructions = [
        "⚠️  DON'T PAY TO ANY DM  ⚠️",
        "📵  DON'T PAY TO FAKE ACCOUNTS  📵",
        "📸  SEND SCREENSHOT AFTER PAYMENT  📸"
    ]
    
    inst_y = 635
    for instr in instructions:
        bbox_inst = draw.textbbox((0, 0), instr, font=font_tiny)
        inst_w = bbox_inst[2] - bbox_inst[0]
        inst_x = (800 - inst_w) // 2
        draw.text((inst_x+1, inst_y+1), instr, fill=(0, 0, 0, 180), font=font_tiny)
        color = (255, 100, 100) if "DON" in instr or "FAKE" in instr else (100, 255, 100)
        if "SCREENSHOT" in instr:
            color = (100, 200, 255)
        draw.text((inst_x, inst_y), instr, fill=color, font=font_tiny)
        inst_y += 32
    
    # === 6. BOTTOM CREDIT ===
    credit_text = "⚡ @venomx_here ⚡"
    bbox_cr = draw.textbbox((0, 0), credit_text, font=font_small)
    cr_w = bbox_cr[2] - bbox_cr[0]
    cr_x = (800 - cr_w) // 2
    draw.text((cr_x+1, 760+1), credit_text, fill=(0, 0, 0, 200), font=font_small)
    draw.text((cr_x, 760), credit_text, fill=(0, 180, 255), font=font_small)
    
    # === 7. OWNER NAME AT BOTTOM RIGHT ===
    owner_bottom = "Owner-@venomx_here"
    bbox_ob = draw.textbbox((0, 0), owner_bottom, font=font_tiny)
    ob_w = bbox_ob[2] - bbox_ob[0]
    ob_x = 800 - ob_w - 15
    draw.text((ob_x, 760), owner_bottom, fill=(255, 200, 0, 200), font=font_tiny)
    
    bio = BytesIO()
    bg.save(bio, format="PNG", optimize=True)
    bio.seek(0)
    return bio


# ==================== FLASK ====================
flask_app = Flask(__name__)

@flask_app.route('/')
def home():
    return "QR Payment Bot is running!", 200

@flask_app.route('/health')
def health():
    return "OK", 200

def run_flask():
    flask_app.run(host='0.0.0.0', port=PORT, debug=False, use_reloader=False)


# ==================== QR PHOTO KA STRUCTURE ====================
"""
┌──────────────────────────────────────┐
│ Owner-@venomx_here                   │  ← TOP LEFT (tiny cyan text)
│                                      │
│          ┌──────────────┐            │
│          │              │            │
│          │   QR CODE    │            │
│          │              │            │
│          └──────────────┘            │
│                                      │
│            VENOMX                    │  ← Big keyword (neon green)
│                                      │
│            ₹ 1200                    │  ← Gold with shadow
│                                      │
│      UPI: vanshx44@airtel            │  ← Green
│                                      │
│   ⚠️ DON'T PAY TO ANY DM ⚠️        │  ← Red
│   📵 DON'T PAY TO FAKE 📵           │  ← Red
│   📸 SEND SCREENSHOT 📸             │  ← Blue
│                                      │
│  ⚡ @venomx_here ⚡     Owner-@v...  │  ← Bottom (left + right)
└──────────────────────────────────────┘
"""

# ==================== BOT COMMANDS ====================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    msg = (
        "✨ QR PAYMENT BOT ✨\n\n"
        f"👑 Owner: @venomx_here\n"
        f"👤 Your ID: {user_id}\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━━\n"
        "📌 HOW TO USE:\n\n"
        "1️⃣ For Admins:\n"
        "   /setup UPI_ID KEYWORD\n"
        "   Example: /setup vanshx44@airtel venomx\n\n"
        "2️⃣ For Owner only:\n"
        "   /approve USER_ID — Add admin\n"
        "   /remove USER_ID — Remove admin\n"
        "   /admins — List all admins\n\n"
        "3️⃣ In Group Chat:\n"
        "   Just type: venomx 1200\n"
        "   Bot will instantly generate QR!\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━━\n"
        "⚡ @venomx_here"
    )
    
    await update.message.reply_text(msg)


async def setup(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    if user_id != OWNER_ID and not get_admin(user_id):
        await update.message.reply_text(
            "❌ Access Denied!\n\nOnly the owner or approved admins can set UPI & keyword.\n\nContact @venomx_here"
        )
        return
    
    if len(context.args) < 2:
        await update.message.reply_text(
            "📝 Usage: /setup UPI_ID KEYWORD\n\n"
            "📌 Example:\n/setup vanshx44@airtel venomx\n\n"
            "Then in any group, just type:\nvenomx 1200 to generate QR"
        )
        return
    
    upi_id = context.args[0]
    keyword = context.args[1].lower()
    
    existing = get_user_by_keyword(keyword)
    if existing and existing[0] != user_id:
        await update.message.reply_text(
            f"❌ Keyword {keyword} is already taken by another user!\n\nChoose a different keyword."
        )
        return
    
    set_upi_keyword(user_id, upi_id, keyword, OWNER_ID)
    
    await update.message.reply_text(
        f"✅ SETUP COMPLETE!\n\n"
        f"💳 UPI: {upi_id}\n"
        f"🔑 Keyword: {keyword}\n\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"📌 In any group, type:\n"
        f"{keyword} 1200 → ₹1200 QR\n"
        f"{keyword} 560 → ₹560 QR\n"
        f"━━━━━━━━━━━━━━━━━━\n\n"
        f"⚡ @venomx_here"
    )


async def approve(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    if user_id != OWNER_ID:
        await update.message.reply_text("❌ Access Denied!\n\nOnly the owner can approve admins.")
        return
    
    if len(context.args) < 1:
        await update.message.reply_text("📝 Usage: /approve USER_ID\n\nExample: /approve 1234567890")
        return
    
    try:
        target_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ Invalid user ID.")
        return
    
    add_admin(target_id, user_id)
    
    await update.message.reply_text(
        f"✅ ADMIN APPROVED!\n\n"
        f"👤 User: {target_id}\n"
        f"Now has admin access!\n\n"
        f"They can use /setup to add their UPI & keyword."
    )
    
    try:
        await context.bot.send_message(
            target_id,
            f"🎉 You are now an ADMIN!\n\n"
            f"Use /setup UPI_ID KEYWORD to set your payment details.\n\n"
            f"Example:\n/setup vanshx44@airtel venomx\n\n"
            f"⚡ @venomx_here"
        )
    except Exception as e:
        logger.warning(f"Could not notify user {target_id}: {e}")


async def remove(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    if user_id != OWNER_ID:
        await update.message.reply_text("❌ Access Denied!\n\nOnly the owner can remove admins.")
        return
    
    if len(context.args) < 1:
        await update.message.reply_text("📝 Usage: /remove USER_ID\n\nExample: /remove 1234567890")
        return
    
    try:
        target_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ Invalid user ID.")
        return
    
    remove_admin(target_id)
    
    await update.message.reply_text(
        f"❌ ADMIN REMOVED!\n\n"
        f"👤 User: {target_id}\n"
        f"Has been removed from admin list."
    )


async def admins_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    if user_id != OWNER_ID and not get_admin(user_id):
        await update.message.reply_text("❌ Access Denied!\n\nOnly admins can view this list.")
        return
    
    admins = get_all_admins()
    if not admins:
        await update.message.reply_text("No admins found in database.")
        return
    
    msg = "👑 ADMINS LIST\n\n"
    msg += "━━━━━━━━━━━━━━━━━━━\n"
    
    for uid, upi, kw, is_admin in admins:
        if is_admin and uid != OWNER_ID:
            if upi:
                msg += f"• 👤 {uid}\n  💳 {upi}  🔑 {kw}\n"
            else:
                msg += f"• 👤 {uid}  ❌ No UPI set\n"
    
    msg += "━━━━━━━━━━━━━━━━━━━\n"
    msg += f"\n👑 Owner: {OWNER_ID}\n"
    msg += "\n⚡ @venomx_here"
    
    await update.message.reply_text(msg)


# ==================== GROUP MESSAGE HANDLER ====================
async def handle_group_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return
    
    chat_id = update.effective_chat.id
    user_id = update.message.from_user.id
    text = update.message.text.strip()
    
    admins = get_all_admins()
    
    matched_keyword = None
    matched_upi = None
    matched_admin_id = None
    
    text_lower = text.lower()
    
    for uid, upi, kw, _ in admins:
        if not kw or not upi:
            continue
        if text_lower.startswith(kw.lower() + " ") or text_lower == kw.lower():
            matched_keyword = kw
            matched_upi = upi
            matched_admin_id = uid
            break
    
    if not matched_keyword or not matched_upi:
        return
    
    parts = text.split()
    if len(parts) < 2:
        return
    
    try:
        amount = int(parts[1])
        if amount <= 0 or amount > 999999:
            return
    except (ValueError, IndexError):
        return
    
    logger.info(f"💰 QR Generate: kw={matched_keyword} amt={amount} upi={matched_upi} by user={user_id} group={chat_id}")
    
    qr_img = create_stylish_qr(amount, matched_upi, matched_keyword)
    log_qr(matched_admin_id, amount, matched_upi, matched_keyword, chat_id)
    
    caption = (
        f"💰 PAYMENT REQUEST\n\n"
        f"💳 Amount: ₹{amount}\n"
        f"📍 UPI: {matched_upi}\n"
        f"🔑 Via: {matched_keyword}\n\n"
        f"⚠️ Important:\n"
        f"• Send screenshot after payment\n"
        f"• Don't pay to fake accounts\n"
        f"• Admin never DMs for payment\n\n"
        f"⚡ @venomx_here"
    )
    
    await update.message.reply_photo(photo=qr_img, caption=caption)


# ==================== PRIVATE CHAT HANDLER ====================
async def handle_private_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return
    
    user_id = update.effective_user.id
    text = update.message.text.strip()
    
    admins = get_all_admins()
    
    matched_keyword = None
    matched_upi = None
    
    text_lower = text.lower()
    
    for uid, upi, kw, _ in admins:
        if not kw or not upi:
            continue
        if text_lower.startswith(kw.lower() + " "):
            matched_keyword = kw
            matched_upi = upi
            break
    
    if not matched_keyword or not matched_upi:
        return
    
    parts = text.split()
    if len(parts) < 2:
        return
    
    try:
        amount = int(parts[1])
        if amount <= 0 or amount > 999999:
            return
    except (ValueError, IndexError):
        return
    
    qr_img = create_stylish_qr(amount, matched_upi, matched_keyword)
    log_qr(user_id, amount, matched_upi, matched_keyword, None)
    
    caption = (
        f"💰 PAYMENT QR GENERATED\n\n"
        f"💳 Amount: ₹{amount}\n"
        f"📍 UPI: {matched_upi}\n\n"
        f"⚡ @venomx_here"
    )
    
    await update.message.reply_photo(photo=qr_img, caption=caption)


# ==================== UNKNOWN COMMAND (SILENT) ====================
async def unknown(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Complete silence for unknown commands"""
    pass


# ==================== MAIN ====================
if __name__ == "__main__":
    threading.Thread(target=run_flask, daemon=True).start()
    
    print("=" * 50)
    print("🤖 QR PAYMENT BOT STARTING...")
    print("=" * 50)
    print(f"👑 Owner ID: {OWNER_ID}")
    print(f"📡 Port: {PORT}")
    if BACKGROUND_IMAGE_URL:
        print(f"🖼️  Background: {BACKGROUND_IMAGE_URL}")
    else:
        print(f"🎨 Background: Default stylish gradient")
    print("=" * 50)
    
    application = Application.builder().token(BOT_TOKEN).build()
    
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("setup", setup))
    application.add_handler(CommandHandler("approve", approve))
    application.add_handler(CommandHandler("remove", remove))
    application.add_handler(CommandHandler("admins", admins_list))
    
    application.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND & filters.ChatType.GROUPS, 
        handle_group_message
    ))
    
    application.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND & filters.ChatType.PRIVATE, 
        handle_private_message
    ))
    
    application.add_handler(MessageHandler(filters.COMMAND, unknown))
    
    print("✅ Bot is ready! Starting polling...")
    print("=" * 50)
    
    application.run_polling(allowed_updates=Update.ALL_TYPES)