"""Standalone Telegram AI assistant for @Obbo256_bot."""
import logging

import httpx
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from config import AI_API_KEY, AI_BASE_URL, AI_MODEL, TELEGRAM_BOT_TOKEN

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
# Avoid logging user messages or credentials.
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

# Keep a short, separate conversation history for each Telegram user.
# This is in-memory state: it resets when the bot process restarts.
MAX_HISTORY_MESSAGES = 12
SYSTEM_PROMPT = (
    "You are Obbo256 Bot, a helpful, accurate, respectful general-purpose AI assistant. "
    "Use the conversation history to understand follow-up questions. If unsure, say so. "
    "Do not claim to have performed actions you have not performed."
)

MENU = InlineKeyboardMarkup(
    [
        [InlineKeyboardButton("Ask AI", callback_data="ask_ai")],
        [
            InlineKeyboardButton("Help", callback_data="help"),
            InlineKeyboardButton("About", callback_data="about"),
        ],
    ]
)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data["awaiting_prompt"] = False
    await update.effective_message.reply_text(
        "Welcome to Obbo256 Bot!\n\n"
        "Your general-purpose AI assistant. Choose an option below or send /help. "
        "I can remember the recent conversation while the bot is running.",
        reply_markup=MENU,
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text(
        "How to use Obbo256 Bot:\n"
        "• Tap Ask AI, then send your question.\n"
        "• Follow-up questions use recent conversation context.\n"
        "• Use /newchat to start a fresh conversation.\n"
        "• Use /forget to clear your conversation history.\n"
        "• Use /cancel to stop the current question.\n"
        "• Use /start to return to the menu.",
        reply_markup=MENU,
    )


async def about_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text(
        "Obbo256 Bot is an independent, general-purpose Telegram AI assistant. "
        "It is not affiliated with a news organisation.",
        reply_markup=MENU,
    )


async def new_chat(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data["conversation_history"] = []
    context.user_data["awaiting_prompt"] = False
    await update.effective_message.reply_text(
        "A new conversation has started. Your next question will not use earlier chat context.",
        reply_markup=MENU,
    )


async def forget_history(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop("conversation_history", None)
    context.user_data["awaiting_prompt"] = False
    await update.effective_message.reply_text(
        "Your conversation history in this running bot session has been cleared.",
        reply_markup=MENU,
    )


async def menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    if query.data == "ask_ai":
        context.user_data["awaiting_prompt"] = True
        await query.message.reply_text("Send your question in a message. Use /cancel to stop.")
    elif query.data == "help":
        await query.message.reply_text(
            "Tap Ask AI and send a question. Commands: /start, /help, /about, /cancel, /newchat, /forget.",
            reply_markup=MENU,
        )
    elif query.data == "about":
        await query.message.reply_text(
            "Obbo256 Bot is an independent, general-purpose Telegram AI assistant.",
            reply_markup=MENU,
        )


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data["awaiting_prompt"] = False
    await update.effective_message.reply_text(
        "Cancelled. Use the menu whenever you're ready.", reply_markup=MENU
    )


async def ask_ai(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    prompt = (message.text or "").strip()

    # Treat every ordinary text message as an AI prompt; users need not tap Ask AI first.
    if not prompt:
        await message.reply_text("Please send a text question, or use /cancel.")
        return

    # Handle simple greetings naturally instead of echoing the greeting back.
    normalized = prompt.casefold().strip(" !.,?\\t\\n")
    if normalized in {"hi", "hello", "hey", "good morning", "good afternoon", "good evening", "how are you"}:
        await message.reply_text(
            "Hello! I'm Obbo256 Bot. What would you like help with today?",
            reply_markup=MENU,
        )
        return

    if not AI_API_KEY:
        await message.reply_text(
            "AI is not connected yet. The bot administrator must add AI_API_KEY "
            "to the hosting environment's secret variables."
        )
        context.user_data["awaiting_prompt"] = False
        return

    context.user_data["awaiting_prompt"] = False
    status = await message.reply_text("Thinking…")

    history = context.user_data.setdefault("conversation_history", [])
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend(history[-MAX_HISTORY_MESSAGES:])
    messages.append({"role": "user", "content": prompt[:12000]})

    payload = {
        "model": AI_MODEL,
        "messages": messages,
        "temperature": 0.7,
    }
    headers = {
        "Authorization": f"Bearer {AI_API_KEY}",
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=45.0) as client:
            response = await client.post(
                f"{AI_BASE_URL}/chat/completions",
                headers=headers,
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        answer = data["choices"][0]["message"]["content"].strip()
        if not answer:
            answer = "I couldn't produce an answer. Please try again."

        # Save only successful exchanges, keeping a bounded recent context.
        history.extend(
            [
                {"role": "user", "content": prompt[:12000]},
                {"role": "assistant", "content": answer[:12000]},
            ]
        )
        context.user_data["conversation_history"] = history[-MAX_HISTORY_MESSAGES:]
        await status.edit_text(answer[:4000])

    except httpx.HTTPStatusError as exc:
        logger.warning("AI provider returned HTTP %s", exc.response.status_code)
        await status.edit_text(
            "The AI service rejected the request. Please check the AI provider settings."
        )
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
        logger.exception("AI request failed")
        await status.edit_text("I couldn't reach the AI service. Please try again later.")


def main() -> None:
    if not TELEGRAM_BOT_TOKEN:
        raise RuntimeError(
            "Set TELEGRAM_BOT_TOKEN in the hosting environment before starting the bot."
        )

    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("about", about_command))
    app.add_handler(CommandHandler("cancel", cancel))
    app.add_handler(CommandHandler("newchat", new_chat))
    app.add_handler(CommandHandler("forget", forget_history))
    app.add_handler(CallbackQueryHandler(menu_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, ask_ai))

    logger.info("Obbo256 Bot is starting.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
