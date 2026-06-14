from fastapi import FastAPI, Depends, HTTPException, Header, Body
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from typing import Optional
import logging

from database import get_db, User, Device
from config import settings
from xui_service import xui_client

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("backend")

app = FastAPI(title="VPN Bot Backend API")

# --- Middleware для проверки API-KEY ---
# Этот заголовок должен быть в каждом запросе от бота
async def verify_api_key(x_api_key: str = Header(...)):
    if x_api_key != settings.API_KEY:
        logger.warning(f"Unauthorized access attempt with key: {x_api_key}")
        raise HTTPException(status_code=403, detail="Invalid API Key")
    return x_api_key

# --- Эндпоинты пользователей ---

@app.post("/users/register", dependencies=[Depends(verify_api_key)])
async def register(data: dict = Body(...), db: Session = Depends(get_db)):
    """Регистрация пользователя в БД"""
    tid = data.get("telegram_id")
    if not tid:
        raise HTTPException(status_code=400, detail="telegram_id is required")
        
    user = db.query(User).filter(User.telegram_id == tid).first()
    
    if not user:
        user = User(
            telegram_id=tid, 
            username=data.get("username"), 
            first_name=data.get("first_name")
        )
        db.add(user)
        db.commit()
        logger.info(f"User {tid} registered in DB")
        return {"success": True, "is_new": True}
    
    return {"success": True, "is_new": False}

@app.get("/users/account/{telegram_id}", dependencies=[Depends(verify_api_key)])
async def get_account(telegram_id: int, db: Session = Depends(get_db)):
    """Информация о профиле и подписке"""
    user = db.query(User).filter(User.telegram_id == telegram_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    devices_count = len(user.devices)
    
    # Логика статуса подписки
    status = "none"
    if user.subscription_expires_at:
        status = "active" if user.subscription_expires_at > datetime.now() else "expired"
    
    return {
        "username": user.username or user.first_name,
        "subscription_status": status,
        "subscription_expires_at": user.subscription_expires_at.isoformat() if user.subscription_expires_at else None,
        "devices_count": devices_count,
        "max_devices": 3 # Лимит устройств
    }

# --- Эндпоинты подписки ---

@app.post("/subscription/buy", dependencies=[Depends(verify_api_key)])
async def buy_sub(data: dict = Body(...), db: Session = Depends(get_db)):
    """Активация подписки и создание аккаунта в VPN"""
    tid = data.get("telegram_id")
    user = db.query(User).filter(User.telegram_id == tid).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # ИМИТАЦИЯ ОПЛАТЫ: В реальности здесь должен быть Webhook от платежки
    # Активируем подписку на 30 дней
    user.is_active = True
    user.subscription_expires_at = datetime.now() + timedelta(days=30)
    db.commit()

    # Создаем пользователя в 3X-UI
    vpn_data = await xui_client.create_user(tid)
    
    if not vpn_data.get("success"):
        logger.error(f"Failed to create VPN user in panel for {tid}: {vpn_data.get('message')}")
        # Мы не отменяем покупку в БД, так как пользователь может получить конфиг позже
        return {
            "success": True, 
            "expires_at": user.subscription_expires_at.isoformat(),
            "vpn_account_created": False,
            "message": "Подписка активирована, но возникла задержка с созданием VPN-ключа. Попробуйте получить конфиг через минуту."
        }
    
    return {
        "success": True, 
        "expires_at": user.subscription_expires_at.isoformat(),
        "vpn_account_created": True,
        "message": "Подписка успешно активирована!"
    }

# --- Эндпоинты VPN ---

@app.get("/vpn/config/{telegram_id}", dependencies=[Depends(verify_api_key)])
async def get_config(telegram_id: int, db: Session = Depends(get_db)):
    """Выдача РЕАЛЬНОЙ ссылки на VPN с проверкой подписки"""
    user = db.query(User).filter(User.telegram_id == telegram_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Проверка активности подписки
    is_active = user.is_active and (user.subscription_expires_at and user.subscription_expires_at > datetime.now())
    
    if not is_active:
        return {"success": False, "message": "Нет активной подписки или срок её действия истёк"}
    
    # 1. Пытаемся найти уже существующего пользователя в панели
    vpn = await xui_client.get_user_config(telegram_id)
    
    # 2. Если в панели его нет (например, ошибка при покупке), создаем сейчас
    if not vpn.get("success"):
        logger.info(f"User {telegram_id} not found in panel, creating now...")
        vpn = await xui_client.create_user(telegram_id)

    if not vpn.get("success"):
        return vpn

    config_link = vpn.get("config", "")
    user_uuid = vpn.get("uuid", "")

    return {
        "success": True,
        "uuid": user_uuid,
        "config_text": config_link,
        "qr_code_url": f"https://api.qrserver.com/v1/create-qr-code/?size=300x300&data={config_link}",
    }

@app.post("/vpn/regenerate", dependencies=[Depends(verify_api_key)])
async def regenerate(data: dict = Body(...)):
    """Перегенерация UUID пользователя"""
    tid = data.get("telegram_id")
    if not tid:
        raise HTTPException(status_code=400, detail="telegram_id is required")
    
    res = await xui_client.regenerate_user(tid)
    return res

@app.get("/vpn/status/{telegram_id}", dependencies=[Depends(verify_api_key)])
async def vpn_status(telegram_id: int):
    """Получение реального трафика из панели"""
    res = await xui_client.get_status(telegram_id)
    return {"success": True, **res}

# --- Эндпоинты устройств ---

@app.get("/devices/{telegram_id}", dependencies=[Depends(verify_api_key)])
async def get_devices(telegram_id: int, db: Session = Depends(get_db)):
    """Список привязанных устройств"""
    user = db.query(User).filter(User.telegram_id == telegram_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
        
    devices = [{"id": d.id, "device_name": d.device_name} for d in user.devices]
    return {
        "success": True, 
        "devices": devices, 
        "devices_count": len(devices), 
        "max_devices": 3
    }

@app.post("/devices/add", dependencies=[Depends(verify_api_key)])
async def add_device(data: dict = Body(...), db: Session = Depends(get_db)):
    """Добавление нового устройства"""
    tid = data.get("telegram_id")
    name = data.get("device_name")
    user = db.query(User).filter(User.telegram_id == tid).first()
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    if len(user.devices) >= 3:
        return {"success": False, "message": "Достигнут лимит устройств (3)"}
    
    new_device = Device(user_id=tid, device_name=name)
    db.add(new_device)
    db.commit()
    return {"success": True, "message": f"Устройство {name} добавлено"}

@app.delete("/devices/remove", dependencies=[Depends(verify_api_key)])
async def remove_device(data: dict = Body(...), db: Session = Depends(get_db)):
    """Удаление устройства"""
    did = data.get("device_id")
    device = db.query(Device).filter(Device.id == did).first()
    if not device:
        return {"success": False, "message": "Устройство не найдено"}
    
    db.delete(device)
    db.commit()
    return {"success": True, "message": "Устройство успешно удалено"}

# --- Информационный эндпоинт ---
@app.get("/")
async def root():
    return {"status": "VPN Backend is running", "docs": "/docs"}
