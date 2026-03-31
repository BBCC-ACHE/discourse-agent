from dataclasses import dataclass, field
from typing import Any
from datetime import datetime

from app.models.enums.ruleType import RuleType, RuleAction, RuleScope


@dataclass
class RuleDefinition:
    """
    规则定义数据类
    
    Attributes:
        ruleId: 规则ID
        name: 规则名称
        ruleType: 规则类型
        scope: 规则作用域
        action: 触发后的动作
        enabled: 是否启用
        priority: 优先级（数字越小优先级越高）
        config: 规则配置参数
        description: 规则描述
        createdAt: 创建时间
        updatedAt: 更新时间
    """
    ruleId: str
    name: str
    ruleType: RuleType
    scope: RuleScope
    action: RuleAction = RuleAction.REJECT
    enabled: bool = True
    priority: int = 100
    config: dict[str, Any] = field(default_factory=dict)
    description: str = ""
    createdAt: str = ""
    updatedAt: str = ""

    def __post_init__(self):
        """
        初始化后处理
        """
        if not self.createdAt:
            self.createdAt = datetime.now().isoformat()
        if not self.updatedAt:
            self.updatedAt = self.createdAt

    def toDict(self) -> dict[str, Any]:
        """
        转换为字典格式
        
        Returns:
            包含所有属性的字典
        """
        return {
            "ruleId": self.ruleId,
            "name": self.name,
            "ruleType": self.ruleType.value,
            "scope": self.scope.value,
            "action": self.action.value,
            "enabled": self.enabled,
            "priority": self.priority,
            "config": self.config,
            "description": self.description,
            "createdAt": self.createdAt,
            "updatedAt": self.updatedAt,
        }


@dataclass
class RuleCheckResult:
    """
    规则检查结果数据类
    
    Attributes:
        passed: 是否通过检查
        ruleId: 触发的规则ID
        ruleName: 触发的规则名称
        action: 建议的动作
        message: 结果消息
        details: 详细信息
        adjustedContent: 调整后的内容（当action为ADJUST时）
    """
    passed: bool = True
    ruleId: str = ""
    ruleName: str = ""
    action: RuleAction = RuleAction.REJECT
    message: str = ""
    details: dict[str, Any] = field(default_factory=dict)
    adjustedContent: str | None = None

    def toDict(self) -> dict[str, Any]:
        """
        转换为字典格式
        
        Returns:
            包含所有属性的字典
        """
        return {
            "passed": self.passed,
            "ruleId": self.ruleId,
            "ruleName": self.ruleName,
            "action": self.action.value,
            "message": self.message,
            "details": self.details,
            "adjustedContent": self.adjustedContent,
        }


@dataclass
class RuleViolation:
    """
    规则违规记录数据类
    
    Attributes:
        violationId: 违规ID
        ruleId: 违规规则ID
        actionType: 触发的动作类型
        content: 违规内容（脱敏）
        userId: 用户ID
        timestamp: 违规时间
        handled: 是否已处理
    """
    violationId: str = ""
    ruleId: str = ""
    actionType: str = ""
    content: str = ""
    userId: str = ""
    timestamp: str = ""
    handled: bool = False

    def __post_init__(self):
        """
        初始化后处理
        """
        if not self.timestamp:
            self.timestamp = datetime.now().isoformat()
        if not self.violationId:
            import uuid
            self.violationId = str(uuid.uuid4())[:8]

    def toDict(self) -> dict[str, Any]:
        """
        转换为字典格式
        
        Returns:
            包含所有属性的字典
        """
        return {
            "violationId": self.violationId,
            "ruleId": self.ruleId,
            "actionType": self.actionType,
            "content": self.content,
            "userId": self.userId,
            "timestamp": self.timestamp,
            "handled": self.handled,
        }


@dataclass
class RateLimitState:
    """
    频率限制状态数据类
    
    Attributes:
        key: 限制键（如用户ID+操作类型）
        count: 当前计数
        windowStart: 时间窗口开始时间
        windowSeconds: 时间窗口秒数
        maxCount: 最大允许次数
    """
    key: str
    count: int = 0
    windowStart: str = ""
    windowSeconds: int = 3600
    maxCount: int = 10

    def __post_init__(self):
        """
        初始化后处理
        """
        if not self.windowStart:
            self.windowStart = datetime.now().isoformat()

    def isExceeded(self) -> bool:
        """
        判断是否超过限制
        
        Returns:
            是否超过限制
        """
        return self.count >= self.maxCount

    def increment(self) -> None:
        """
        计数加一
        """
        self.count += 1

    def reset(self) -> None:
        """
        重置状态
        """
        self.count = 0
        self.windowStart = datetime.now().isoformat()

    def toDict(self) -> dict[str, Any]:
        """
        转换为字典格式
        
        Returns:
            包含所有属性的字典
        """
        return {
            "key": self.key,
            "count": self.count,
            "windowStart": self.windowStart,
            "windowSeconds": self.windowSeconds,
            "maxCount": self.maxCount,
        }
