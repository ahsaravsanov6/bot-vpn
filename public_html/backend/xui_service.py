import httpx
import logging
import uuid
from bs4 import BeautifulSoup
from urllib.parse import urlparse
from config import settings

logger = logging.getLogger(__name__)


class XUIClient:
    """
    Stable 3X-UI client (clients-based API)
    """

    def __init__(self):
        self.base_url = settings.XUI_BASE_URL.rstrip("/")
        self.username = settings.XUI_USERNAME
        self.password = settings.XUI_PASSWORD

        self._cookies = None
        self._csrf = None

    # ---------------------------
    # AUTH
    # ---------------------------
    async def _auth(self):
        if self._cookies:
            return self._cookies

        headers = {
            "User-Agent": "Mozilla/5.0",
            "Accept": "text/html,application/xhtml+xml",
        }

        async with httpx.AsyncClient(
            headers=headers,
            verify=False,
            follow_redirects=True
        ) as client:

            r = await client.get(self.base_url)
            r.raise_for_status()

            soup = BeautifulSoup(r.text, "html.parser")
            tag = soup.find("meta", {"name": "csrf-token"})
            if not tag:
                raise Exception("CSRF token not found")

            self._csrf = tag.get("content")

            login_headers = {
                **headers,
                "x-csrf-token": self._csrf,
                "Content-Type": "application/x-www-form-urlencoded",
            }

            r = await client.post(
                f"{self.base_url}/login",
                data={"username": self.username, "password": self.password},
                headers=login_headers
            )

            if r.status_code not in (200, 302):
                raise Exception(f"Login failed: {r.text}")

            self._cookies = dict(client.cookies)
            return self._cookies

    # ---------------------------
    # REQUEST LAYER
    # ---------------------------
    async def _request(self, method: str, path: str, json_data=None):
        cookies = await self._auth()

        headers = {
            "User-Agent": "Mozilla/5.0",
            "Accept": "application/json",
            "X-Requested-With": "XMLHttpRequest",
        }

        if method.upper() != "GET" and self._csrf:
            headers["x-csrf-token"] = self._csrf

        async with httpx.AsyncClient(
            cookies=cookies,
            headers=headers,
            verify=False,
            follow_redirects=True
        ) as client:

            r = await client.request(
                method,
                f"{self.base_url}{path}",
                json=json_data,
                timeout=20
            )

            r.raise_for_status()
            return r.json()

    # ---------------------------
    # GET VLESS LINK VIA subId
    # ---------------------------
    async def _get_link_by_sub_id(self, sub_id: str) -> str | None:
        """
        Получает готовую VLESS-ссылку с сервера по subId клиента.
        Сервер сам формирует правильные Reality-параметры.
        """
        res = await self._request("GET", f"/panel/api/clients/subLinks/{sub_id}")

        obj = res.get("obj")
        if not obj or not isinstance(obj, list) or len(obj) == 0:
            logger.warning(f"subLinks returned empty for subId={sub_id}")
            return None

        return obj[0]

    # ---------------------------
    # PARSE CLIENT FROM GET RESPONSE
    # ---------------------------
    def _parse_client(self, res: dict) -> dict | None:
        """Извлекает dict клиента из ответа GET /clients/get/{email}"""
        obj = res.get("obj")
        if not obj:
            return None
        # Новый формат: obj = {"client": {...}, "inboundIds": [...]}
        if isinstance(obj, dict) and "client" in obj:
            return obj["client"]
        # Старый формат: obj = {...} напрямую
        if isinstance(obj, dict):
            return obj
        return None

    # ---------------------------
    # CREATE USER
    # ---------------------------
    async def create_user(self, telegram_id: int):
        email = f"user_{telegram_id}"
        sub_id = str(uuid.uuid4()).replace("-", "")[:16]

        payload = {
            "client": {
                "flow": "xtls-rprx-vision",
                "email": email,
                "subId": sub_id,
                "limitIp": 3,
                "totalGB": 0,
                "expiryTime": 0,
                "tgId": telegram_id,
                "enable": True
            },
            "inboundIds": [settings.XUI_INBOUND_ID]
        }

        res = await self._request("POST", "/panel/api/clients/add", payload)
        if not res.get("success"):
            return {"success": False, "message": res}

        # Читаем клиента с сервера — единственный источник истины
        client_res = await self._request("GET", f"/panel/api/clients/get/{email}")
        if not client_res.get("success"):
            return {"success": False, "message": "Client created but failed to retrieve"}

        client = self._parse_client(client_res)
        if not client:
            return {"success": False, "message": "Invalid client data after create"}

        real_uuid = client.get("uuid") or client.get("id")
        real_sub_id = client.get("subId") or sub_id

        if not real_uuid:
            return {"success": False, "message": "Server did not return UUID"}

        # Берём ссылку с сервера
        config_link = await self._get_link_by_sub_id(real_sub_id)
        if not config_link:
            logger.warning(f"subLinks empty for new user {telegram_id}, falling back to manual link")
            config_link = self._build_link_fallback(real_uuid)

        return {
            "success": True,
            "uuid": real_uuid,
            "config": config_link,
        }

    # ---------------------------
    # GET CLIENT CONFIG
    # ---------------------------
    async def get_user_config(self, telegram_id: int):
        email = f"user_{telegram_id}"
        res = await self._request("GET", f"/panel/api/clients/get/{email}")

        if not res.get("success"):
            return {"success": False, "message": "not found"}

        client = self._parse_client(res)
        if not client:
            return {"success": False, "message": "not found"}

        user_uuid = client.get("uuid") or client.get("id")
        sub_id = client.get("subId")

        if not user_uuid:
            return {"success": False, "message": "uuid field not found"}

        # Берём ссылку с сервера
        config_link = None
        if sub_id:
            config_link = await self._get_link_by_sub_id(sub_id)

        if not config_link:
            logger.warning(f"subLinks empty for user {telegram_id}, falling back to manual link")
            config_link = self._build_link_fallback(user_uuid)

        return {
            "success": True,
            "uuid": user_uuid,
            "email": client.get("email", email),
            "config": config_link
        }

    # ---------------------------
    # REGENERATE UUID
    # ---------------------------
    async def regenerate_user(self, telegram_id: int):
        # Сначала читаем текущего клиента
        user = await self.get_user_config(telegram_id)
        if not user["success"]:
            return user

        email = f"user_{telegram_id}"
        new_uuid = str(uuid.uuid4())

        payload = {
            "uuid": new_uuid,
            "flow": "xtls-rprx-vision",
            "email": email,
            "limitIp": 3,
            "totalGB": 0,
            "expiryTime": 0,
            "tgId": telegram_id,
            "enable": True
        }

        res = await self._request("POST", f"/panel/api/clients/update/{email}", payload)
        if not res.get("success"):
            return {"success": False, "message": res}

        # Перечитываем — берём актуальный UUID и ссылку с сервера
        updated = await self.get_user_config(telegram_id)
        if not updated["success"]:
            return {"success": False, "message": "UUID updated but failed to re-read client"}

        return {
            "success": True,
            "new_uuid": updated["uuid"],
            "config": updated["config"]
        }

    # ---------------------------
    # FALLBACK LINK BUILDER
    # Используется только если subLinks вернул пустой массив
    # ---------------------------
    def _build_link_fallback(self, uuid_str: str) -> str:
        parsed = urlparse(self.base_url)
        domain = parsed.hostname

        return (
            f"vless://{uuid_str}@{domain}:{settings.XUI_PORT}"
            f"?type=tcp"
            f"&security=reality"
            f"&sni={settings.XUI_SNI}"
            f"&fp=chrome"
            f"&pbk={settings.XUI_PUBLIC_KEY}"
            f"&sid={settings.XUI_SHORT_ID}"
            f"&flow=xtls-rprx-vision"
            f"#MyVPN"
        )


xui_client = XUIClient()