"""Task nền tạo bằng `asyncio.create_task` TRONG request, chạy database SAU khi request đóng.

Vì sao có file này. `asyncio.create_task` sao chép contextvars, nên task thấy
store request-scoped của request sinh ra nó — kể cả khi request đã đóng và
`SqlUnitOfWork.on_request_end` đã chạy. Trước bản 0.4.1, task resolve lại đúng
UnitOfWork đó, nó mở một connection + transaction MỚI mà không ai commit hay
đóng nữa:

- lệnh ghi của task mất (không bao giờ commit);
- connection rò tới khi GC cắt, log: "The garbage collector is trying to clean
  up non-checked-in connection ...".

Gặp thật ở một app: lưu cấu hình -> service gọi `create_task(sync())` -> đồng bộ
đọc/ghi database sau khi request trả về -> mỗi lần lưu rò một connection.

`@worker` đã tự cắt request scope (`detach_request_scope`, xem
test_ghi_du_lieu_tu_worker.py); file này chốt ca task tự tạo trong code.
Mọi phép kiểm đọc bằng một kết nối sqlite KHÁC (`tren_dia`).
"""

from __future__ import annotations

import asyncio
import gc
import importlib.util
import sqlite3
import time
import uuid
import warnings
from dataclasses import dataclass, field
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from fastapi_modular import Entity, entity, injectable
from fastapi_modular.core.clock import utcnow
from fastapi_modular.core.config import (
    DatabaseSettings,
    KafkaSettings,
    MqttSettings,
    RabbitSettings,
    RedisSettings,
    Settings,
    WebSocketSettings,
)
from fastapi_modular.core.controller import build_router, controller, post
from fastapi_modular.core.guards import Principal, current_principal
from fastapi_modular.factory import create_app
from fastapi_modular.infrastructure.database import Repository

CO_SQLITE = importlib.util.find_spec("aiosqlite") is not None
pytestmark = pytest.mark.skipif(not CO_SQLITE, reason="cần aiosqlite")

DB_PATH = ""
KET_QUA: dict[str, object] = {}
TASKS: set[asyncio.Task] = set()


@entity(name="tsr_rows")
@dataclass(slots=True)
class TsrRow(Entity):
    id: str
    created_at: datetime = field(default_factory=utcnow)


def tren_dia() -> list[str]:
    """Đọc bằng kết nối KHÁC — chỉ thấy thứ đã COMMIT."""
    conn = sqlite3.connect(DB_PATH)
    try:
        return sorted(r[0] for r in conn.execute("SELECT id FROM tsr_rows"))
    finally:
        conn.close()


@injectable
class TsrService:
    def __init__(self, repo: Repository[TsrRow]) -> None:
        self._repo = repo

    async def ghi_sau(self, id_: str) -> None:
        await asyncio.sleep(0.1)          # request đã trả về và đóng scope
        await self._repo.save(TsrRow(id=id_))
        KET_QUA["da-ghi"] = True

    async def doc_principal_sau(self) -> None:
        await asyncio.sleep(0.1)
        KET_QUA["principal"] = current_principal()


@controller(prefix="/tsr")
class TsrController:
    def __init__(self, service: TsrService) -> None:
        self._service = service

    @post("/ghi")
    async def ghi(self, id_: str) -> dict:
        await self._service._repo.find()  # request cũng dùng database: UnitOfWork đã mở
        task = asyncio.create_task(self._service.ghi_sau(id_))
        TASKS.add(task)
        task.add_done_callback(TASKS.discard)
        return {"ok": True}

    @post("/principal")
    async def principal(self) -> dict:
        task = asyncio.create_task(self._service.doc_principal_sau())
        TASKS.add(task)
        task.add_done_callback(TASKS.discard)
        return {"ok": True}


@pytest.fixture
def client(tmp_path):
    global DB_PATH
    DB_PATH = str(tmp_path / f"{uuid.uuid4().hex}.db")
    KET_QUA.clear()
    settings = Settings(
        APP_ENV="local",
        APP_DEBUG=True,
        APP_DB=DatabaseSettings(driver="sqlite", dsn=f"sqlite+aiosqlite:///{DB_PATH}"),
        APP_RABBITMQ=RabbitSettings(enabled=False),
        APP_REDIS=RedisSettings(enabled=False),
        APP_MQTT=MqttSettings(enabled=False),
        APP_KAFKA=KafkaSettings(enabled=False),
        APP_WS=WebSocketSettings(adapter="local"),
    )
    app = create_app(settings, package="tests")
    app.include_router(build_router(TsrController), prefix="/api")
    with TestClient(app) as client:
        yield client


def cho(moc: str, han: float = 5.0) -> None:
    bat_dau = time.monotonic()
    while moc not in KET_QUA and time.monotonic() - bat_dau < han:
        time.sleep(0.01)
    assert moc in KET_QUA, f"task không tới được mốc {moc!r}"


def test_task_tao_trong_request_ghi_sau_khi_request_dong_thi_toi_dia(client):
    with warnings.catch_warnings(record=True) as canh_bao:
        warnings.simplefilter("always")
        assert client.post("/api/tsr/ghi", params={"id_": "t1"}).status_code == 200
        cho("da-ghi")
        bat_dau = time.monotonic()
        while tren_dia() != ["t1"] and time.monotonic() - bat_dau < 5:
            time.sleep(0.01)
        gc.collect()
    assert tren_dia() == ["t1"], "lệnh ghi của task nền phải được commit"
    ro = [str(w.message) for w in canh_bao if "non-checked-in connection" in str(w.message)]
    assert ro == [], f"connection rò: {ro}"


def test_task_van_doc_duoc_principal_cua_request_da_dong(client):
    """Chỉ provider có `on_request_end` bị cắt; Principal vẫn đọc được như trước."""
    assert client.post("/api/tsr/principal").status_code == 200
    cho("principal")
    assert isinstance(KET_QUA["principal"], Principal)
