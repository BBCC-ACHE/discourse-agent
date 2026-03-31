"""
Discourse Agent 主入口

FastAPI 应用启动入口，支持：
- API 路由
- 定时任务调度
- Docker 容器部署

运行方式：
    uvicorn app.main:app --host 0.0.0.0 --port 8000
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.api import apiRouter
from app.tasks import getScheduler


# 配置日志
def setupLogging() -> None:
    """配置日志格式"""
    logging.basicConfig(
        level=getattr(logging, settings.logLevel.upper()),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


# 应用生命周期管理
@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    应用生命周期管理
    
    启动时：初始化资源
    关闭时：清理资源
    """
    # 启动时初始化
    setupLogging()
    logger = logging.getLogger("main")
    logger.info(f"Discourse Agent 启动中...")
    logger.info(f"Discourse 地址: {settings.discourseBaseUrl}")
    logger.info(f"Dry Run 模式: {settings.agentDryRun}")
    
    # 初始化 Discourse 连接检查
    from app.services.discourse import DiscourseClient, DiscourseConfig
    try:
        config = DiscourseConfig(
            baseUrl=settings.discourseBaseUrl,
            apiKey=settings.discourseApiKey,
            apiUsername=settings.discourseApiUsername,
        )
        async with DiscourseClient(config) as client:
            health = await client.healthCheck()
            if health.get("ok"):
                logger.info("Discourse 连接成功")
            else:
                logger.warning(f"Discourse 连接异常: {health}")
    except Exception as e:
        logger.warning(f"Discourse 连接检查失败: {e}")
    
    # 启动定时任务调度器
    scheduler = getScheduler()
    scheduler.start()
    logger.info("定时任务调度器已启动")
    
    yield
    
    # 关闭时清理
    scheduler.stop()
    logger.info("Discourse Agent 关闭中...")


# 创建 FastAPI 应用
app = FastAPI(
    title="Discourse Agent API",
    description="Discourse 社区智能体管理系统",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# 配置 CORS 中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册 API 路由
app.include_router(apiRouter)


# 根路径
@app.get("/")
async def root() -> dict:
    """
    根路径
    
    Returns:
        服务信息
    """
    return {
        "service": "discourse-agent",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
    }


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "app.main:app",
        host=settings.apiHost,
        port=settings.apiPort,
        reload=settings.apiDebug,
    )
