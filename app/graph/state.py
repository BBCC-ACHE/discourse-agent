from typing import Any
from dataclasses import dataclass, field

from app.models.domain import (
    CommunityState,
    ActionDecision,
    ExecutionResult,
    FeedbackData,
)
from app.models.enums import WorkflowStatus


class AgentGraphState(dict):
    """
    LangGraph 智能体状态类
    
    继承 dict 以兼容 LangGraph 的状态管理。
    
    Attributes:
        communityState: 社区状态
        decision: 动作决策
        executionResult: 执行结果
        feedback: 反馈数据
        status: 工作流状态
        errors: 错误列表
        metadata: 元数据
    """
    
    def __init__(self, **kwargs):
        """
        初始化状态
        
        Args:
            **kwargs: 初始状态参数
        """
        super().__init__(**kwargs)
        # 只有当键不存在时才设置默认值，避免覆盖传入的状态
        if "communityState" not in self:
            self["communityState"] = CommunityState()
        if "decision" not in self:
            self["decision"] = ActionDecision()
        if "executionResult" not in self:
            self["executionResult"] = ExecutionResult()
        if "feedback" not in self:
            self["feedback"] = FeedbackData()
        if "status" not in self:
            self["status"] = WorkflowStatus.PENDING
        if "errors" not in self:
            self["errors"] = []
        if "metadata" not in self:
            self["metadata"] = {}
    
    @property
    def communityState(self) -> CommunityState:
        """获取社区状态"""
        return self["communityState"]
    
    @communityState.setter
    def communityState(self, value: CommunityState) -> None:
        """设置社区状态"""
        self["communityState"] = value
    
    @property
    def decision(self) -> ActionDecision:
        """获取动作决策"""
        return self["decision"]
    
    @decision.setter
    def decision(self, value: ActionDecision) -> None:
        """设置动作决策"""
        self["decision"] = value
    
    @property
    def executionResult(self) -> ExecutionResult:
        """获取执行结果"""
        return self["executionResult"]
    
    @executionResult.setter
    def executionResult(self, value: ExecutionResult) -> None:
        """设置执行结果"""
        self["executionResult"] = value
    
    @property
    def feedback(self) -> FeedbackData:
        """获取反馈数据"""
        return self["feedback"]
    
    @feedback.setter
    def feedback(self, value: FeedbackData) -> None:
        """设置反馈数据"""
        self["feedback"] = value
    
    @property
    def status(self) -> WorkflowStatus:
        """获取工作流状态"""
        return self["status"]
    
    @status.setter
    def status(self, value: WorkflowStatus) -> None:
        """设置工作流状态"""
        self["status"] = value
    
    @property
    def errors(self) -> list[str]:
        """获取错误列表"""
        return self["errors"]
    
    def addError(self, error: str) -> None:
        """
        添加错误信息
        
        Args:
            error: 错误信息
        """
        self["errors"].append(error)
    
    def toDict(self) -> dict[str, Any]:
        """
        转换为字典格式
        
        Returns:
            包含所有属性的字典
        """
        return {
            "communityState": self.communityState.toDict(),
            "decision": self.decision.toDict(),
            "executionResult": self.executionResult.toDict(),
            "feedback": self.feedback.toDict(),
            "status": self.status.value,
            "errors": self.errors,
            "metadata": self.metadata,
        }
