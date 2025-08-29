import logging
from typing import Any

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, CallbackQueryHandler, filters
import requests
from datetime import datetime, timedelta

# ----------------------------
# Логирование
# ----------------------------
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

BOT_TOKEN = "8468354751:AAGkLjQFa0HHgZEe_H8QzoLH6D8uQ1NMIM0"  # Твой токен

# ----------------------------
# Команды /start и /help
# ----------------------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_name = update.effective_user.first_name
    welcome_text = f"""🌟 Привет, {user_name}!

Напиши город, и я покажу погоду.  

Примеры:
• Харьков
• завтра Харьков
• послезавтра Киев
• неделя Львов
"""
    await update.message.reply_text(welcome_text)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    help_text = """
Просто напиши город или:
• завтра [город]
• послезавтра [город]
• неделя [город]
"""
    await update.message.reply_text(help_text)


# ----------------------------
# Получение списка городов через Open-Meteo
# ----------------------------
def get_city_options(city_name):
    try:
        url = f"https://geocoding-api.open-meteo.com/v1/search?name={city_name}&count=5&language=ru"
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        data = response.json()
        if "results" in data:
            return data["results"]
        return []
    except Exception as e:
        print(f"Ошибка при получении городов: {e}")
        return []


# ----------------------------
# Получение прогноза через Open-Meteo
# ----------------------------
def get_forecast(lat, lon):
    try:
        url = f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&daily=temperature_2m_max,temperature_2m_min,precipitation_sum,weathercode&timezone=Europe/Kiev"
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        print(f"Ошибка при получении прогноза: {e}")
        return None


# ----------------------------
# Преобразуем код погоды в описание
# ----------------------------
def weather_description(code):
    mapping = {
        0: "Ясно",
        1: "Малооблачно",
        2: "Облачно",
        3: "Пасмурно",
        45: "Туман",
        48: "Ледяной туман",
        51: "Легкая морось",
        53: "Умеренная морось",
        55: "Сильная морось",
        61: "Небольшой дождь",
        63: "Умеренный дождь",
        65: "Сильный дождь",
        71: "Небольшой снег",
        73: "Умеренный снег",
        75: "Сильный снег",
        95: "Гроза",
        96: "Гроза с градом",
        99: "Сильная гроза"
    }
    return mapping.get(code, "Неизвестно")


# ----------------------------
# Форматируем прогноз на день
# ----------------------------
def format_daily_weather(daily_data, index):
    if index >= len(daily_data["time"]):
        return "❌ Нет данных для этого дня"

    date = daily_data["time"][index]
    temp_max = daily_data["temperature_2m_max"][index]
    temp_min = daily_data["temperature_2m_min"][index]
    precip = daily_data["precipitation_sum"][index]
    code = daily_data["weathercode"][index]
    description = weather_description(code)

    # Форматируем дату красивее
    date_obj = datetime.strptime(date, "%Y-%m-%d")
    formatted_date = date_obj.strftime("%d.%m.%Y")

    return f"📅 {formatted_date}:\n🌡 {int(temp_min)}°C...{int(temp_max)}°C\n💧 Осадки: {precip} мм\n☁️ {description}\n"


# ----------------------------
# Обработка текстовых сообщений
# ----------------------------
async def text_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.lower().strip()
    forecast_type = "today"
    city_name = text

    if text.startswith("завтра "):
        forecast_type = "tomorrow"
        city_name = text.replace("завтра ", "").strip()
    elif text.startswith("послезавтра "):
        forecast_type = "day_after"
        city_name = text.replace("послезавтра ", "").strip()
    elif text.startswith("неделя "):
        forecast_type = "week"
        city_name = text.replace("неделя ", "").strip()

    await update.message.reply_text(f"🔍 Ищу {city_name}...")

    cities = get_city_options(city_name)
    if not cities:
        await update.message.reply_text("❌ Город не найден. Попробуй другое название.")
        return

    if len(cities) == 1:
        city = cities[0]
        lat = city["latitude"]
        lon = city["longitude"]
        await send_forecast(update, forecast_type, lat, lon, city["name"])
    else:

# Показываем кнопки для выбора города
     buttons = []

    for i, c in enumerate(cities[:5]):  # Максимум 5 городов
        country = c.get('country', '')
        admin = c.get('admin1', '')
        title = f"{c['name']}"
        if admin:
            title += f", {admin}"
        if country:
            title += f" ({country})"
        buttons.append([InlineKeyboardButton(title, callback_data=f"{i}|{forecast_type}|{city_name}")])

    markup = InlineKeyboardMarkup(buttons)
    await update.message.reply_text("🏙 Найдено несколько городов. Выберите нужный:", reply_markup=markup)

# ----------------------------
# Обработка нажатий на кнопки
# ----------------------------
async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    try:
        data = query.data.split("|")
        index = int(data[0])
        forecast_type = data[1]
        city_name = data[2]

        cities = get_city_options(city_name)
        if not cities or index >= len(cities):
            await query.edit_message_text("❌ Ошибка выбора города.")
            return

        city = cities[index]
        lat = city["latitude"]
        lon = city["longitude"]
        await send_forecast(query, forecast_type, lat, lon, city["name"])
    except Exception as e:
        await query.edit_message_text("❌ Произошла ошибка. Попробуйте снова.")
        print(f"Ошибка в callback: {e}")


# ----------------------------
# Отправка прогноза
# ----------------------------
async def send_forecast(update_or_query, forecast_type, lat, lon, city_name):
    try:
        data = get_forecast(lat, lon)
        if not data or "daily" not in data:
            error_msg = "❌ Не удалось получить прогноз погоды. Попробуйте позже."
            if hasattr(update_or_query, "message"):
                await update_or_query.message.reply_text(error_msg)
            else:
                await update_or_query.edit_message_text(error_msg)
            return

        daily = data["daily"]

        if forecast_type == "today":
            msg = f"🌤 Погода в {city_name} сегодня:\n\n" + format_daily_weather(daily, 0)
        elif forecast_type == "tomorrow":
            msg = f"🌤 Погода в {city_name} завтра:\n\n" + format_daily_weather(daily, 1)
        elif forecast_type == "day_after":
            msg = f"🌤 Погода в {city_name} послезавтра:\n\n" + format_daily_weather(daily, 2)
        elif forecast_type == "week":
            msg = f"🌤 Прогноз на неделю для {city_name}:\n\n"
            for i in range(min(7, len(daily["time"]))):
                msg += format_daily_weather(daily, i) + "\n"
        else:
            msg = "❌ Неизвестный тип прогноза."

        if hasattr(update_or_query, "message"):
            await update_or_query.message.reply_text(msg)
        else:
            await update_or_query.edit_message_text(msg)

    except Exception as e:
        error_msg = "❌ Произошла ошибка при получении прогноза."
        if hasattr(update_or_query, "message"):
            await update_or_query.message.reply_text(error_msg)
        else:
            await update_or_query.edit_message_text(error_msg)
        print(f"Ошибка в send_forecast: {e}")


# ----------------------------
# Основная функция
# ----------------------------
def main():
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_message))
    app.add_handler(CallbackQueryHandler(button_callback))

    print("🚀 Запускаем погодного бота...")
    print("✅ Бот запущен! Нажми Ctrl+C для остановки")
    app.run_polling()


if __name__ == "__main__":
    main()