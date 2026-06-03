import sys
import os
import json
import asyncio
from pathlib import Path
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes

root_dir = Path(__file__).resolve().parent.parent.parent
if str(root_dir) not in sys.path:
    sys.path.append(str(root_dir))

CONFIG_PATH = root_dir / "config" / "settings.json"

def is_allowed(update: Update, config: dict) -> bool:
    user_id = update.effective_user.id if update.effective_user else None
    username = update.effective_user.username if update.effective_user else None
    chat_id = update.effective_chat.id if update.effective_chat else None
    
    blacklist = config.get("blacklist", [])
    whitelist = config.get("whitelist", [])
    
    # Check blacklist first (Overrides everything)
    for entity in [user_id, username, chat_id]:
        if entity is not None and entity in blacklist:
            return False
            
    # Check whitelist
    for entity in [user_id, username, chat_id]:
        if entity is not None and entity in whitelist:
            return True
            
    return False

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            config = json.load(f)
    except Exception:
        return
        
    if not is_allowed(update, config):
        return
        
    user_text = update.message.text
    if not user_text:
        return
        
    dispatcher = context.bot_data.get('dispatcher')
    if not dispatcher:
        return
        
    # Route through dispatcher
    response = await dispatcher.process(user_text)
    
    if response:
        # Send response unmodified
        # Telegram max message length is 4096.
        if len(response) > 4096:
            for i in range(0, len(response), 4096):
                await update.message.reply_text(response[i:i+4096])
        else:
            await update.message.reply_text(response)

async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            config = json.load(f)
    except Exception:
        return
        
    if not is_allowed(update, config):
        return
        
    dispatcher = context.bot_data.get('dispatcher')
    if not dispatcher:
        return

    # Acknowledge receipt
    status_msg = await update.message.reply_text("👁️ Analyzing image...")
    
    try:
        # Get highest resolution photo or document image
        if update.message.photo:
            file_id = update.message.photo[-1].file_id
        elif update.message.document:
            file_id = update.message.document.file_id
        else:
            return
            
        new_file = await context.bot.get_file(file_id)
        
        # Ensure temp dir exists
        temp_dir = root_dir / "temp_vision"
        temp_dir.mkdir(exist_ok=True)
        
        # Download
        file_ext = ".jpg"
        if update.message.document and update.message.document.file_name:
            import os
            _, file_ext = os.path.splitext(update.message.document.file_name)
            
        file_path = temp_dir / f"{file_id}{file_ext}"
        await new_file.download_to_drive(file_path)
        
        # Analyze using Vision Engine
        # Run in a thread to prevent blocking the async event loop
        from vision.vision_engine import vision_engine
        result = await asyncio.to_thread(vision_engine.analyze_image, str(file_path), update.message.caption)
        
        # Delete local file after processing
        try:
            file_path.unlink()
        except Exception:
            pass

        # Send response to user
        await status_msg.edit_text(result)
        
        # Forward to dispatcher so HELM remembers the context
        context_prompt = f"[System Notice: User uploaded an image. Vision Engine Analysis:]\n{result}"
        await dispatcher.process(context_prompt)
        
    except Exception as e:
        await status_msg.edit_text(f"❌ Error analyzing image: {str(e)}")

def start_telegram_bot(token: str, dispatcher):
    print("Starting Telegram bot...")
    application = ApplicationBuilder().token(token).build()
    
    # Store dispatcher in bot_data
    application.bot_data['dispatcher'] = dispatcher
    
    message_handler = MessageHandler(filters.TEXT & (~filters.COMMAND), handle_message)
    command_handler = MessageHandler(filters.COMMAND, handle_message) 
    photo_handler = MessageHandler(filters.PHOTO | filters.Document.IMAGE, handle_photo)
    
    application.add_handler(message_handler)
    application.add_handler(command_handler)
    application.add_handler(photo_handler)
    
    print("Telegram bot is running! Press Ctrl+C to stop.")
    application.run_polling()
