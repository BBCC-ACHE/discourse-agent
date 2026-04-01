from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel
from typing import Any, Optional
from datetime import datetime

from app.config import settings
from app.services.discourse import DiscourseClient, DiscourseConfig

router = APIRouter(prefix="/tasks", tags=["任务管理"])


class TaskCreateRequest(BaseModel):
    """任务创建请求"""
    taskType: str  # topic, reply, like
    title: Optional[str] = None
    content: Optional[str] = None
    topicId: Optional[int] = None
    categoryId: Optional[int] = None
    dryRun: Optional[bool] = None


class TaskResponse(BaseModel):
    """任务响应"""
    taskId: str
    taskType: str
    status: str
    message: str
    result: Optional[dict[str, Any]] = None
    createdAt: str


@router.post("/run", response_model=TaskResponse)
async def runTask(
    request: TaskCreateRequest,
    backgroundTasks: BackgroundTasks,
) -> TaskResponse:
    """
    运行单次任务
    
    Args:
        request: 任务请求参数
        backgroundTasks: 后台任务
        
    Returns:
        任务执行结果
    """
    taskId = f"task_{datetime.now().strftime('%Y%m%d%H%M%S')}"
    dryRun = request.dryRun if request.dryRun is not None else settings.agentDryRun
    
    try:
        config = DiscourseConfig(
            baseUrl=settings.discourseBaseUrl,
            apiKey=settings.discourseApiKey,
            apiUsername=settings.discourseApiUsername,
            dryRun=dryRun,
        )
        
        async with DiscourseClient(config) as client:
            if request.taskType == "topic":
                if not request.title or not request.content:
                    raise HTTPException(
                        status_code=400,
                        detail="创建话题需要 title 和 content",
                    )
                
                result = await client.createTopic(
                    title=request.title,
                    raw=request.content,
                    categoryId=request.categoryId,
                )
                
                return TaskResponse(
                    taskId=taskId,
                    taskType=request.taskType,
                    status="completed",
                    message="话题创建成功",
                    result=result,
                    createdAt=datetime.now().isoformat(),
                )
            
            elif request.taskType == "reply":
                if not request.topicId or not request.content:
                    raise HTTPException(
                        status_code=400,
                        detail="回复需要 topicId 和 content",
                    )
                
                result = await client.replyToTopic(
                    topicId=request.topicId,
                    raw=request.content,
                )
                
                return TaskResponse(
                    taskId=taskId,
                    taskType=request.taskType,
                    status="completed",
                    message="回复成功",
                    result=result,
                    createdAt=datetime.now().isoformat(),
                )
            
            elif request.taskType == "like":
                if not request.topicId:
                    raise HTTPException(
                        status_code=400,
                        detail="点赞需要 topicId",
                    )
                
                result = await client.likePost(postId=request.topicId)
                
                return TaskResponse(
                    taskId=taskId,
                    taskType=request.taskType,
                    status="completed",
                    message="点赞成功",
                    result=result,
                    createdAt=datetime.now().isoformat(),
                )
            
            else:
                raise HTTPException(
                    status_code=400,
                    detail=f"不支持的任务类型: {request.taskType}",
                )
                
    except Exception as e:
        return TaskResponse(
            taskId=taskId,
            taskType=request.taskType,
            status="failed",
            message=f"任务执行失败: {str(e)}",
            createdAt=datetime.now().isoformat(),
        )


@router.post("/agent/run")
async def runAgentWorkflow(backgroundTasks: BackgroundTasks) -> dict[str, Any]:
    """
    运行完整的智能体工作流
    
    后台执行完整的 Agent 工作流程：
    1. 监控社区状态
    2. 决策动作
    3. 执行动作
    4. 收集反馈
    
    Args:
        backgroundTasks: FastAPI 后台任务
        
    Returns:
        任务启动确认
    """
    from app.tasks import getScheduler
    
    scheduler = getScheduler()
    
    # 后台执行工作流
    backgroundTasks.add_task(scheduler.runAgentWorkflow)
    
    return {
        "status": "accepted",
        "message": "智能体工作流已启动",
        "timestamp": datetime.now().isoformat(),
    }


@router.get("/topics/recent")
async def getRecentTopics(limit: int = 10) -> dict[str, Any]:
    """
    获取最近的话题列表
    
    Args:
        limit: 最大返回数量
        
    Returns:
        话题列表
    """
    config = DiscourseConfig(
        baseUrl=settings.discourseBaseUrl,
        apiKey=settings.discourseApiKey,
        apiUsername=settings.discourseApiUsername,
    )
    
    async with DiscourseClient(config) as client:
        topics = await client.fetchLatestTopics(limit=limit)
        
        return {
            "count": len(topics),
            "topics": [
                {
                    "topicId": t.topicId,
                    "title": t.title,
                    "replyCount": t.replyCount,
                    "likeCount": t.likeCount,
                    "createdAt": t.createdAt,
                }
                for t in topics
            ],
        }
