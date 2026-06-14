"""
bot/handlers/vpn.py — Обработчики раздела «Мой VPN».

Содержит:
- Показ меню VPN (с проверкой подписки)
- Получение конфига
- Перегенерация ключа (с подтверждением)
- Статус подключения
"""

import logging

from aiogram import F, Router
from aiogram.types import CallbackQuery, Message

from bot.keyboards.keyboards import (
    back_to_vpn_keyboard,
    confirm_regenerate_keyboard,
    main_menu_keyboard,
    vpn_menu_keyboard,
)
from bot.services.api_client import BackendAPIError, api_client
from bot.services.subscription_guard import require_subscription

logger = logging.getLogger(__name__)

router = Router(name="vpn")


@router.message(F.text == "🔑 Мой VPN")
async def handle_vpn_menu(message: Message) -> None:
    """Показывает меню раздела 'Мой VPN'. Требует активную подписку."""
    if not await require_subscription(message):
        return

    await message.answer(
        text=(
            "🔑 <b>Мой VPN</b>\n\n"
            "Выберите действие:"
        ),
        reply_markup=vpn_menu_keyboard(),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "menu:vpn")
async def callback_vpn_menu(callback: CallbackQuery) -> None:
    """Возврат в меню VPN по инлайн-кнопке."""
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            text="🔑 <b>Мой VPN</b>\n\nВыберите действие:",
            reply_markup=vpn_menu_keyboard(),
            parse_mode="HTML",
        )


# ── Получение конфига ─────────────────────────────────────────────────────────

@router.callback_query(F.data == "vpn:get_config")
async def callback_get_config(callback: CallbackQuery) -> None:
    """
    Запрашивает VPN конфигурацию через Backend API и отправляет пользователю.
    """
    await callback.answer("🔄 Загружаю конфигурацию...")

    user = callback.from_user
    if not user:
        return

    try:
        data = await api_client.get_vpn_config(telegram_id=user.id)

        if not data.get("success"):
            msg = data.get("message", "Неизвестная ошибка")
            await callback.message.edit_text(
                text=(
                    f"❌ <b>Конфигурация недоступна</b>\n\n"
                    f"{msg}\n\n"
                    f"💡 Убедитесь, что у вас активная подписка."
                ),
                reply_markup=back_to_vpn_keyboard(),
                parse_mode="HTML",
            )
            return

        config_text = data.get("config_text", "")
        qr_url = data.get("qr_code_url", "")
        uuid_short = data.get("uuid", "")[:8] if data.get("uuid") else "N/A"

        text = (
            f"🔑 <b>Ваша VPN конфигурация</b>\n\n"
            f"🆔 UUID: <code>{uuid_short}...</code>\n\n"
            f"📋 <b>VLESS URI:</b>\n"
            f"<code>{config_text}</code>\n\n"
            f"📱 Скопируйте URI или отсканируйте QR-код в приложении.\n\n"
            f"🔗 <a href=\"{qr_url}\">Открыть QR-код</a>\n\n"
            f"<i>Поддерживаемые приложения: v2rayNG, Hiddify, Streisand, Nekoray</i>"
        )

        await callback.message.edit_text(
            text=text,
            reply_markup=back_to_vpn_keyboard(),
            parse_mode="HTML",
            disable_web_page_preview=True,
        )

        logger.info("VPN config sent to user %d", user.id)

    except BackendAPIError as exc:
        logger.error("API error getting config for user %d: %s", user.id, exc)
        await callback.message.edit_text(
            text=f"⚠️ Ошибка сервера: {exc.detail}",
            reply_markup=back_to_vpn_keyboard(),
            parse_mode="HTML",
        )
    except Exception as exc:
        logger.error("Unexpected error in get_config for user %d: %s", user.id, exc, exc_info=True)
        await callback.message.edit_text(
            text="⚠️ Произошла ошибка. Попробуйте позже.",
            reply_markup=back_to_vpn_keyboard(),
        )


# ── Перегенерация ключа ───────────────────────────────────────────────────────

@router.callback_query(F.data == "vpn:regenerate")
async def callback_regenerate_confirm(callback: CallbackQuery) -> None:
    """Показывает предупреждение перед перегенерацией ключа."""
    await callback.answer()

    if callback.message:
        await callback.message.edit_text(
            text=(
                "♻️ <b>Перегенерация ключа</b>\n\n"
                "⚠️ <b>Внимание!</b> После перегенерации:\n"
                "• Ваш текущий конфиг перестанет работать\n"
                "• Нужно будет заново импортировать конфиг во все приложения\n\n"
                "Вы уверены, что хотите продолжить?"
            ),
            reply_markup=confirm_regenerate_keyboard(),
            parse_mode="HTML",
        )


