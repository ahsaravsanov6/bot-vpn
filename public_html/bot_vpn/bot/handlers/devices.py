"""
bot/handlers/devices.py — Обработчики раздела «Мои устройства».

Содержит:
- Просмотр списка устройств (с проверкой подписки)
- Добавление нового устройства (FSM — ожидаем название)
- Удаление устройства с подтверждением

FSM состояния:
  DeviceStates.waiting_for_device_name — ожидаем ввод названия устройства
"""

import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from bot.keyboards.keyboards import (
    back_to_main_keyboard,
    confirm_delete_device_keyboard,
    devices_menu_keyboard,
    devices_remove_keyboard,
    main_menu_keyboard,
)
from bot.services.api_client import BackendAPIError, api_client
from bot.services.subscription_guard import require_subscription

logger = logging.getLogger(__name__)

router = Router(name="devices")


# ── FSM состояния ─────────────────────────────────────────────────────────────

class DeviceStates(StatesGroup):
    """Состояния для диалога добавления устройства."""
    waiting_for_device_name = State()


# ── Главное меню устройств ────────────────────────────────────────────────────

@router.message(F.text == "📱 Мои устройства")
async def handle_devices_menu(message: Message) -> None:
    """
    Показывает список устройств и меню управления.
    Требует активную подписку.
    """
    if not await require_subscription(message):
        return

    user = message.from_user
    if not user:
        return

    try:
        data = await api_client.get_devices(telegram_id=user.id)

        devices = data.get("devices", [])
        devices_count = data.get("devices_count", 0)
        max_devices = data.get("max_devices", 3)

        if devices:
            devices_list = "\n".join(
                f"  {i + 1}. 📱 {d['device_name']}"
                for i, d in enumerate(devices)
            )
        else:
            devices_list = "  <i>Устройства не добавлены</i>"

        text = (
            f"📱 <b>Мои устройства</b>\n\n"
            f"<b>Зарегистрировано:</b> {devices_count} / {max_devices}\n\n"
            f"{devices_list}\n\n"
            f"Выберите действие:"
        )

    except BackendAPIError as exc:
        logger.error("API error getting devices for user %d: %s", user.id, exc)
        text = f"⚠️ Ошибка загрузки устройств.\n\n<code>{exc.detail}</code>"
    except Exception as exc:
        logger.error("Error in devices menu for user %d: %s", user.id, exc, exc_info=True)
        text = "⚠️ Произошла ошибка. Попробуйте позже."

    await message.answer(
        text=text,
        reply_markup=devices_menu_keyboard(),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "devices:back")
async def callback_devices_back(callback: CallbackQuery, state: FSMContext) -> None:
    """Возврат в меню устройств."""
    await state.clear()
    await callback.answer()

    user = callback.from_user
    if not user:
        return

    try:
        data = await api_client.get_devices(telegram_id=user.id)
        devices = data.get("devices", [])
        devices_count = data.get("devices_count", 0)
        max_devices = data.get("max_devices", 3)

        if devices:
            devices_list = "\n".join(
                f"  {i + 1}. 📱 {d['device_name']}"
                for i, d in enumerate(devices)
            )
        else:
            devices_list = "  <i>Устройства не добавлены</i>"

        text = (
            f"📱 <b>Мои устройства</b>\n\n"
            f"<b>Зарегистрировано:</b> {devices_count} / {max_devices}\n\n"
            f"{devices_list}\n\n"
            f"Выберите действие:"
        )
    except Exception:
        text = "📱 <b>Мои устройства</b>\n\nВыберите действие:"

    await callback.message.edit_text(
        text=text,
        reply_markup=devices_menu_keyboard(),
        parse_mode="HTML",
    )


# ── Добавление устройства ─────────────────────────────────────────────────────

@router.callback_query(F.data == "devices:add")
async def callback_add_device_start(callback: CallbackQuery, state: FSMContext) -> None:
    """Начинает диалог добавления устройства — переходит в FSM состояние."""
    await callback.answer()

    if callback.message:
        await callback.message.edit_text(
            text=(
                "➕ <b>Добавление устройства</b>\n\n"
                "Введите название устройства.\n\n"
                "Примеры:\n"
                "  • iPhone 15 Pro\n"
                "  • MacBook Air M3\n"
                "  • Windows ноутбук\n"
                "  • Samsung Galaxy S24\n\n"
                "Или нажмите /cancel для отмены."
            ),
            reply_markup=None,
            parse_mode="HTML",
        )

    await state.set_state(DeviceStates.waiting_for_device_name)


@router.message(DeviceStates.waiting_for_device_name, F.text == "/cancel")
async def cancel_add_device(message: Message, state: FSMContext) -> None:
    """Отмена добавления устройства."""
    await state.clear()
    await message.answer(
        text="❌ Добавление устройства отменено.",
        reply_markup=main_menu_keyboard(),
    )


