"""
bot/handlers/subscription.py — Обработчики раздела «Купить подписку».

Отображает информацию о подписке, цену и кнопку оплаты.
При подтверждении — отправляет запрос на покупку в Backend API.
"""

import logging
from datetime import datetime

from aiogram import F, Router
from aiogram.types import CallbackQuery, Message

from bot.keyboards.keyboards import back_to_main_keyboard, buy_subscription_keyboard, main_menu_keyboard
from bot.services.api_client import BackendAPIError, api_client
from config import settings

logger = logging.getLogger(__name__)

router = Router(name="subscription")


@router.message(F.text == "💳 Купить подписку")
async def handle_buy_subscription(message: Message) -> None:
    """
    Отображает предложение подписки с ценой.
    Пользователь нажимает «Оплатить» для подтверждения.
    """
    text = (
        f"💳 <b>Покупка подписки</b>\n\n"
        f"📦 <b>VPN Подписка — {settings.SUBSCRIPTION_DAYS} дней</b>\n\n"
        f"✅ Неограниченный трафик\n"
        f"✅ До {settings.DEFAULT_MAX_DEVICES} устройств одновременно\n"
        f"✅ Высокая скорость\n"
        f"✅ Серверы в разных странах\n"
        f"✅ Поддержка VLESS/Xray протокола\n\n"
        f"💰 <b>Стоимость:</b> {settings.SUBSCRIPTION_PRICE:.0f} ₽\n\n"
        f"Нажмите <b>✅ Оплатить</b> для активации подписки."
    )

    await message.answer(
        text=text,
        reply_markup=buy_subscription_keyboard(),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "subscription:confirm")
async def callback_confirm_payment(callback: CallbackQuery) -> None:
    """
    Обрабатывает подтверждение оплаты.

    Отправляет запрос в Backend API, который:
    1. Проводит платёж через billing_service
    2. Создаёт/продлевает подписку
    3. Создаёт VPN аккаунт если нужно
    """
    await callback.answer("🔄 Обрабатываю платёж...")

    user = callback.from_user
    if not user:
        return

    # Редактируем сообщение — показываем прелоадер
    if callback.message:
        await callback.message.edit_text(
            text="⏳ <b>Обработка платежа...</b>\n\nПожалуйста, подождите.",
            parse_mode="HTML",
        )

    try:
        data = await api_client.buy_subscription(telegram_id=user.id)

        if not data.get("success"):
            msg = data.get("message", "Неизвестная ошибка")
            await callback.message.edit_text(
                text=(
                    f"❌ <b>Ошибка оплаты</b>\n\n"
                    f"{msg}\n\n"
                    f"Попробуйте ещё раз или обратитесь в поддержку."
                ),
                reply_markup=back_to_main_keyboard(),
                parse_mode="HTML",
            )
            return

        expires_at_raw = data.get("expires_at", "")
        vpn_created = data.get("vpn_account_created", False)

        # Форматируем дату
        try:
            dt = datetime.fromisoformat(expires_at_raw)
            expires_str = dt.strftime("%d.%m.%Y %H:%M")
        except (ValueError, TypeError):
            expires_str = expires_at_raw or "неизвестно"

        extra = ""
        if vpn_created:
            extra = "\n\n🎉 <b>VPN аккаунт создан!</b>\nПерейдите в «🔑 Мой VPN» → «Получить конфиг»."
        else:
            extra = "\n\n♻️ Ваш VPN аккаунт <b>восстановлен</b>.\nПерейдите в «🔑 Мой VPN» для управления."

        await callback.message.edit_text(
            text=(
                f"✅ <b>Подписка активирована!</b>\n\n"
                f"📅 <b>Действует до:</b> {expires_str}\n"
                f"📱 <b>Устройств:</b> до {settings.DEFAULT_MAX_DEVICES}"
                f"{extra}"
            ),
            reply_markup=back_to_main_keyboard(),
            parse_mode="HTML",
        )

        logger.info(
            "Subscription purchased by user %d, expires %s",
            user.id,
            expires_at_raw,
        )

    except BackendAPIError as exc:
        logger.error("API error buying subscription for user %d: %s", user.id, exc)

        if exc.status_code == 404:
            error_text = "❌ Пользователь не найден. Отправьте /start и попробуйте снова."
        else:
            error_text = f"⚠️ Ошибка сервера ({exc.status_code}).\n\n<code>{exc.detail}</code>"

        await callback.message.edit_text(
            text=error_text,
            reply_markup=back_to_main_keyboard(),
            parse_mode="HTML",
        )
    except Exception as exc:
        logger.error(
            "Unexpected error buying subscription for user %d: %s",
            user.id,
            exc,
            exc_info=True,
        )
        await callback.message.edit_text(
            text="⚠️ Произошла ошибка при обработке платежа. Попробуйте позже.",
            reply_markup=back_to_main_keyboard(),
        )