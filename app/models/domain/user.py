from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime


@dataclass
class UserProfile:
    """
    用户画像数据类
    
    Attributes:
        userId: 用户ID
        username: 用户名
        trustLevel: 信任等级
        activeDays: 活跃天数
        topicCount: 发帖数量
        postCount: 回复数量
        likesReceived: 收到的点赞数
        lastActiveAt: 最后活跃时间
        tags: 用户标签列表
    """
    userId: int
    username: str
    trustLevel: int = 0
    activeDays: int = 0
    topicCount: int = 0
    postCount: int = 0
    likesReceived: int = 0
    lastActiveAt: Optional[datetime] = None
    tags: list[str] = field(default_factory=list)

    def toDict(self) -> dict:
        """
        转换为字典格式
        
        Returns:
            包含所有属性的字典
        """
        return {
            "userId": self.userId,
            "username": self.username,
            "trustLevel": self.trustLevel,
            "activeDays": self.activeDays,
            "topicCount": self.topicCount,
            "postCount": self.postCount,
            "likesReceived": self.likesReceived,
            "lastActiveAt": self.lastActiveAt.isoformat() if self.lastActiveAt else None,
            "tags": self.tags,
        }

    def isActive(self, days: int = 7) -> bool:
        """
        判断用户是否在指定天数内活跃
        
        Args:
            days: 天数阈值
            
        Returns:
            是否活跃
        """
        if not self.lastActiveAt:
            return False
        diff = datetime.now() - self.lastActiveAt
        return diff.days <= days
