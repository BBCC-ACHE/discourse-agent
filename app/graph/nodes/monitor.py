from typing import Any, Optional
import logging

from app.graph.state import AgentGraphState, CommunityState, WorkflowStatus
from app.agents.analyticsAgent import AnalyticsAgent
from app.config import settings


class MonitorNode:
    """
    监控节点
    
    负责收集社区状态数据，包括热门话题、情绪分析、活跃用户等。
    
    Attributes:
        analyticsAgent: 分析智能体
        discourseClient: Discourse客户端
        topicHistory: 话题历史记录服务
        logger: 日志记录器
    """
    
    def __init__(
        self,
        analyticsAgent: Optional[AnalyticsAgent] = None,    # 分析智能体实例
        discourseClient: Optional[Any] = None,              # Discourse客户端实例
        topicHistory: Optional[Any] = None,                 # 话题历史记录服务
        topicsLimit: Optional[int] = None,                  # 话题获取数量
        postsLimit: Optional[int] = None,                   # 帖子获取数量
    ):
        """
        初始化监控节点
        
        Args:
            analyticsAgent: 分析智能体实例
            discourseClient: Discourse客户端实例
            topicHistory: 话题历史记录服务
            topicsLimit: 话题获取数量（默认从配置读取）
            postsLimit: 帖子获取数量（默认从配置读取）
        """
        self.analyticsAgent = analyticsAgent
        self.discourseClient = discourseClient
        self.topicHistory = topicHistory
        # 从配置读取默认值
        self.topicsLimit = topicsLimit if topicsLimit is not None else settings.getMonitor("topicsLimit", 20)
        self.postsLimit = postsLimit if postsLimit is not None else settings.getMonitor("postsLimit", 40)
        self.logger = logging.getLogger("graph.monitor")
    
    async def __call__(self, state: dict[str, Any]) -> dict[str, Any]:
        """
        执行监控节点逻辑
        
        Args:
            state: 当前状态
            
        Returns:
            状态更新字典
        """
        self.logger.info("监控节点开始执行")
        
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
            
            return {
                "communityState": CommunityState(),
                "status": WorkflowStatus.FAILED,
                "errors": [f"监控失败: {str(e)}"],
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
                
            # 还需要单独收集 candidatePosts（用于回复功能）
            topics = await self.discourseClient.fetchLatestTopics(limit=self.topicsLimit)
            allPosts = await self._fetchPostsFromTopics(topics)
                
            # 获取最近创建的话题标题
            recentCreatedTopics = []
            if self.topicHistory:
                recentCreatedTopics = await self.topicHistory.getRecentTitles(limit=10)
                
            return CommunityState(
                hotTopics=result.hotTopics,
                sentiment=result.sentiment.value,
                activeUserCount=result.activeUserCount,
                candidatePosts=allPosts[:self.postsLimit],
                recentCreatedTopics=recentCreatedTopics,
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
            topics = await self.discourseClient.fetchLatestTopics(limit=self.topicsLimit)
            
            # TopicInfo 是 dataclass，使用属性访问
            hotTopics = [t.title for t in topics[:5] if hasattr(t, 'title')]
            
            allPosts = await self._fetchPostsFromTopics(topics)
            
            activeUserCount = self._countActiveUsers(allPosts)
            
            sentiment = await self._analyzeSentimentSimple(topics)
            
            # 获取最近创建的话题标题（用于防止重复发帖）
            recentCreatedTopics = []
            if self.topicHistory:
                recentCreatedTopics = await self.topicHistory.getRecentTitles(limit=10)
            
            return CommunityState(
                hotTopics=hotTopics,
                sentiment=sentiment,
                activeUserCount=activeUserCount,
                candidatePosts=allPosts[:self.postsLimit],
                recentCreatedTopics=recentCreatedTopics,
            )
            
        except Exception as e:
            self.logger.warning(f"通过客户端收集失败: {e}")
            return CommunityState()
    
    async def _fetchPostsFromTopics(self, topics: list) -> list[dict]:
        """
        从话题列表获取帖子
        
        Args:
            topics: 话题列表（TopicInfo 对象）
            
        Returns:
            帖子列表
        """
        allPosts: list[dict] = []
        
        for topic in topics:
            # 支持 TopicInfo 对象和字典两种格式
            topicId = getattr(topic, 'topicId', None) or getattr(topic, 'id', None)
            if not topicId and isinstance(topic, dict):
                topicId = topic.get('id')
            
            if not topicId:
                continue
            
            try:
                posts = await self.discourseClient.fetchTopicPosts(topicId=int(topicId))
                
                for post in posts:
                    # PostInfo 也是 dataclass
                    postId = getattr(post, 'postId', None) or getattr(post, 'id', None)
                    username = getattr(post, 'username', '')
                    raw = getattr(post, 'raw', '')[:300]
                    topicTitle = getattr(topic, 'title', '')
                    
                    # 检查是否可以点赞
                    yours = getattr(post, 'yours', False)
                    actionsSummary = getattr(post, 'actionsSummary', [])
                    
                    # 检查是否已点赞或可以点赞
                    canLike = False
                    alreadyLiked = False
                    for action in actionsSummary:
                        if isinstance(action, dict) and action.get('id') == 2:
                            alreadyLiked = action.get('acted', False)
                            canLike = action.get('can_act', False)
                            break
                    
                    allPosts.append({
                        "topicId": topicId,
                        "postId": postId,
                        "topicTitle": topicTitle,
                        "username": username,
                        "raw": raw,
                        "yours": yours,
                        "canLike": canLike,
                        "alreadyLiked": alreadyLiked,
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
    
    async def _analyzeSentimentSimple(self, topics: list) -> str:
        """
        简单情绪分析（不使用LLM）
        
        Args:
            topics: 话题列表（TopicInfo 对象或字典）
            
        Returns:
            情绪字符串
        """
        negativeKeywords = ["问题", "错误", "失败", "崩溃", "bug", "错误", "不好"]
        positiveKeywords = ["感谢", "分享", "成功", "解决", "推荐", "喜欢", "棒"]
        
        titles = []
        for t in topics:
            title = getattr(t, 'title', '') or (t.get('title', '') if isinstance(t, dict) else '')
            titles.append(str(title).lower())
        
        
        allText = " ".join(titles)
        
        negativeCount = sum(1 for kw in negativeKeywords if kw in allText)
        positiveCount = sum(1 for kw in positiveKeywords if kw in allText)
        
        if positiveCount > negativeCount + 2:
            return "积极"
        elif negativeCount > positiveCount + 2:
            return "消极"
        else:
            return "中性"
