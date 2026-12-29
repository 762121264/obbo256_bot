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

def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("Ask AI", callback_data="ask_ai"),
         InlineKeyboardButton("New Thread", callback_data="thread_new")],
        [InlineKeyboardButton("My Threads", callback_data="thread_list")],
        [InlineKeyboardButton("Help", callback_data="help"),
         InlineKeyboardButton("About", callback_data="about")],
    ])


MENU = main_menu()


def thread_store(context: ContextTypes.DEFAULT_TYPE) -> dict:
    return context.user_data.setdefault("threads", {})


def active_thread(context: ContextTypes.DEFAULT_TYPE) -> dict:
    threads = thread_store(context)
    thread_id = context.user_data.get("active_thread")
    if thread_id not in threads:
        thread_id = "general"
        threads.setdefault(thread_id, {"title": "General", "history": []})
        context.user_data["active_thread"] = thread_id
    return threads[thread_id]


def threads_keyboard(context: ContextTypes.DEFAULT_TYPE) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton("＋ New Thread", callback_data="thread_new")]]
    for thread_id, item in thread_store(context).items():
        rows.append([InlineKeyboardButton(
            ("✓ " if thread_id == context.user_data.get("active_thread") else "") + item["title"][:40],
            callback_data="thread_open:" + thread_id,
        )])
    return InlineKeyboardMarkup(rows)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data["awaiting_prompt"] = False
    await update.effective_message.reply_text(
        "Welcome to Obbo256 Bot!\n\n"
        "Your general-purpose AI assistant. Create separate threads for different topics. "
        "Use /threads to manage your conversations.",
        reply_markup=MENU,
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text(
        "How to use Obbo256 Bot:\n"
        "• Tap Ask AI, then send your question.\n"
        "• Follow-up questions use recent conversation context.\n"
        "• Use /newthread to start a separate topic thread.\n"
        "• Use /threads to switch between your threads.\n"
        "• Use /rename Your title to rename the active thread.\n"
        "• Use /deletethread to delete the active thread.\n"
        "• Use /forget to clear history in all threads.\n"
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


async def new_thread(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    import uuid
    threads = thread_store(context)
    thread_id = uuid.uuid4().hex[:8]
    title = "Thread " + str(len(threads) + 1)
    threads[thread_id] = {"title": title, "history": []}
    context.user_data["active_thread"] = thread_id
    await update.effective_message.reply_text(
        "✅ " + title + " created and opened.\n\n"
        "This thread is ready. Send your first message now, and I'll keep "
        "the conversation in this topic.\n\n"
        "To switch topics, use /threads.",
        reply_markup=threads_keyboard(context),
    )


async def list_threads(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not thread_store(context):
        thread_store(context)["general"] = {"title": "General", "history": []}
        context.user_data["active_thread"] = "general"
    await update.effective_message.reply_text(
        "Your conversations. Select one to open it:",
        reply_markup=threads_keyboard(context),
    )


async def rename_thread(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    title = " ".join(context.args).strip()
    if not title:
        await update.effective_message.reply_text("Usage: /rename Your new title")
        return
    active_thread(context)["title"] = title[:60]
    await update.effective_message.reply_text(
        "Active thread renamed to: " + title[:60], reply_markup=threads_keyboard(context)
    )


async def delete_thread(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    threads = thread_store(context)
    current = context.user_data.get("active_thread", "general")
    if current in threads:
        del threads[current]
    if not threads:
        threads["general"] = {"title": "General", "history": []}
    context.user_data["active_thread"] = next(iter(threads))
    await update.effective_message.reply_text(
        "The active thread has been deleted. Switched to "
        + threads[context.user_data["active_thread"]]["title"] + ".",
        reply_markup=threads_keyboard(context),
    )


async def forget_history(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    for item in thread_store(context).values():
        item["history"] = []
    context.user_data["awaiting_prompt"] = False
    await update.effective_message.reply_text(
        "Conversation history in all your threads has been cleared.",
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
            "Send a message to chat with the AI. Commands: /start, /help, /about, "
            "/newthread, /threads, /rename, /deletethread, /forget, /cancel.",
            reply_markup=MENU,
        )
    elif query.data == "about":
        await query.message.reply_text(
            "Obbo256 Bot is an independent, general-purpose Telegram AI assistant.",
            reply_markup=MENU,
        )
    elif query.data == "thread_new":
        import uuid
        threads = thread_store(context)
        thread_id = uuid.uuid4().hex[:8]
        title = "Thread " + str(len(threads) + 1)
        threads[thread_id] = {"title": title, "history": []}
        context.user_data["active_thread"] = thread_id
        await query.message.reply_text(
            "✅ " + title + " created and opened.\n\n"
            "This thread is ready. Send your first message now, and I'll keep "
            "the conversation in this topic.\n\n"
            "To switch topics, use /threads.",
            reply_markup=threads_keyboard(context),
        )
    elif query.data == "thread_list":
        if not thread_store(context):
            thread_store(context)["general"] = {"title": "General", "history": []}
            context.user_data["active_thread"] = "general"
        await query.message.reply_text("Choose a conversation to open:",
                                       reply_markup=threads_keyboard(context))
    elif query.data.startswith("thread_open:"):
        thread_id = query.data.split(":", 1)[1]
        if thread_id in thread_store(context):
            context.user_data["active_thread"] = thread_id
            await query.message.reply_text(
                "Opened: " + thread_store(context)[thread_id]["title"],
                reply_markup=MENU,
            )
        else:
            await query.message.reply_text("That thread is no longer available.")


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

    history = active_thread(context)["history"]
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
        active_thread(context)["history"] = history[-MAX_HISTORY_MESSAGES:]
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
    app.add_handler(CommandHandler("newthread", new_thread))
    app.add_handler(CommandHandler("threads", list_threads))
    app.add_handler(CommandHandler("rename", rename_thread))
    app.add_handler(CommandHandler("deletethread", delete_thread))
    app.add_handler(CommandHandler("forget", forget_history))
    app.add_handler(CallbackQueryHandler(menu_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, ask_ai))

    logger.info("Obbo256 Bot is starting.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
