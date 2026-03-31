from typing import Any, Optional
import logging

from app.graph.state import AgentGraphState, CommunityState, WorkflowStatus
from app.agents.analyticsAgent import AnalyticsAgent


# 常量定义
DEFAULT_TOPICS_LIMIT = 20
DEFAULT_POSTS_LIMIT = 40


class MonitorNode:
    """
    监控节点
    
    负责收集社区状态数据，包括热门话题、情绪分析、活跃用户等。
    
    Attributes:
        analyticsAgent: 分析智能体
        discourseClient: Discourse客户端
        logger: 日志记录器
    """
    
    def __init__(
        self,
        analyticsAgent: Optional[AnalyticsAgent] = None,    # 分析智能体实例
        discourseClient: Optional[Any] = None,              # Discourse客户端实例
    ):
        """
        初始化监控节点
        
        Args:
            analyticsAgent: 分析智能体实例
            discourseClient: Discourse客户端实例
        """
        self.analyticsAgent = analyticsAgent
        self.discourseClient = discourseClient
        self.logger = logging.getLogger("graph.monitor")
    
    async def __call__(self, state: AgentGraphState) -> dict[str, Any]:
        """
        执行监控节点逻辑
        
        Args:
            state: 当前状态
            
        Returns:
            状态更新字典
        """
        self.logger.info("监控节点开始执行")
        state.status = WorkflowStatus.RUNNING
        
        try:
            communityState = await self._collectCommunityState()
            
            self.logger.info(
                f"社区状态收集完成: 情绪={communityState.sentiment}, "
                f"活跃用户={communityState.activeUserCount}, "
                f"热门话题={len(communityState.hotTopics)}个"
            )
            
            return {
                "communityState": communityState,
                "status": WorkflowStatus.RUNNING,
            }
            
        except Exception as e:
            self.logger.exception(f"监控节点执行失败: {e}")
            state.addError(f"监控失败: {str(e)}")
            
            return {
                "communityState": CommunityState(),
                "status": WorkflowStatus.FAILED,
            }
    
    async def _collectCommunityState(self) -> CommunityState:
        """
        收集社区状态
        
        Returns:
            社区状态对象
        """
        if self.analyticsAgent:
            return await self._collectViaAgent()
        
        return await self._collectViaClient()
    
    async def _collectViaAgent(self) -> CommunityState:
        """
        通过分析智能体收集社区状态
        
        Returns:
            社区状态对象
        """
        if not self.analyticsAgent or not self.discourseClient:
            return CommunityState()
        
        try:
            result = await self.analyticsAgent.analyzeCommunity()
            
            return CommunityState(
                hotTopics=result.hotTopics,
                sentiment=result.sentiment.value,
                activeUserCount=result.activeUserCount,
                insights=result.insights,
            )
            
        except Exception as e:
            self.logger.warning(f"通过智能体收集失败: {e}")
            return CommunityState()
    
    async def _collectViaClient(self) -> CommunityState:
        """
        直接通过Discourse客户端收集社区状态
        
        Returns:
            社区状态对象
        """
        if not self.discourseClient:
            return CommunityState()
        
        try:
            topics = await self.discourseClient.fetchLatestTopics(limit=DEFAULT_TOPICS_LIMIT)
            
            hotTopics = [str(t.get("title", "")) for t in topics[:5]]
            
            allPosts = await self._fetchPostsFromTopics(topics)
            
            activeUserCount = self._countActiveUsers(allPosts)
            
            sentiment = await self._analyzeSentimentSimple(topics)
            
            return CommunityState(
                hotTopics=hotTopics,
                sentiment=sentiment,
                activeUserCount=activeUserCount,
                candidatePosts=allPosts[:DEFAULT_POSTS_LIMIT],
            )
            
        except Exception as e:
            self.logger.warning(f"通过客户端收集失败: {e}")
            return CommunityState()
    
    async def _fetchPostsFromTopics(self, topics: list[dict]) -> list[dict]:
        """
        从话题列表获取帖子
        
        Args:
            topics: 话题列表
            
        Returns:
            帖子列表
        """
        allPosts: list[dict] = []
        
        for topic in topics:
            topicId = topic.get("id")
            if not topicId:
                continue
            
            try:
                posts = await self.discourseClient.fetchTopicPosts(topicId=int(topicId))
                
                for post in posts:
                    allPosts.append({
                        "topicId": topicId,
                        "postId": post.get("id"),
                        "topicTitle": topic.get("title"),
                        "username": post.get("username"),
                        "raw": (post.get("raw") or "")[:300],
                    })
                    
            except Exception as e:
                self.logger.debug(f"获取话题帖子失败 topic={topicId}: {e}")
        
        return allPosts
    
    def _countActiveUsers(self, posts: list[dict]) -> int:
        """
        统计活跃用户数
        
        Args:
            posts: 帖子列表
            
        Returns:
            活跃用户数量
        """
        usernames = set()
        
        for post in posts:
            username = post.get("username")
            if username:
                usernames.add(str(username).strip())
        
        return len(usernames)
    
    async def _analyzeSentimentSimple(self, topics: list[dict]) -> str:
        """
        简单情绪分析（不使用LLM）
        
        Args:
            topics: 话题列表
            
        Returns:
            情绪字符串
        """
        negativeKeywords = ["问题", "错误", "失败", "崩溃", "bug", "错误", "不好"]
        positiveKeywords = ["感谢", "分享", "成功", "解决", "推荐", "喜欢", "棒"]
        
        titles = [str(t.get("title", "")).lower() for t in topics]
        allText = " ".join(titles)
        
        negativeCount = sum(1 for kw in negativeKeywords if kw in allText)
        positiveCount = sum(1 for kw in positiveKeywords if kw in allText)
        
        if positiveCount > negativeCount + 2:
            return "积极"
        elif negativeCount > positiveCount + 2:
            return "消极"
        else:
            return "中性"
