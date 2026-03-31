from dataclasses import dataclass, field
from typing import Any, Optional
from datetime import datetime
from app.models.enums.actionType import ActionType


@dataclass
class Action:
    """
    智能体动作数据类，记录要做什么动作 
    
    Attributes:
        actionType: 动作类型
        targetId: 目标ID（帖子ID、话题ID等）
        content: 动作内容（回复内容、帖子内容等）
        metadata: 额外元数据
        createdAt: 创建时间
    """
    actionType: ActionType
    targetId: Optional[int] = None
    content: Optional[str] = None
    metadata: dict[str, Any] = field(default_factory=dict)
    createdAt: datetime = field(default_factory=datetime.now)

    def toDict(self) -> dict[str, Any]:
        """
        转换为字典格式
        
        Returns:
            包含所有属性的字典
        """
        return {
            "actionType": self.actionType.value,
            "targetId": self.targetId,
            "content": self.content,
            "metadata": self.metadata,
            "createdAt": self.createdAt.isoformat(),
        }


@dataclass
class ActionResult:
    """
    动作执行结果数据类
    
    Attributes:
        success: 是否执行成功
        action: 原始动作
        resultData: 执行结果数据
        errorMessage: 错误信息
        executedAt: 执行时间
    """
    success: bool
    action: Action
    resultData: dict[str, Any] = field(default_factory=dict)
    errorMessage: Optional[str] = None
    executedAt: datetime = field(default_factory=datetime.now)

    def toDict(self) -> dict[str, Any]:
        """
        转换为字典格式
        
        Returns:
            包含所有属性的字典
        """
        return {
            "success": self.success,
            "action": self.action.toDict(),
            "resultData": self.resultData,
            "errorMessage": self.errorMessage,
            "executedAt": self.executedAt.isoformat(),
        }
