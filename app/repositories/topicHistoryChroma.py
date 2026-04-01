import logging
from typing import Any, Optional
import os

import chromadb
from chromadb.config import Settings
from chromadb.api.models.Collection import Collection
from chromadb.api.types import EmbeddingFunction

from app.config import settings
from app.models.domain.topic import TopicHistory
from app.repositories.base import TopicHistoryRepository


# 常量定义
DEFAULT_PERSIST_DIR = "./data/chroma_db"
DEFAULT_COLLECTION_NAME = "topic_history"
DEFAULT_SIMILARITY_THRESHOLD = 0.85


class DashScopeEmbeddingFunction(EmbeddingFunction):
    """
    DashScope 嵌入函数
    
    使用 DashScope 的 text-embedding-v4 模型生成向量嵌入。
    """
    
    def __init__(self, apiKey: str, model: str = "text-embedding-v4"):
        """
        初始化 DashScope 嵌入函数
        
        Args:
            apiKey: DashScope API Key
            model: 嵌入模型名称
        """
        self.apiKey = apiKey
        self.model = model
        self._embeddings = None
        
        # 延迟导入，避免强制依赖
        try:
            from langchain_community.embeddings import DashScopeEmbeddings
            self._embeddings = DashScopeEmbeddings(
                model=model,
                dashscope_api_key=apiKey,
            )
        except ImportError:
            raise ImportError(
                "请安装 langchain-community: pip install langchain-community"
            )
    
    def __call__(self, input: list[str]) -> list[list[float]]:
        """
        生成嵌入向量
        
        Args:
            input: 文本列表
            
        Returns:
            嵌入向量列表
        """
        if self._embeddings is None:
            raise RuntimeError("DashScope 嵌入模型未初始化")
        
        # 使用 langchain 的 embed_documents 方法
        return self._embeddings.embed_documents(input)


