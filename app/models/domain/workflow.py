from dataclasses import dataclass, field
from typing import Any


@dataclass
class CommunityState:
    """
    社区状态数据类
    
    Attributes:
        hotTopics: 热门话题列表
        sentiment: 社区情绪
        activeUserCount: 活跃用户数
        candidatePosts: 候选帖子列表
        recentCreatedTopics: 最近已创建话题列表
    """
    hotTopics: list[str] = field(default_factory=list)
    sentiment: str = "中性"
    activeUserCount: int = 0
    candidatePosts: list[dict[str, Any]] = field(default_factory=list)
    recentCreatedTopics: list[str] = field(default_factory=list)

    def toDict(self) -> dict[str, Any]:
        """
        转换为字典格式
        
        Returns:
            包含所有属性的字典
        """
        return {
            "hotTopics": self.hotTopics,
            "sentiment": self.sentiment,
            "activeUserCount": self.activeUserCount,
            "candidatePosts": self.candidatePosts,
            "recentCreatedTopics": self.recentCreatedTopics,
        }


@dataclass
class ActionDecision:
    """
    动作决策数据类
    
    Attributes:
        createTopic: 创建话题数据
        likes: 点赞帖子ID列表
        replies: 回复列表
    """
    createTopic: dict[str, Any] | None = None
    likes: list[int] = field(default_factory=list)
    replies: list[dict[str, Any]] = field(default_factory=list)

    def toDict(self) -> dict[str, Any]:
        """
        转换为字典格式
        
        Returns:
            包含所有属性的字典
        """
        return {
            "createTopic": self.createTopic,
            "likes": self.likes,
            "replies": self.replies,
        }


@dataclass
class ExecutionResult:
    """
    执行结果数据类
    
    Attributes:
        success: 是否成功
        createdTopic: 创建的话题信息
        likesCount: 点赞数量
        repliesCount: 回复数量
        errors: 错误列表
    """
    success: bool = True
    createdTopic: dict[str, Any] | None = None
    likesCount: int = 0
    repliesCount: int = 0
    errors: list[str] = field(default_factory=list)

    def toDict(self) -> dict[str, Any]:
        """
        转换为字典格式
        
        Returns:
            包含所有属性的字典
        """
        return {
            "success": self.success,
            "createdTopic": self.createdTopic,
            "likesCount": self.likesCount,
            "repliesCount": self.repliesCount,
            "errors": self.errors,
        }


@dataclass
class FeedbackData:
    """
    反馈数据类
    
    Attributes:
        insights: 洞察列表
        recommendations: 推荐列表
        metrics: 指标字典
        generatedAt: 生成时间
    """
    insights: list[str] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    generatedAt: str = ""

    def __post_init__(self):
        """
        初始化后处理
        """
        if not self.generatedAt:
            from datetime import datetime
            self.generatedAt = datetime.now().isoformat()

    def toDict(self) -> dict[str, Any]:
        """
        转换为字典格式
        
        Returns:
            包含所有属性的字典
        """
        return {
            "insights": self.insights,
            "recommendations": self.recommendations,
            "metrics": self.metrics,
            "generatedAt": self.generatedAt,
        }
