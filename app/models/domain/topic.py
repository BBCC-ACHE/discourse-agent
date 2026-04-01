from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime


@dataclass
class Topic:
    """
    话题数据类
    
    Attributes:
        topicId: 话题ID
        title: 话题标题
        content: 话题内容
        categoryId: 分类ID
        createdAt: 创建时间
        sentimentScore: 情绪评分（-1到1）
        qualityScore: 质量评分（0到100）
    """
    topicId: int
    title: str
    content: str
    categoryId: Optional[int] = None
    createdAt: datetime = field(default_factory=datetime.now)
    sentimentScore: Optional[float] = None
    qualityScore: Optional[float] = None

    def toDict(self) -> dict:
        """
        转换为字典格式
        
        Returns:
            包含所有属性的字典
        """
        return {
            "topicId": self.topicId,
            "title": self.title,
            "content": self.content,
            "categoryId": self.categoryId,
            "createdAt": self.createdAt.isoformat(),
            "sentimentScore": self.sentimentScore,
            "qualityScore": self.qualityScore,
        }


@dataclass
class TopicHistory:
    """
    话题历史数据类
    
    用于记录已发布的话题，支持 Chroma 向量存储实现语义去重。
    
    Attributes:
        topicId: Discourse 话题ID
        title: 话题标题
        categoryId: 分类ID
        categoryName: 分类名称
        tags: 标签列表
        createdAt: 创建时间
        content: 话题内容摘要
    """
    topicId: int
    title: str
    categoryId: Optional[int] = None
    categoryName: str = ""
    tags: list[str] = field(default_factory=list)
    createdAt: datetime = field(default_factory=datetime.now)
    content: str = ""

    def toDict(self) -> dict:
        """
        转换为字典格式
        
        Returns:
            包含所有属性的字典
        """
        result = {
            "topicId": self.topicId,
            "title": self.title,
            "categoryId": self.categoryId,
            "categoryName": self.categoryName,
            "createdAt": self.createdAt.isoformat(),
            "content": self.content,
        }
        # Chroma 不接受空列表，只在有标签时才添加
        if self.tags:
            result["tags"] = self.tags
        return result
    
    @classmethod
    def fromDict(cls, data: dict) -> "TopicHistory":
        """
        从字典创建实例
        
        Args:
            data: 源数据字典
            
        Returns:
            TopicHistory 实例
        """
        return cls(
            topicId=data.get("topicId", 0),
            title=data.get("title", ""),
            categoryId=data.get("categoryId"),
            categoryName=data.get("categoryName", ""),
            tags=data.get("tags", []),
            createdAt=datetime.fromisoformat(data["createdAt"]) if data.get("createdAt") else datetime.now(),
            content=data.get("content", ""),
        )
    
    def getDocument(self) -> str:
        """
        获取用于向量嵌入的文档文本
        
        Returns:
            用于嵌入的文本（标题 + 内容摘要 + 标签）
        """
        parts = [self.title]
        
        if self.content:
            parts.append(self.content[:200])
        
        if self.tags:
            parts.append(" ".join(self.tags))
        
        return " ".join(parts)
