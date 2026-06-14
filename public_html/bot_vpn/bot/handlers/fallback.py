"""
bot/handlers/fallback.py — Обработчики «краевых» сценариев.

Покрывает ситуации, когда пользователь двигается по боту
«не в том порядке»:

  1. Любое неизвестное текстовое сообщение вне FSM
     → подсказка с главным меню

  2. /cancel вне FSM состояния
     → мягкое «нечего отменять»

  3. Пользователь вводит текст во время FSM-диалога добавления
     устройства, но присылает кнопку главного меню вместо названия
     → очищаем FSM, выполняем нужное действие

  4. Попытка открыть VPN / устройства без подписки
     → редирект с подсказкой купить подписку
     (проверка встроена в существующие хэндлеры через хелпер)

Подключение в main.py — ПОСЛЕДНИМ, после всех остальных роутеров:
    dp.include_router(fallback_router)
"""

import logging

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from bot.keyboards.keyboards import buy_subscription_keyboard, main_menu_keyboard
from bot.services.api_client import BackendAPIError, api_client

logger = logging.getLogger(__name__)

router = Router(name="fallback")


# ── /cancel вне FSM ───────────────────────────────────────────────────────────

@router.message(Command("cancel"))
async def cmd_cancel_no_state(message: Message, state: FSMContext) -> None:
    """
    Пользователь прислал /cancel, когда нет активного диалога.
    Просто возвращаем в меню — без паники.
    """
    current = await state.get_state()
    if current is None:
        await message.answer(
            text="ℹ️ Нет активного действия, которое можно отменить.\n\nВыберите раздел:",
            reply_markup=main_menu_keyboard(),
        )
    else:
        # На случай если /cancel пришёл в состоянии, которое не обработано
        # своим хэндлером — очищаем и возвращаем в меню
        await state.clear()
        await message.answer(
            text="❌ Действие отменено.",
            reply_markup=main_menu_keyboard(),
        )


# ── Кнопки главного меню во время FSM-диалога ─────────────────────────────────
#
# Когда бот ждёт от пользователя название устройства (FSM),
# а он вместо этого нажимает кнопку главного меню — нужно очистить
# FSM и обработать нажатие нормально. Без этого бот «завис» бы
# и продолжал ждать название устройства.
#
# Перехватываем ВСЕ кнопки главного меню при любом активном FSM-состоянии.

MAIN_MENU_BUTTONS = {
    "🔑 Мой VPN",
    "👤 Личный кабинет",
    "💳 Купить подписку",
    "📱 Мои устройства",
    "❓ Инструкция",
    "🆘 Поддержка",
}


@router.message(F.text.in_(MAIN_MENU_BUTTONS))
async def handle_menu_button_during_fsm(message: Message, state: FSMContext) -> None:
    """
    Пользователь нажал кнопку главного меню пока был активен FSM-диалог.

    Этот хэндлер сработает ТОЛЬКО если основные роутеры не перехватили
    сообщение — то есть когда активно FSM-состояние и основной хэндлер
    кнопки не зарегистрирован под фильтром состояния.

    Очищаем FSM и мягко перенаправляем с объяснением.
    """
    current_state = await state.get_state()
    if current_state:
        await state.clear()
        await message.answer(
            text=(
                "↩️ Действие отменено — вы перешли в другой раздел.\n\n"
                "Если хотели добавить устройство, вернитесь в 📱 <b>Мои устройства</b>."
            ),
            parse_mode="HTML",
            reply_markup=main_menu_keyboard(),
        )
        # Даём aiogram возможность передать сообщение дальше в нужный роутер,
        # но поскольку мы уже ответили — достаточно просто не блокировать.
        # Следующий хэндлер для этой кнопки сработает в той же цепочке,
        # если роутеры подключены через include_router с propagate=True.
        #
        # Если хотите полный редирект — можно сделать message.bot.send_message(...)
        # и воспроизвести логику нужного раздела здесь. Но чаще достаточно
        # просто сбросить состояние — пользователь нажмёт кнопку ещё раз.


# ── Неизвестный текст (catch-all) ─────────────────────────────────────────────

@router.message(F.text)
async def handle_unknown_text(message: Message, state: FSMContext) -> None:
    """
    Любое текстовое сообщение, которое не перехватил ни один другой хэндлер.

    Сценарии:
    - Пользователь написал что-то случайное
    - Пользователь написал команду, которой нет
    - Пользователь не знает, что делать

    Не ругаемся — просто мягко возвращаем в меню.
    """
    current_state = await state.get_state()

    if current_state:
        # Мы в FSM — скорее всего ждём ввода (название устройства и т.п.)
        # Этот кейс должен обрабатываться в конкретном FSM-хэндлере,
        # но на всякий случай — мягкая подсказка.
        await message.answer(
            text=(
                "❓ Не понял ввод. Если хотите отменить — нажмите /cancel.\n\n"
                "Или введите нужное значение."
            ),
        )
        return

    # Не в FSM — просто непонятное сообщение
    text = message.text or ""

    # Проверяем: вдруг это команда, которую мы не знаем
    if text.startswith("/"):
        await message.answer(
            text=(
                f"❓ Команда <code>{text}</code> не найдена.\n\n"
                "Используйте меню ниже:"
            ),
            parse_mode="HTML",
            reply_markup=main_menu_keyboard(),
        )
    else:
        await message.answer(
            text=(
                "🤷 Не могу обработать это сообщение.\n\n"
                "Воспользуйтесь кнопками меню:"
            ),
            reply_markup=main_menu_keyboard(),
        )


# ── Неизвестный callback (устаревшие кнопки) ─────────────────────────────────

from aiogram.types import CallbackQuery


@router.callback_query()
async def handle_unknown_callback(callback: CallbackQuery) -> None:
    """
    Callback, который не обработал ни один роутер.

    Чаще всего это «протухшие» кнопки из старых сообщений —
    например, если бот перезапустился и FSM-состояние сбросилось,
    а пользователь нажал кнопку из давнего сообщения.
    """
    await callback.answer(
        text="⏳ Эта кнопка устарела. Пожалуйста, начните заново.",
        show_alert=True,
    )
    logger.debug("Unknown callback from user %d: %s", callback.from_user.id, callback.data)