class TopicHistoryChromaRepository(TopicHistoryRepository):
    """
    基于 Chroma 向量数据库的话题历史存储实现
    
    使用 DashScope text-embedding-v4 向量嵌入实现语义级别的去重和相似度检测。
    
    Attributes:
        persistDir: 数据持久化目录
        collectionName: 集合名称
        logger: 日志记录器
    """
    
    def __init__(
        self,
        persistDir: str = DEFAULT_PERSIST_DIR,
        collectionName: str = DEFAULT_COLLECTION_NAME,
        embeddingApiKey: Optional[str] = None,
        embeddingModel: str = "text-embedding-v4",
    ):
        """
        初始化 Chroma 存储库
        
        Args:
            persistDir: 数据持久化目录
            collectionName: 集合名称
            embeddingApiKey: DashScope API Key（默认从配置读取）
            embeddingModel: 嵌入模型名称
        """
        self.persistDir = persistDir
        self.collectionName = collectionName
        self.logger = logging.getLogger("repository.topicHistory")
        
        # 获取 API Key
        apiKey = embeddingApiKey or settings.llmApiKey
        if not apiKey:
            raise ValueError("DashScope API Key 未配置，请设置 DASHSCOPE_API_KEY")
        
        # 初始化嵌入函数
        self._embeddingFunction = DashScopeEmbeddingFunction(
            apiKey=apiKey,
            model=embeddingModel,
        )
        
        # 确保目录存在
        os.makedirs(persistDir, exist_ok=True)
        
        # 初始化 Chroma 客户端
        self._client = chromadb.PersistentClient(
            path=persistDir,
            settings=Settings(anonymized_telemetry=False),
        )
        
        # 获取或创建集合（使用自定义嵌入函数）
        self._collection: Collection = self._client.get_or_create_collection(
            name=collectionName,
            embedding_function=self._embeddingFunction,
            metadata={"description": "Discourse topic history for semantic deduplication"},
        )
        
        self.logger.info(
            f"Chroma 存储库初始化完成: {persistDir}/{collectionName}, "
            f"嵌入模型: {embeddingModel}, "
            f"当前记录数: {self._collection.count()}"
        )
    
    def _generateId(self, topicId: int) -> str:
        """
        生成唯一文档ID
        
        Args:
            topicId: 话题ID
            
        Returns:
            文档ID字符串
        """
        return f"topic_{topicId}"
    
    def _distanceToSimilarity(self, distance: float) -> float:
        """
        将距离转换为相似度
        
        Chroma 默认使用余弦距离，距离越小相似度越高。
        余弦距离 = 1 - 余弦相似度
        
        Args:
            distance: 距离值
            
        Returns:
            相似度值（0-1）
        """
        # 余弦距离转相似度
        return 1 - distance
    
    async def add(self, topic: TopicHistory) -> None:
        """
        添加话题记录
        
        Args:
            topic: 话题历史数据
        """
        docId = self._generateId(topic.topicId)
        document = topic.getDocument()
        
        self._collection.upsert(
            ids=[docId],
            documents=[document],
            metadatas=[topic.toDict()],
        )
        
        self.logger.info(f"添加话题记录: topicId={topic.topicId}, title={topic.title}")
    
    async def getRecent(self, limit: int = 20) -> list[TopicHistory]:
        """
        获取最近N个话题
            
        Args:
            limit: 最大返回数量
                
        Returns:
            话题历史列表（按时间倒序）
        """
        # 获取所有记录
        result = self._collection.get(
            limit=min(limit * 2, 100),  # 多取一些用于排序
        )
    
        if not result["metadatas"]:
            return []
    
        # 转换并按时间排序
        topics = [
            TopicHistory.fromDict(metadata)
            for metadata in result["metadatas"]
        ]
    
        # 按创建时间倒序排序
        topics.sort(key=lambda t: t.createdAt, reverse=True)
    
        return topics[:limit]
    
    async def getRecentTitles(self, limit: int = 20) -> list[str]:
        """
        获取最近N个话题的标题列表
            
        Args:
            limit: 最大返回数量
                
        Returns:
            话题标题列表（按时间倒序）
        """
        topics = await self.getRecent(limit=limit)
        return [t.title for t in topics]
    
    async def isDuplicate(
        self,
        title: str,
        threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
    ) -> bool:
        """
        检查话题是否重复（语义级别）
        
        Args:
            title: 待检测的标题
            threshold: 相似度阈值
            
        Returns:
            True 表示存在相似话题（重复），False 表示不重复
        """
        if self._collection.count() == 0:
            return False
        
        # 查询最相似的一条记录
        result = self._collection.query(
            query_texts=[title],
            n_results=1,
        )
        
        if not result["distances"] or not result["distances"][0]:
            return False
        
        distance = result["distances"][0][0]
        similarity = self._distanceToSimilarity(distance)
        
        self.logger.debug(
            f"语义去重检测: title={title[:30]}..., "
            f"similarity={similarity:.3f}, threshold={threshold}"
        )
        
        return similarity >= threshold
    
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
        if self._collection.count() == 0:
            return []
        
        result = self._collection.query(
            query_texts=[title],
            n_results=limit,
        )
        
        if not result["metadatas"] or not result["metadatas"][0]:
            return []
        
        similarTopics: list[tuple[TopicHistory, float]] = []
        
        for i, metadata in enumerate(result["metadatas"][0]):
            distance = result["distances"][0][i]
            similarity = self._distanceToSimilarity(distance)
            
            if similarity >= threshold:
                topic = TopicHistory.fromDict(metadata)
                similarTopics.append((topic, similarity))
        
        # 按相似度降序排序
        similarTopics.sort(key=lambda x: x[1], reverse=True)
        
        return similarTopics
    
    async def exists(self, topicId: int) -> bool:
        """
        检查话题ID是否已存在
        
        Args:
            topicId: 话题ID
            
        Returns:
            True 表示存在，False 表示不存在
        """
        docId = self._generateId(topicId)
        
        result = self._collection.get(
            ids=[docId],
        )
        
        return len(result["ids"]) > 0
    
    async def count(self) -> int:
        """
        获取话题总数
        
        Returns:
            话题总数
        """
        return self._collection.count()
    
    async def clear(self) -> None:
        """
        清空所有历史记录
        """
        # 删除并重建集合
        self._client.delete_collection(self.collectionName)
        self._collection = self._client.get_or_create_collection(
            name=self.collectionName,
            embedding_function=self._embeddingFunction,
            metadata={"description": "Discourse topic history for semantic deduplication"},
        )
        
        self.logger.warning(f"已清空话题历史: {self.collectionName}")
    
    async def delete(self, topicId: int) -> bool:
        """
        删除指定话题记录
        
        Args:
            topicId: 话题ID
            
        Returns:
            True 表示删除成功，False 表示不存在
        """
        docId = self._generateId(topicId)
        
        # 先检查是否存在
        existing = self._collection.get(ids=[docId])
        
        if not existing["ids"]:
            return False
        
        self._collection.delete(ids=[docId])
        self.logger.info(f"删除话题记录: topicId={topicId}")
        
        return True
