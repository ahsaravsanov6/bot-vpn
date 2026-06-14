"""
bot/handlers/account.py — Обработчики раздела «Личный кабинет».

Отображает статус подписки, дату окончания, количество устройств.
"""

import logging
from datetime import datetime, timezone

from aiogram import F, Router
from aiogram.types import Message

from bot.keyboards.keyboards import back_to_main_keyboard, main_menu_keyboard
from bot.services.api_client import BackendAPIError, api_client

logger = logging.getLogger(__name__)

router = Router(name="account")


def _format_subscription_status(status: str) -> str:
    """Форматирует статус подписки для отображения."""
    icons = {
        "active": "✅ Активна",
        "inactive": "❌ Неактивна",
        "expired": "⏰ Истекла",
        "none": "➖ Нет подписки",
    }
    return icons.get(status, f"❓ {status}")


def _format_expires_at(expires_at_iso: str | None) -> str:
    """Форматирует дату окончания подписки."""
    if not expires_at_iso:
        return "—"
    try:
        dt = datetime.fromisoformat(expires_at_iso)
        # Приводим к московскому времени (+3)
        return dt.strftime("%d.%m.%Y %H:%M МСК")
    except ValueError:
        return expires_at_iso


@router.message(F.text == "👤 Личный кабинет")
async def handle_account(message: Message) -> None:
    """
    Отображает информацию о личном кабинете пользователя.

    Запрашивает данные из Backend API.
    """
    user = message.from_user
    if not user:
        return

    try:
        data = await api_client.get_account(telegram_id=user.id)

        sub_status = _format_subscription_status(data.get("subscription_status", "none"))
        expires_at = _format_expires_at(data.get("subscription_expires_at"))
        devices_count = data.get("devices_count", 0)
        max_devices = data.get("max_devices", 3)
        username = data.get("username") or data.get("first_name") or "Пользователь"

        # Формируем прогресс-бар устройств
        filled = "🟩" * devices_count
        empty = "⬜" * (max_devices - devices_count)
        devices_bar = filled + empty

        text = (
            f"👤 <b>Личный кабинет</b>\n\n"
            f"👋 <b>{username}</b>\n"
            f"🆔 ID: <code>{user.id}</code>\n\n"
            f"━━━━━━━━━━━━━━━\n"
            f"📋 <b>Подписка:</b> {sub_status}\n"
            f"📅 <b>Действует до:</b> {expires_at}\n\n"
            f"📱 <b>Устройства:</b> {devices_count} / {max_devices}\n"
            f"    {devices_bar}\n"
            f"━━━━━━━━━━━━━━━\n\n"
        )

        if data.get("subscription_status") != "active":
            text += "💡 Для активации VPN купите подписку в разделе <b>💳 Купить подписку</b>."
        else:
            text += "✅ Ваш VPN активен. Перейдите в <b>🔑 Мой VPN</b> для управления."

    except BackendAPIError as exc:
        logger.error("Failed to get account for user %d: %s", user.id, exc)
        if exc.status_code == 404:
            text = (
                "❓ Вы ещё не зарегистрированы.\n"
                "Отправьте команду /start для регистрации."
            )
        else:
            text = f"⚠️ Ошибка загрузки данных. Попробуйте позже.\n\n<code>{exc.detail}</code>"
    except Exception as exc:
        logger.error("Unexpected error in account handler for user %d: %s", user.id, exc, exc_info=True)
        text = "⚠️ Произошла ошибка. Попробуйте позже."

    await message.answer(text=text, parse_mode="HTML", reply_markup=main_menu_keyboard())