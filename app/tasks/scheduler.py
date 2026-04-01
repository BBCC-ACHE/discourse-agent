import logging
import asyncio
from datetime import datetime
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger
from apscheduler.events import EVENT_JOB_EXECUTED, EVENT_JOB_ERROR, JobEvent

from app.config import settings
from app.services.discourse import DiscourseClient, DiscourseConfig
from app.repositories import TopicHistoryChromaRepository
from app.models.domain.topic import TopicHistory
from app.graph.workflow import createWorkflow
from langchain_community.llms import Tongyi


# 常量定义
DEFAULT_INTERVAL_HOURS = 1  # 默认间隔小时数
MAX_TOPICS_PER_RUN = 5  # 每次运行最大话题数


class AgentScheduler:
    """
    智能体定时任务调度器
    
    使用 APScheduler 实现定时执行智能体工作流。
    
    Attributes:
        scheduler: APScheduler 调度器
        logger: 日志记录器
        discourseClient: Discourse API 客户端
        topicHistoryRepo: 话题历史存储
        isRunning: 是否正在运行
    """
    
    def __init__(
        self,
        intervalHours: int = DEFAULT_INTERVAL_HOURS,
    ):
        """
        初始化调度器
        
        Args:
            intervalHours: 调度间隔（小时）
        """
        self.scheduler = AsyncIOScheduler()
        self.logger = logging.getLogger("scheduler")
        self.intervalHours = intervalHours
        self.isRunning = False
        
        # 初始化组件
        self._discourseConfig = DiscourseConfig(
            baseUrl=settings.discourseBaseUrl,
            apiKey=settings.discourseApiKey,
            apiUsername=settings.discourseApiUsername,
            dryRun=settings.agentDryRun,
        )
        
        self._topicHistoryRepo = TopicHistoryChromaRepository(
            persistDir=settings.topicHistoryPersistDir,
            collectionName=settings.topicHistoryCollectionName,
        )
        
        # 注册事件监听
        self.scheduler.add_listener(
            self._onJobExecuted,
            EVENT_JOB_EXECUTED | EVENT_JOB_ERROR,
        )
    
    def _onJobExecuted(self, event: JobEvent) -> None:
        """
        任务执行完成回调
        
        Args:
            event: 任务事件
        """
        if event.exception:
            self.logger.error(
                f"定时任务执行失败: {event.job_id}, "
                f"错误: {event.exception}"
            )
        else:
            self.logger.info(f"定时任务执行成功: {event.job_id}")
    
    async def runAgentWorkflow(self) -> dict:
        """
        执行完整的智能体工作流
        
        使用 LangGraph 编排：监控 -> 决策 -> 执行 -> 反馈
        
        Returns:
            执行结果
        """
        startTime = datetime.now()
        self.logger.info("=" * 50)
        self.logger.info("智能体工作流开始执行")
        self.logger.info(f"时间: {startTime.isoformat()}")
        self.logger.info(f"DryRun 模式: {settings.agentDryRun}")
        self.logger.info("=" * 50)
        
        results = {
            "startTime": startTime.isoformat(),
            "status": "success",
            "actions": [],
            "errors": [],
        }
        
        try:
            # 初始化 LLM 服务
            llmService = None
            if settings.llmApiKey:
                self.logger.info("初始化 DashScope LLM 服务...")
                llmService = Tongyi(
                    model=settings.llmModel,
                    dashscope_api_key=settings.llmApiKey,
                    temperature=0.7,
                )
            
            
            async with DiscourseClient(self._discourseConfig) as client:
                # 初始化话题历史记录服务
                topicHistory = TopicHistoryChromaRepository()
                
                # 创建 LangGraph 工作流
                workflow = createWorkflow(
                    llmService=llmService,
                    discourseClient=client,
                    topicHistory=topicHistory,
                    maxActions=3,
                    maxReplies=2,
                )
                
                # 运行工作流
                self.logger.info("[LangGraph] 启动工作流...")
                finalState = await workflow.run()
                
                # 收集结果
                results["topicsFetched"] = len(finalState.communityState.candidatePosts)
                
                if finalState.decision:
                    decision = finalState.decision
                    results["decision"] = {
                        "createTopic": decision.createTopic is not None,
                        "likesCount": len(decision.likes),
                        "repliesCount": len(decision.replies),
                    }
                
                
                if finalState.executionResult:
                    execResult = finalState.executionResult
                    results["actions"] = [
                        {"type": "like", "count": execResult.likesCount},
                        {"type": "reply", "count": execResult.repliesCount},
                    ]
                    if execResult.createdTopic:
                        results["actions"].append({"type": "create_topic", "result": execResult.createdTopic})
                    results["errors"].extend(execResult.errors)
                
                
                if finalState.errors:
                    results["errors"].extend(finalState.errors)
                
                
                if finalState.status.value == "failed":
                    results["status"] = "failed"
                
                
        except Exception as e:
            self.logger.error(f"工作流执行异常: {e}")
            results["status"] = "failed"
            results["errors"].append(str(e))
        
        endTime = datetime.now()
        duration = (endTime - startTime).total_seconds()
        
        
        results["endTime"] = endTime.isoformat()
        results["durationSeconds"] = duration
        
        self.logger.info("=" * 50)
        self.logger.info(f"工作流执行完成，耗时: {duration:.2f}秒")
        self.logger.info(f"执行动作: {len(results.get('actions', []))} 个")
        if results.get('errors'):
            self.logger.warning(f"错误: {results['errors']}")
        self.logger.info("=" * 50)
        
        return results
    
    async def checkAndCreateTopic(self) -> dict:
        """
        检查并创建话题
        
        Returns:
            执行结果
        """
        self.logger.info("执行话题检查任务...")
        
        results = {
            "action": "check_and_create_topic",
            "timestamp": datetime.now().isoformat(),
        }
        
        try:
            # TODO: 调用 TopicAgent 决策并创建话题
            # TODO: 使用 TopicHistoryRepository 检查重复
            
            results["status"] = "skipped"
            results["reason"] = "暂无新话题需要创建"
            
        except Exception as e:
            self.logger.error(f"话题检查任务失败: {e}")
            results["status"] = "failed"
            results["error"] = str(e)
        
        return results
    
    async def healthCheck(self) -> dict:
        """
        健康检查任务
        
        Returns:
            检查结果
        """
        self.logger.info("执行健康检查...")
        
        checks = {
            "timestamp": datetime.now().isoformat(),
            "discourse": "unknown",
            "chroma": "unknown",
        }
        
        try:
            # 检查 Discourse 连接
            async with DiscourseClient(self._discourseConfig) as client:
                health = await client.healthCheck()
                checks["discourse"] = "healthy" if health.get("ok") else "unhealthy"
        except Exception as e:
            checks["discourse"] = f"error: {str(e)[:50]}"
        
        try:
            # 检查 Chroma 连接
            count = await self._topicHistoryRepo.count()
            checks["chroma"] = f"healthy (count: {count})"
        except Exception as e:
            checks["chroma"] = f"error: {str(e)[:50]}"
        
        self.logger.info(f"健康检查结果: {checks}")
        
        return checks
    
    def start(self) -> None:
        """
        启动调度器
        """
        if self.isRunning:
            self.logger.warning("调度器已在运行中")
            return
        
        self.logger.info(f"启动定时任务调度器，间隔: {self.intervalHours} 小时")
        
        # 添加主工作流任务
        self.scheduler.add_job(
            self.runAgentWorkflow,
            IntervalTrigger(hours=self.intervalHours),
            id="agent_workflow",
            name="智能体工作流",
            replace_existing=True,
        )
        
        # 添加健康检查任务（每30分钟）
        self.scheduler.add_job(
            self.healthCheck,
            IntervalTrigger(minutes=30),
            id="health_check",
            name="健康检查",
            replace_existing=True,
        )
        
        # 启动调度器
        self.scheduler.start()
        self.isRunning = True
        
        self.logger.info("定时任务调度器已启动")
        self._logScheduledJobs()
    
    def stop(self) -> None:
        """
        停止调度器
        """
        if not self.isRunning:
            return
        
        self.logger.info("停止定时任务调度器...")
        self.scheduler.shutdown(wait=True)
        self.isRunning = False
        
        self.logger.info("定时任务调度器已停止")
    
    def addIntervalJob(
        self,
        func,
        jobId: str,
        name: str,
        hours: int = 0,
        minutes: int = 0,
        seconds: int = 0,
    ) -> None:
        """
        添加间隔任务
        
        Args:
            func: 任务函数
            jobId: 任务ID
            name: 任务名称
            hours: 间隔小时数
            minutes: 间隔分钟数
            seconds: 间隔秒数
        """
        self.scheduler.add_job(
            func,
            IntervalTrigger(
                hours=hours,
                minutes=minutes,
                seconds=seconds,
            ),
            id=jobId,
            name=name,
            replace_existing=True,
        )
        
        self.logger.info(f"添加间隔任务: {name} ({jobId})")
    
    def addCronJob(
        self,
        func,
        jobId: str,
        name: str,
        hour: int = 0,
        minute: int = 0,
    ) -> None:
        """
        添加定时任务（cron 表达式）
        
        Args:
            func: 任务函数
            jobId: 任务ID
            name: 任务名称
            hour: 小时
            minute: 分钟
        """
        self.scheduler.add_job(
            func,
            CronTrigger(hour=hour, minute=minute),
            id=jobId,
            name=name,
            replace_existing=True,
        )
        
        self.logger.info(f"添加定时任务: {name} ({jobId}), 执行时间: {hour:02d}:{minute:02d}")
    
    def removeJob(self, jobId: str) -> bool:
        """
        移除任务
        
        Args:
            jobId: 任务ID
            
        Returns:
            是否移除成功
        """
        try:
            self.scheduler.remove_job(jobId)
            self.logger.info(f"移除任务: {jobId}")
            return True
        except Exception as e:
            self.logger.warning(f"移除任务失败: {jobId}, 错误: {e}")
            return False
    
    def getJobs(self) -> list[dict]:
        """
        获取所有任务
        
        Returns:
            任务列表
        """
        jobs = []
        
        for job in self.scheduler.get_jobs():
            jobs.append({
                "id": job.id,
                "name": job.name,
                "nextRunTime": str(job.next_run_time),
                "trigger": str(job.trigger),
            })
        
        return jobs
    
    def _logScheduledJobs(self) -> None:
        """
        打印已调度的任务
        """
        jobs = self.getJobs()
        
        self.logger.info("-" * 40)
        self.logger.info("已调度的任务:")
        
        for job in jobs:
            self.logger.info(
                f"  - {job['name']} ({job['id']}): "
                f"下次执行 {job['nextRunTime']}"
            )
        
        self.logger.info("-" * 40)


# 全局调度器实例
_scheduler: Optional[AgentScheduler] = None


def getScheduler() -> AgentScheduler:
    """
    获取全局调度器实例
    
    Returns:
        AgentScheduler 实例
    """
    global _scheduler
    
    if _scheduler is None:
        _scheduler = AgentScheduler(
            intervalHours=settings.agentScheduleInterval // 3600,
        )
    
    return _scheduler
