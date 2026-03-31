from fastapi import APIRouter
from datetime import datetime
from typing import Any

router = APIRouter(tags=["健康检查"])


@router.get("/health")
async def healthCheck() -> dict[str, Any]:
    """
    健康检查接口
    
    Returns:
        服务健康状态
    """
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "service": "discourse-agent",
    }


@router.get("/ready")
async def readinessCheck() -> dict[str, Any]:
    """
    就绪检查接口
    
    Returns:
        服务就绪状态
    """
    # TODO: 检查 Discourse 连接、Chroma 连接等
    return {
        "status": "ready",
        "timestamp": datetime.now().isoformat(),
        "checks": {
            "discourse": "unknown",
            "chroma": "unknown",
        },
    }