@router.message(DeviceStates.waiting_for_device_name, F.text)
async def process_device_name(message: Message, state: FSMContext) -> None:
    """
    Получает название устройства от пользователя и добавляет его.
    """
    user = message.from_user
    if not user:
        return

    device_name = message.text.strip() if message.text else ""

    # Валидация
    if not device_name:
        await message.answer("❌ Название не может быть пустым. Введите название устройства:")
        return

    if len(device_name) > 128:
        await message.answer(
            f"❌ Название слишком длинное ({len(device_name)} символов). Максимум 128 символов.\n"
            "Введите более короткое название:"
        )
        return

    try:
        data = await api_client.add_device(
            telegram_id=user.id,
            device_name=device_name,
        )

        if not data.get("success"):
            msg = data.get("message", "Неизвестная ошибка")
            await message.answer(
                text=f"❌ <b>Ошибка добавления</b>\n\n{msg}",
                reply_markup=devices_menu_keyboard(),
                parse_mode="HTML",
            )
        else:
            await message.answer(
                text=(
                    f"✅ <b>Устройство добавлено!</b>\n\n"
                    f"📱 <b>{device_name}</b>\n\n"
                    f"Теперь вы можете использовать VPN на этом устройстве."
                ),
                reply_markup=devices_menu_keyboard(),
                parse_mode="HTML",
            )
            logger.info("Device '%s' added for user %d", device_name, user.id)

    except BackendAPIError as exc:
        logger.error("API error adding device for user %d: %s", user.id, exc)
        await message.answer(
            text=f"⚠️ Ошибка сервера: {exc.detail}",
            reply_markup=devices_menu_keyboard(),
            parse_mode="HTML",
        )
    except Exception as exc:
        logger.error("Unexpected error adding device for user %d: %s", user.id, exc, exc_info=True)
        await message.answer(
            text="⚠️ Произошла ошибка. Попробуйте позже.",
            reply_markup=devices_menu_keyboard(),
        )

    await state.clear()


# ── Удаление устройства ───────────────────────────────────────────────────────

@router.callback_query(F.data == "devices:remove_list")
async def callback_remove_list(callback: CallbackQuery) -> None:
    """
    Показывает список устройств для удаления.
    """
    await callback.answer()

    user = callback.from_user
    if not user:
        return

    try:
        data = await api_client.get_devices(telegram_id=user.id)
        devices = data.get("devices", [])

        if not devices:
            await callback.message.edit_text(
                text="📭 <b>Нет устройств для удаления</b>\n\nСначала добавьте устройство.",
                reply_markup=devices_menu_keyboard(),
                parse_mode="HTML",
            )
            return

        await callback.message.edit_text(
            text=(
                "🗑 <b>Удаление устройства</b>\n\n"
                "Выберите устройство для удаления:"
            ),
            reply_markup=devices_remove_keyboard(devices),
            parse_mode="HTML",
        )

    except BackendAPIError as exc:
        logger.error("API error getting devices for removal, user %d: %s", user.id, exc)
        await callback.message.edit_text(
            text=f"⚠️ Ошибка загрузки устройств: {exc.detail}",
            reply_markup=devices_menu_keyboard(),
        )


@router.callback_query(F.data.startswith("devices:delete:"))
async def callback_delete_confirm(callback: CallbackQuery) -> None:
    """Запрашивает подтверждение удаления устройства."""
    await callback.answer()

    device_id = int(callback.data.split(":")[-1])

    if callback.message:
        await callback.message.edit_text(
            text=(
                "⚠️ <b>Подтверждение удаления</b>\n\n"
                "Вы уверены, что хотите удалить это устройство?\n\n"
                "VPN на этом устройстве перестанет работать, пока вы не добавите его заново."
            ),
            reply_markup=confirm_delete_device_keyboard(device_id),
            parse_mode="HTML",
        )


@router.callback_query(F.data.startswith("devices:confirm_delete:"))
async def callback_do_delete(callback: CallbackQuery) -> None:
    """Выполняет удаление устройства после подтверждения."""
    await callback.answer("🗑 Удаляю устройство...")

    user = callback.from_user
    if not user:
        return

    device_id = int(callback.data.split(":")[-1])

    try:
        data = await api_client.remove_device(
            telegram_id=user.id,
            device_id=device_id,
        )

        if not data.get("success"):
            await callback.message.edit_text(
                text=f"❌ Ошибка удаления: {data.get('message', 'Неизвестная ошибка')}",
                reply_markup=devices_menu_keyboard(),
                parse_mode="HTML",
            )
            return

        await callback.message.edit_text(
            text=(
                f"✅ <b>Устройство удалено</b>\n\n"
                f"{data.get('message', '')}"
            ),
            reply_markup=devices_menu_keyboard(),
            parse_mode="HTML",
        )

        logger.info("Device %d removed for user %d", device_id, user.id)

    except BackendAPIError as exc:
        logger.error("API error removing device %d for user %d: %s", device_id, user.id, exc)
        await callback.message.edit_text(
            text=f"⚠️ Ошибка сервера: {exc.detail}",
            reply_markup=devices_menu_keyboard(),
        )
    except Exception as exc:
        logger.error(
            "Unexpected error removing device %d for user %d: %s",
            device_id,
            user.id,
            exc,
            exc_info=True,
        )
        await callback.message.edit_text(
            text="⚠️ Произошла ошибка. Попробуйте позже.",
            reply_markup=devices_menu_keyboard(),
        )
