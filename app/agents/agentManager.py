'''
实现了一个智能体中央管理器，负责创建、存储、调度、监控四个智能体，
并统一管理它们的依赖服务（LLM、规则引擎、Discourse客户端）。
'''
from typing import Any, Optional
from dataclasses import dataclass, field
import logging
import asyncio

from app.agents.base import BaseAgent, AgentContext
from app.agents.topicAgent import TopicAgent
from app.agents.socialAgent import SocialAgent
from app.agents.analyticsAgent import AnalyticsAgent
from app.agents.auditAgent import AuditAgent
from app.models.domain.action import Action, ActionResult
from app.models.enums.actionType import ActionType


# 常量定义
DEFAULT_RUN_TIMEOUT = 300   # 默认运行超时时间


@dataclass
class AgentRunSummary:
    """
    智能体运行总结数据类
    
    Attributes:
        agentName: 智能体名称
        totalActions: 总动作数
        successCount: 成功数量
        failedCount: 失败数量
        results: 执行结果列表
    """
    agentName: str
    totalActions: int = 0
    successCount: int = 0
    failedCount: int = 0
    results: list[ActionResult] = field(default_factory=list)
    
    def toDict(self) -> dict[str, Any]:
        """
        转换为字典格式
        
        Returns:
            包含所有属性的字典
        """
        return {
            "agentName": self.agentName,
            "totalActions": self.totalActions,
            "successCount": self.successCount,
            "failedCount": self.failedCount,
            "successRate": self.successCount / self.totalActions if self.totalActions > 0 else 0,
        }


