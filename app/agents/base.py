from abc import ABC, abstractmethod
from typing import Any, Optional
from dataclasses import dataclass, field
import logging

from app.models.domain.action import Action, ActionResult
from app.models.enums.actionType import ActionType


# 常量定义
DEFAULT_MAX_RETRIES = 3
DEFAULT_RETRY_DELAY = 1.0


@dataclass
class AgentContext:
    """
    智能体上下文数据类，运行时上下文：社区状态、话题列表、帖子列表
    
    Attributes:
        communityState: 社区状态数据
        recentTopics: 最近话题列表
        candidatePosts: 候选帖子列表
        userProfiles: 用户画像映射
        metadata: 额外元数据
    """
    communityState: dict[str, Any] = field(default_factory=dict)
    recentTopics: list[dict[str, Any]] = field(default_factory=list)
    candidatePosts: list[dict[str, Any]] = field(default_factory=list)
    userProfiles: dict[int, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)


class BaseAgent(ABC):
    """
    智能体基类
    
    所有智能体必须继承此类并实现 decide、execute、validate 方法。
    
    Attributes:
        name: 智能体名称
        llmService: LLM服务实例
        ruleEngine: 规则引擎实例
        logger: 日志记录器
        supportedActionTypes: 支持的动作类型列表
    """
    
    def __init__(
        self,
        name: str,
        llmService: Optional[Any] = None,
        ruleEngine: Optional[Any] = None,
    ):
        """
        初始化智能体
        
        Args:
            name: 智能体名称
            llmService: LLM服务实例
            ruleEngine: 规则引擎实例
        """
        self.name = name
        self.llmService = llmService
        self.ruleEngine = ruleEngine
        self.logger = logging.getLogger(f"agent.{name}")
        self.supportedActionTypes: list[ActionType] = []
    
    @abstractmethod
    async def decide(self, context: AgentContext) -> list[Action]:
        """
        决策方法：根据上下文生成动作列表
        
        Args:
            context: 智能体上下文
            
        Returns:
            待执行的动作列表
        """
        pass
    
    @abstractmethod
    async def execute(self, action: Action) -> ActionResult:
        """
        执行方法：执行具体动作
        
        Args:
            action: 待执行的动作
            
        Returns:
            动作执行结果
        """
        pass
    
    def validate(self, action: Action) -> tuple[bool, Optional[str]]:
        """
        规则校验方法：验证动作是否符合规则
        
        Args:
            action: 待校验的动作
            
        Returns:
            元组（是否通过校验，错误信息）
        """
        if action.actionType not in self.supportedActionTypes:
            return False, f"不支持的动作为类型: {action.actionType.value}"
        
        if self.ruleEngine:
            return self.ruleEngine.check(action)
        
        return True, None
    
    def canHandle(self, actionType: ActionType) -> bool:
        """
        判断是否可以处理指定类型的动作
        
        Args:
            actionType: 动作类型
            
        Returns:
            是否可以处理
        """
        return actionType in self.supportedActionTypes
    
    async def run(self, context: AgentContext) -> list[ActionResult]:
        """
        运行智能体：决策 -> 校验 -> 执行
        
        Args:
            context: 智能体上下文
            
        Returns:
            所有动作的执行结果列表
        """
        self.logger.info(f"智能体 [{self.name}] 开始运行")
        
        actions = await self.decide(context)
        self.logger.info(f"智能体 [{self.name}] 生成 {len(actions)} 个动作")
        
        results: list[ActionResult] = []
        
        for action in actions:
            isValid, errorMsg = self.validate(action)
            
            if not isValid:
                self.logger.warning(f"动作校验失败: {errorMsg}")
                results.append(ActionResult(
                    success=False,
                    action=action,
                    errorMessage=errorMsg,
                ))
                continue
            
            try:
                result = await self.execute(action)
                results.append(result)
                
                if result.success:
                    self.logger.info(f"动作执行成功: {action.actionType.value}")
                else:
                    self.logger.warning(f"动作执行失败: {result.errorMessage}")
                    
            except Exception as e:
                self.logger.exception(f"动作执行异常: {e}")
                results.append(ActionResult(
                    success=False,
                    action=action,
                    errorMessage=str(e),
                ))
        
        successCount = sum(1 for r in results if r.success)
        self.logger.info(f"智能体 [{self.name}] 运行完成: {successCount}/{len(results)} 成功")
        
        return results
