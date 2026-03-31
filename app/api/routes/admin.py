from fastapi import APIRouter
from typing import Any
from datetime import datetime

from app.config import settings
from app.repositories import TopicHistoryChromaRepository
from app.tasks import getScheduler

router = APIRouter(prefix="/admin", tags=["管理接口"])


@router.get("/config")
async def getConfig() -> dict[str, Any]:
    """
    获取当前配置（脱敏）
    
    Returns:
        配置信息
    """
    return {
        "discourseBaseUrl": settings.discourseBaseUrl,
        "discourseApiUsername": settings.discourseApiUsername,
        "agentDryRun": settings.agentDryRun,
        "ruleEngineEnabled": settings.ruleEngineEnabled,
        "apiHost": settings.apiHost,
        "apiPort": settings.apiPort,
        "logLevel": settings.logLevel,
    }


@router.get("/history/stats")
async def getHistoryStats() -> dict[str, Any]:
    """
    获取话题历史统计
    
    Returns:
        统计信息
    """
    repo = TopicHistoryChromaRepository(
        persistDir=settings.topicHistoryPersistDir,
        collectionName=settings.topicHistoryCollectionName,
    )
    
    count = await repo.count()
    
    return {
        "totalTopics": count,
        "persistDir": settings.topicHistoryPersistDir,
        "collectionName": settings.topicHistoryCollectionName,
    }


@router.delete("/history/clear")
async def clearHistory() -> dict[str, Any]:
    """
    清空话题历史
    
    Returns:
        操作结果
    """
    repo = TopicHistoryChromaRepository(
        persistDir=settings.topicHistoryPersistDir,
        collectionName=settings.topicHistoryCollectionName,
    )
    
    await repo.clear()
    
    return {
        "status": "success",
        "message": "话题历史已清空",
        "timestamp": datetime.now().isoformat(),
    }


@router.post("/history/check-duplicate")
async def checkDuplicate(title: str, threshold: float = 0.85) -> dict[str, Any]:
    """
    检查话题是否重复
    
    Args:
        title: 待检测的标题
        threshold: 相似度阈值
        
    Returns:
        检测结果
    """
    repo = TopicHistoryChromaRepository(
        persistDir=settings.topicHistoryPersistDir,
        collectionName=settings.topicHistoryCollectionName,
    )
    
    isDuplicate = await repo.isDuplicate(title, threshold)
    
    return {
        "title": title,
        "isDuplicate": isDuplicate,
        "threshold": threshold,
        "timestamp": datetime.now().isoformat(),
    }


# ============================================================
# 调度器管理接口
# ============================================================


@router.get("/scheduler/jobs")
async def getScheduledJobs() -> dict[str, Any]:
    """
    获取所有定时任务
    
    Returns:
        任务列表
    """
    scheduler = getScheduler()
    jobs = scheduler.getJobs()
    
    return {
        "count": len(jobs),
        "jobs": jobs,
        "isRunning": scheduler.isRunning,
    }


@router.post("/scheduler/start")
async def startScheduler() -> dict[str, Any]:
    """
    启动调度器
    
    Returns:
        操作结果
    """
    scheduler = getScheduler()
    
    if scheduler.isRunning:
        return {
            "status": "already_running",
            "message": "调度器已在运行中",
        }
    
    scheduler.start()
    
    return {
        "status": "started",
        "message": "调度器已启动",
        "timestamp": datetime.now().isoformat(),
    }


@router.post("/scheduler/stop")
async def stopScheduler() -> dict[str, Any]:
    """
    停止调度器
    """
    scheduler = getScheduler()
    
    if not scheduler.isRunning:
        return {
            "status": "already_stopped",
            "message": "调度器已停止",
        }
    
    scheduler.stop()
    
    return {
        "status": "stopped",
        "message": "调度器已停止",
        "timestamp": datetime.now().isoformat(),
    }


@router.post("/scheduler/run-now")
async def runWorkflowNow() -> dict[str, Any]:
    """
    立即执行一次工作流
    
    Returns:
        执行结果
    """
    scheduler = getScheduler()
    result = await scheduler.runAgentWorkflow()
    
    return {
        "status": "completed",
        "result": result,
        "timestamp": datetime.now().isoformat(),
    }
