from fastapi import APIRouter
from app.api.routes import health, tasks, admin

# 创建总路由
apiRouter = APIRouter()

# 注册子路由
apiRouter.include_router(health.router)
apiRouter.include_router(tasks.router)
apiRouter.include_router(admin.router)

__all__ = [
    "apiRouter",
]