@router.callback_query(F.data == "vpn:confirm_regenerate")
async def callback_do_regenerate(callback: CallbackQuery) -> None:
    """Выполняет перегенерацию ключа после подтверждения."""
    await callback.answer("🔄 Перегенерирую ключ...")

    user = callback.from_user
    if not user:
        return

    try:
        data = await api_client.regenerate_vpn_key(telegram_id=user.id)

        if not data.get("success"):
            await callback.message.edit_text(
                text=f"❌ Ошибка: {data.get('message', 'Неизвестная ошибка')}",
                reply_markup=back_to_vpn_keyboard(),
                parse_mode="HTML",
            )
            return

        new_uuid_short = data.get("new_uuid", "")[:8] if data.get("new_uuid") else "N/A"

        await callback.message.edit_text(
            text=(
                f"✅ <b>Ключ успешно перегенерирован!</b>\n\n"
                f"🆔 Новый UUID: <code>{new_uuid_short}...</code>\n\n"
                f"Теперь получите новый конфиг через кнопку «🔑 Получить конфиг».\n\n"
                f"⚠️ Старые конфиги больше не работают!"
            ),
            reply_markup=back_to_vpn_keyboard(),
            parse_mode="HTML",
        )

        logger.info("VPN key regenerated for user %d", user.id)

    except BackendAPIError as exc:
        logger.error("API error regenerating key for user %d: %s", user.id, exc)
        await callback.message.edit_text(
            text=f"⚠️ Ошибка сервера: {exc.detail}",
            reply_markup=back_to_vpn_keyboard(),
        )
    except Exception as exc:
        logger.error("Unexpected error regenerating key for user %d: %s", user.id, exc, exc_info=True)
        await callback.message.edit_text(
            text="⚠️ Произошла ошибка. Попробуйте позже.",
            reply_markup=back_to_vpn_keyboard(),
        )


# ── Статус подключения ────────────────────────────────────────────────────────

@router.callback_query(F.data == "vpn:status")
async def callback_vpn_status(callback: CallbackQuery) -> None:
    """Показывает статус VPN подключения пользователя."""
    await callback.answer("🔄 Проверяю статус...")

    user = callback.from_user
    if not user:
        return

    try:
        data = await api_client.get_vpn_status(telegram_id=user.id)

        if not data.get("success"):
            await callback.message.edit_text(
                text=f"❌ {data.get('message', 'Не удалось получить статус')}",
                reply_markup=back_to_vpn_keyboard(),
                parse_mode="HTML",
            )
            return

        is_connected = data.get("is_connected", False)
        is_active = data.get("active", False)
        bytes_sent = data.get("bytes_sent", 0)
        bytes_recv = data.get("bytes_received", 0)
        last_seen = data.get("last_seen") or "никогда"

        def fmt_bytes(b: int) -> str:
            if b < 1024:
                return f"{b} Б"
            elif b < 1024 * 1024:
                return f"{b / 1024:.1f} КБ"
            elif b < 1024 * 1024 * 1024:
                return f"{b / (1024 * 1024):.1f} МБ"
            return f"{b / (1024 * 1024 * 1024):.2f} ГБ"

        conn_icon = "🟢" if is_connected else "🔴"
        acc_status = "✅ Активен" if is_active else "❌ Деактивирован"

        text = (
            f"📊 <b>Статус VPN</b>\n\n"
            f"{conn_icon} <b>Подключение:</b> {'Онлайн' if is_connected else 'Оффлайн'}\n"
            f"🔧 <b>Аккаунт:</b> {acc_status}\n\n"
            f"📤 <b>Отправлено:</b> {fmt_bytes(bytes_sent)}\n"
            f"📥 <b>Получено:</b> {fmt_bytes(bytes_recv)}\n\n"
            f"🕐 <b>Последняя активность:</b> {last_seen}"
        )

        await callback.message.edit_text(
            text=text,
            reply_markup=back_to_vpn_keyboard(),
            parse_mode="HTML",
        )

    except BackendAPIError as exc:
        logger.error("API error getting VPN status for user %d: %s", user.id, exc)
        await callback.message.edit_text(
            text=f"⚠️ Ошибка сервера: {exc.detail}",
            reply_markup=back_to_vpn_keyboard(),
        )
    except Exception as exc:
        logger.error("Unexpected error in vpn_status for user %d: %s", user.id, exc, exc_info=True)
        await callback.message.edit_text(
            text="⚠️ Произошла ошибка. Попробуйте позже.",
            reply_markup=back_to_vpn_keyboard(),
        )