class AgentManager:
    """
    智能体管理器
    
    负责协调多个智能体的创建、配置和运行。
    
    Attributes:
        agents: 智能体字典
        logger: 日志记录器
        llmService: LLM服务实例
        ruleEngine: 规则引擎实例
        discourseClient: Discourse客户端实例
    """
    
    def __init__(
        self,
        llmService: Optional[Any] = None,
        ruleEngine: Optional[Any] = None,
        discourseClient: Optional[Any] = None,
    ):
        """
        初始化智能体管理器
        
        Args:
            llmService: LLM服务实例
            ruleEngine: 规则引擎实例
            discourseClient: Discourse客户端实例
        """
        self.agents: dict[str, BaseAgent] = {}
        self.logger = logging.getLogger("agent.manager")
        self.llmService = llmService
        self.ruleEngine = ruleEngine
        self.discourseClient = discourseClient
        
        self._initializeAgents()
    
    def _initializeAgents(self) -> None:
        """
        初始化所有智能体
        """
        self.registerAgent(TopicAgent(
            llmService=self.llmService,
            ruleEngine=self.ruleEngine,
            discourseClient=self.discourseClient,
        ))
        
        self.registerAgent(SocialAgent(
            llmService=self.llmService,
            ruleEngine=self.ruleEngine,
            discourseClient=self.discourseClient,
        ))
        
        self.registerAgent(AnalyticsAgent(
            llmService=self.llmService,
            ruleEngine=self.ruleEngine,
            discourseClient=self.discourseClient,
        ))
        
        self.registerAgent(AuditAgent(
            llmService=self.llmService,
            ruleEngine=self.ruleEngine,
        ))
        
        self.logger.info(f"已初始化 {len(self.agents)} 个智能体")
    
    def registerAgent(self, agent: BaseAgent) -> None:
        """
        注册智能体
        
        Args:
            agent: 智能体实例
        """
        self.agents[agent.name] = agent
        self.logger.debug(f"注册智能体: {agent.name}")
    
    def getAgent(self, name: str) -> Optional[BaseAgent]:
        """
        获取智能体
        
        Args:
            name: 智能体名称
            
        Returns:
            智能体实例，不存在返回None
        """
        return self.agents.get(name)
    
    def getAgentByActionType(self, actionType: ActionType) -> Optional[BaseAgent]:
        """
        根据动作类型获取对应的智能体
        
        Args:
            actionType: 动作类型
            
        Returns:
            智能体实例，不存在返回None
        """
        for agent in self.agents.values():  #遍历所有智能体
            if agent.canHandle(actionType): #判断智能体是否可以处理该动作类型
                return agent                #能，返回这个智能体
        return None                         #不能，返回None
    
    async def runAgent(self, agentName: str, context: AgentContext) -> AgentRunSummary:
        """
        运行指定智能体
        
        Args:
            agentName: 智能体名称
            context: 智能体上下文
            
        Returns:
            运行总结
        """
        agent = self.getAgent(agentName)
        
        if not agent:
            self.logger.error(f"智能体不存在: {agentName}")
            return AgentRunSummary(agentName=agentName)
        
        results = await agent.run(context)
        
        successCount = sum(1 for r in results if r.success)
        
        return AgentRunSummary(
            agentName=agentName,
            totalActions=len(results),
            successCount=successCount,
            failedCount=len(results) - successCount,
            results=results,
        )
    
    async def runAllAgents(self, context: AgentContext) -> dict[str, AgentRunSummary]:
        """
        运行所有智能体
        
        Args:
            context: 智能体上下文
            
        Returns:
            智能体名称到运行总结的映射
        """
        self.logger.info("开始运行所有智能体")
        
        summaries: dict[str, AgentRunSummary] = {}
        
        tasks = [
            self.runAgent(agentName, context)
            for agentName in self.agents
        ]
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        for agentName, result in zip(self.agents.keys(), results):
            if isinstance(result, Exception):
                self.logger.error(f"智能体 {agentName} 运行异常: {result}")
                summaries[agentName] = AgentRunSummary(agentName=agentName)
            else:
                summaries[agentName] = result
        
        self.logger.info("所有智能体运行完成")
        
        return summaries
    
    async def runAgentsByNames(
        self,
        agentNames: list[str],
        context: AgentContext,
    ) -> dict[str, AgentRunSummary]:
        """
        运行指定名称的智能体
        
        Args:
            agentNames: 智能体名称列表
            context: 智能体上下文
            
        Returns:
            智能体名称到运行总结的映射
        """
        summaries: dict[str, AgentRunSummary] = {}
        
        for name in agentNames:
            if name in self.agents:
                summary = await self.runAgent(name, context)
                summaries[name] = summary
            else:
                self.logger.warning(f"智能体不存在: {name}")
        
        return summaries
    
    def updateLlmService(self, llmService: Any) -> None:
        """
        更新LLM服务
        
        Args:
            llmService: LLM服务实例
        """
        self.llmService = llmService
        for agent in self.agents.values():
            agent.llmService = llmService
    
    def updateRuleEngine(self, ruleEngine: Any) -> None:
        """
        更新规则引擎
        
        Args:
            ruleEngine: 规则引擎实例
        """
        self.ruleEngine = ruleEngine
        for agent in self.agents.values():
            agent.ruleEngine = ruleEngine
    
    def updateDiscourseClient(self, discourseClient: Any) -> None:
        """
        更新Discourse客户端
        
        Args:
            discourseClient: Discourse客户端实例
        """
        self.discourseClient = discourseClient
        
        topicAgent = self.getAgent("TopicAgent")
        if topicAgent:
            topicAgent.discourseClient = discourseClient
        
        socialAgent = self.getAgent("SocialAgent")
        if socialAgent:
            socialAgent.discourseClient = discourseClient
        
        analyticsAgent = self.getAgent("AnalyticsAgent")
        if analyticsAgent:
            analyticsAgent.discourseClient = discourseClient
    
    def getAgentStatus(self) -> dict[str, Any]:
        """
        获取所有智能体状态
        
        Returns:
            状态字典
        """
        status: dict[str, Any] = {}
        
        for name, agent in self.agents.items():
            status[name] = {
                "name": agent.name,
                "supportedActionTypes": [a.value for a in agent.supportedActionTypes],
                "hasLlm": agent.llmService is not None,
                "hasRuleEngine": agent.ruleEngine is not None,
            }
        
        return status
