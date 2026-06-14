"""
bot/handlers/start.py — Обработчики команды /start и главного меню.

Регистрирует пользователя при первом входе через Backend API.
Показывает главное меню.
"""

import logging

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, Message

from bot.keyboards.keyboards import back_to_main_keyboard, main_menu_keyboard
from bot.services.api_client import BackendAPIError, api_client

logger = logging.getLogger(__name__)

router = Router(name="start")


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    """
    Обработчик команды /start.

    1. Регистрирует пользователя через Backend API (или подтверждает существование)
    2. Показывает приветственное сообщение и главное меню
    """
    user = message.from_user
    if not user:
        return

    try:
        result = await api_client.register_user(
            telegram_id=user.id,
            username=user.username,
            first_name=user.first_name,
        )

        is_new = result.get("is_new", False)
        logger.info(
            "User %s (id=%d) — %s",
            user.username or user.first_name,
            user.id,
            "registered" if is_new else "returned",
        )

        if is_new:
            greeting = (
                f"👋 Добро пожаловать, <b>{user.first_name or 'друг'}</b>!\n\n"
                "Вы зарегистрированы в системе.\n"
                "Для начала работы купите подписку в разделе <b>💳 Купить подписку</b>."
            )
        else:
            greeting = (
                f"👋 С возвращением, <b>{user.first_name or 'друг'}</b>!\n\n"
                "Выберите раздел в меню ниже."
            )

    except BackendAPIError as exc:
        logger.error("Failed to register user %d: %s", user.id, exc)
        greeting = (
            f"👋 Привет, <b>{user.first_name or 'друг'}</b>!\n\n"
            "⚠️ Временная проблема с сервером. Попробуйте позже."
        )
    except Exception as exc:
        logger.error("Unexpected error on /start for user %d: %s", user.id, exc, exc_info=True)
        greeting = "⚠️ Произошла ошибка. Пожалуйста, попробуйте позже."

    await message.answer(
        text=greeting,
        reply_markup=main_menu_keyboard(),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "menu:main")
async def callback_main_menu(callback: CallbackQuery) -> None:
    """Возврат в главное меню по инлайн-кнопке."""
    await callback.answer()

    if callback.message:
        await callback.message.answer(
            text="🏠 <b>Главное меню</b>\n\nВыберите раздел:",
            reply_markup=main_menu_keyboard(),
            parse_mode="HTML",
        )
        # Удаляем инлайн-клавиатуру из предыдущего сообщения
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass  # Сообщение могло уже быть изменено


@router.message(F.text == "❓ Инструкция")
async def handle_instructions(message: Message) -> None:
    """Инструкция по использованию VPN."""
    text = (
        "📖 <b>Инструкция по подключению VPN</b>\n\n"
        "<b>1. Купите подписку</b>\n"
        "   Нажмите 💳 Купить подписку и подтвердите оплату.\n\n"
        "<b>2. Получите конфиг</b>\n"
        "   Перейдите в 🔑 Мой VPN → Получить конфиг.\n"
        "   Вы получите VLESS URI ссылку и QR-код.\n\n"
        "<b>3. Установите приложение</b>\n"
        "   📱 <b>Android:</b> v2rayNG или Hiddify\n"
        "   🍎 <b>iOS:</b> Streisand или Shadowrocket\n"
        "   💻 <b>Windows/Mac:</b> Hiddify или Nekoray\n\n"
        "<b>4. Добавьте конфиг</b>\n"
        "   Скопируйте VLESS ссылку или отсканируйте QR-код в приложении.\n\n"
        "<b>5. Подключитесь</b>\n"
        "   Нажмите кнопку подключения в приложении — готово! ✅\n\n"
        "❓ Возникли проблемы? Обратитесь в 🆘 Поддержку."
    )

    await message.answer(text=text, parse_mode="HTML", reply_markup=main_menu_keyboard())


@router.message(F.text == "🆘 Поддержка")
async def handle_support(message: Message) -> None:
    """Раздел поддержки."""
    text = (
        "🆘 <b>Поддержка</b>\n\n"
        "Если у вас возникли проблемы с VPN, обратитесь к нашей поддержке:\n\n"
        "✉️ @vpn_support_bot\n"
        "📧 support@vpn-example.com\n\n"
        "Мы отвечаем в рабочее время: Пн-Пт, 10:00–19:00 МСК.\n\n"
        "🕐 Среднее время ответа: 30 минут."
    )

    await message.answer(
        text=text,
        parse_mode="HTML",
        reply_markup=back_to_main_keyboard(),
    )