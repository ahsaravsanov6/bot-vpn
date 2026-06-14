# Файл: config.py
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field

class Settings(BaseSettings):
    """
    Настройки бота. 
    Pydantic автоматически загрузит эти значения из файла .env
    """
    
    # --- Секретные ключи (Обязательно должны быть в .env) ---
    BOT_TOKEN: str = Field(description="Токен бота из BotFather")
    API_KEY: str = Field(description="Секретный ключ для доступа к Backend API")
    backend_url: str = Field(description="URL вашего бэкенда (например, https://api.vpn.com)")

    # --- Настройки подписки (Можно менять в .env или оставить по умолчанию) ---
    SUBSCRIPTION_PRICE: float = 500.0       # Цена подписки
    SUBSCRIPTION_DAYS: int = 30             # Срок подписки в днях
    DEFAULT_MAX_DEVICES: int = 3            # Макс. кол-во устройств по умолчанию

    # Настройка для автоматического чтения файла .env
    model_config = SettingsConfigDict(
        env_file=".env", 
        env_file_encoding="utf-8",
        extra="ignore" # Игнорировать лишние переменные в .env файле
    )

# Создаем единственный экземпляр настроек для всего приложения
settings = Settings()
