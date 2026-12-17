from app.routers.auth import router as auth_router
from app.routers.branches import router as branches_router
from app.routers.machines import router as machines_router
from app.routers.orders import router as orders_router
from app.routers.inventory import router as inventory_router
from app.routers.forecast import router as forecast_router
from app.routers.upload import router as upload_router
from app.routers.system import router as system_router
from app.routers.history import router as history_router

__all__ = [
    "auth_router",
    "branches_router",
    "machines_router",
    "orders_router",
    "inventory_router",
    "forecast_router",
    "upload_router",
    "system_router",
    "history_router",
]
