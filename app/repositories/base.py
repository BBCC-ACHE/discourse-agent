from abc import ABC, abstractmethod
from typing import Optional

from app.models.domain.topic import TopicHistory


class TopicHistoryRepository(ABC):
    """
    话题历史存储抽象基类
    
    定义话题历史存储的统一接口，支持不同的存储实现。
    """
    
    @abstractmethod
    async def add(self, topic: TopicHistory) -> None:
        """
        添加话题记录
        
        Args:
            topic: 话题历史数据
        """
        pass
    
    @abstractmethod
    async def getRecent(self, limit: int = 20) -> list[TopicHistory]:
        """
        获取最近N个话题
        
        Args:
            limit: 最大返回数量
            
        Returns:
            话题历史列表（按时间倒序）
        """
        pass
    
    @abstractmethod
    async def isDuplicate(
        self,
        title: str,
        threshold: float = 0.85,
    ) -> bool:
        """
        检查话题是否重复（语义级别）
        
        使用向量相似度检测是否存在语义相似的话题。
        
        Args:
            title: 待检测的标题
            threshold: 相似度阈值（0-1），默认0.85
            
        Returns:
            True 表示存在相似话题（重复），False 表示不重复
        """
        pass
    
    @abstractmethod
    async def findSimilar(
        self,
        title: str,
        limit: int = 5,
        threshold: float = 0.7,
    ) -> list[tuple[TopicHistory, float]]:
        """
        查找相似话题
        
        Args:
            title: 待查询的标题
            limit: 最大返回数量
            threshold: 相似度阈值
            
        Returns:
            元组列表：(话题历史, 相似度分数)
        """
        pass
    
    @abstractmethod
    async def exists(self, topicId: int) -> bool:
        """
        检查话题ID是否已存在
        
        Args:
            topicId: 话题ID
            
        Returns:
            True 表示存在，False 表示不存在
        """
        pass
    
    @abstractmethod
    async def count(self) -> int:
        """
        获取话题总数
        
        Returns:
            话题总数
        """
        pass
    
    @abstractmethod
    async def clear(self) -> None:
        """
        清空所有历史记录
        """
        pass
    
    @abstractmethod
    async def delete(self, topicId: int) -> bool:
        """
        删除指定话题记录
        
        Args:
            topicId: 话题ID
            
        Returns:
            True 表示删除成功，False 表示不存在
        """
        pass
