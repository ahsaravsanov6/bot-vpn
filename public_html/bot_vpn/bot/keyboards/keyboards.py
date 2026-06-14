"""
bot/keyboards/keyboards.py — Клавиатуры (InlineKeyboard и ReplyKeyboard) для бота.

Все кнопки и меню собраны в одном месте для удобства изменения.
"""

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder


# ── Главное меню ──────────────────────────────────────────────────────────────

def main_menu_keyboard() -> ReplyKeyboardMarkup:
    """
    Клавиатура главного меню.

    Отображается после /start и при возврате в меню.
    """
    builder = ReplyKeyboardBuilder()

    builder.row(
        KeyboardButton(text="🔑 Мой VPN"),
        KeyboardButton(text="👤 Личный кабинет"),
    )
    builder.row(
        KeyboardButton(text="💳 Купить подписку"),
        KeyboardButton(text="📱 Мои устройства"),
    )
    builder.row(
        KeyboardButton(text="❓ Инструкция"),
        KeyboardButton(text="🆘 Поддержка"),
    )

    return builder.as_markup(
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Выберите раздел...",
    )


# ── Раздел "Мой VPN" ─────────────────────────────────────────────────────────

def vpn_menu_keyboard() -> InlineKeyboardMarkup:
    """Инлайн-клавиатура раздела 'Мой VPN'."""
    builder = InlineKeyboardBuilder()

    builder.row(InlineKeyboardButton(text="🔑 Получить конфиг", callback_data="vpn:get_config"))
    builder.row(InlineKeyboardButton(text="♻️ Перегенерировать ключ", callback_data="vpn:regenerate"))
    builder.row(InlineKeyboardButton(text="📊 Статус подключения", callback_data="vpn:status"))
    builder.row(InlineKeyboardButton(text="◀️ Главное меню", callback_data="menu:main"))

    return builder.as_markup()


# ── Раздел "Купить подписку" ──────────────────────────────────────────────────

def buy_subscription_keyboard() -> InlineKeyboardMarkup:
    """Инлайн-клавиатура подтверждения покупки подписки."""
    builder = InlineKeyboardBuilder()

    builder.row(InlineKeyboardButton(text="✅ Оплатить", callback_data="subscription:confirm"))
    builder.row(InlineKeyboardButton(text="❌ Отмена", callback_data="menu:main"))

    return builder.as_markup()


# ── Раздел "Мои устройства" ───────────────────────────────────────────────────

def devices_menu_keyboard() -> InlineKeyboardMarkup:
    """Инлайн-клавиатура раздела 'Мои устройства' (основное меню раздела)."""
    builder = InlineKeyboardBuilder()

    builder.row(InlineKeyboardButton(text="➕ Добавить устройство", callback_data="devices:add"))
    builder.row(InlineKeyboardButton(text="🗑 Удалить устройство", callback_data="devices:remove_list"))
    builder.row(InlineKeyboardButton(text="◀️ Главное меню", callback_data="menu:main"))

    return builder.as_markup()


def devices_remove_keyboard(devices: list[dict]) -> InlineKeyboardMarkup:
    """
    Инлайн-клавиатура со списком устройств для удаления.

    Args:
        devices: Список словарей {'id': int, 'device_name': str}
    """
    builder = InlineKeyboardBuilder()

    for device in devices:
        builder.row(
            InlineKeyboardButton(
                text=f"🗑 {device['device_name']}",
                callback_data=f"devices:delete:{device['id']}",
            )
        )

    builder.row(InlineKeyboardButton(text="◀️ Назад", callback_data="devices:back"))

    return builder.as_markup()


def confirm_delete_device_keyboard(device_id: int) -> InlineKeyboardMarkup:
    """Клавиатура подтверждения удаления устройства."""
    builder = InlineKeyboardBuilder()

    builder.row(
        InlineKeyboardButton(
            text="✅ Да, удалить",
            callback_data=f"devices:confirm_delete:{device_id}",
        ),
        InlineKeyboardButton(text="❌ Отмена", callback_data="devices:back"),
    )

    return builder.as_markup()


# ── Кнопка "Назад в меню VPN" ─────────────────────────────────────────────────

def back_to_vpn_keyboard() -> InlineKeyboardMarkup:
    """Кнопка возврата в меню VPN."""
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="◀️ Назад к VPN", callback_data="menu:vpn"))
    return builder.as_markup()


def back_to_main_keyboard() -> InlineKeyboardMarkup:
    """Кнопка возврата в главное меню."""
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="◀️ Главное меню", callback_data="menu:main"))
    return builder.as_markup()


# ── Подтверждение перегенерации ────────────────────────────────────────────────

def confirm_regenerate_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура подтверждения перегенерации ключа."""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="✅ Да, перегенерировать", callback_data="vpn:confirm_regenerate"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="menu:vpn"),
    )
    return builder.as_markup()


# ── Удаление клавиатуры ────────────────────────────────────────────────────────

def remove_keyboard() -> ReplyKeyboardRemove:
    """Удаляет Reply-клавиатуру."""
    return ReplyKeyboardRemove()