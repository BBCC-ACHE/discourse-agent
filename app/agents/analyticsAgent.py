from typing import Any, Optional
from dataclasses import dataclass

from app.agents.base import BaseAgent, AgentContext
from app.models.domain.action import Action, ActionResult
from app.models.enums.actionType import ActionType
from app.models.enums.sentiment import SentimentType


# 常量定义
SENTIMENT_ANALYSIS_TOPICS_LIMIT = 10 # 情绪分析话题限制
DEFAULT_USER_ACTIVITY_THRESHOLD = 5 # 默认用户活跃阈值


@dataclass
class AnalyticsResult:
    """
    分析结果数据类
    
    Attributes:
        sentiment: 社区情绪
        activeUserCount: 活跃用户数
        hotTopics: 热门话题列表
        insights: 分析洞察
    """
    sentiment: SentimentType = SentimentType.NEUTRAL
    activeUserCount: int = 0
    hotTopics: list[str] = None
    insights: list[str] = None
    
    def __post_init__(self):
        '''
        问题：直接用 None 作为默认值
        hotTopics: list[str] = None  # 创建对象后是 None，不是列表
        '''
        if self.hotTopics is None:
            self.hotTopics = [] # 创建对象后是 None，不是列表
        if self.insights is None:
            self.insights = []


class AnalyticsAgent(BaseAgent):
    """
    数据分析智能体
    
    负责分析社区状态、情绪趋势和用户活跃度。
    
    Attributes:
        discourseClient: Discourse API 客户端
    """
    
    def __init__(
        self,
        llmService: Optional[Any] = None,
        ruleEngine: Optional[Any] = None,
        discourseClient: Optional[Any] = None,
    ):
        """
        初始化数据分析智能体
        
        Args:
            llmService: LLM服务实例
            ruleEngine: 规则引擎实例
            discourseClient: Discourse API 客户端
        """
        super().__init__(
            name="AnalyticsAgent",
            llmService=llmService,
            ruleEngine=ruleEngine,
        )
        self.discourseClient = discourseClient
        self.supportedActionTypes = [ActionType.ANALYZE_SENTIMENT]
    
    async def decide(self, context: AgentContext) -> list[Action]:
        """
        决策方法：生成分析动作
        
        Args:
            context: 智能体上下文
            
        Returns:
            待执行的动作列表
        """
        action = Action(
            actionType=ActionType.ANALYZE_SENTIMENT,
            metadata={"triggerContext": context.communityState},
        )
        return [action]
    
    async def execute(self, action: Action) -> ActionResult:
        """
        执行方法：执行社区分析
        
        Args:
            action: 待执行的动作
            
        Returns:
            动作执行结果
        """
        try:
            result = await self.analyzeCommunity()
            
            return ActionResult(
                success=True,
                action=action,
                resultData=result.toDict() if hasattr(result, "toDict") else result,
            )
            
        except Exception as e:
            return ActionResult(
                success=False,
                action=action,
                errorMessage=str(e),
            )
    
    async def analyzeCommunity(self) -> AnalyticsResult:
        """
        分析社区状态
        
        Returns:
            分析结果对象
        """
        if not self.discourseClient:
            return AnalyticsResult()
        
        try:
            topics = await self.discourseClient.fetchLatestTopics(limit=20)
            
            sentiment = await self._analyzeSentiment(topics)
            
            allPosts = await self._fetchPostsFromTopics(topics)
            activeUserCount = self._countActiveUsers(allPosts)
            
            hotTopics = [str(t.get("title", "")) for t in topics[:5]]
            
            insights = await self._generateInsights(sentiment, activeUserCount, hotTopics)
            
            return AnalyticsResult(
                sentiment=sentiment,
                activeUserCount=activeUserCount,
                hotTopics=hotTopics,
                insights=insights,
            )
            
        except Exception as e:
            self.logger.exception(f"分析社区失败: {e}")
            return AnalyticsResult()
    
    async def _analyzeSentiment(self, topics: list[dict]) -> SentimentType:
        """
        分析社区情绪
        
        Args:
            topics: 话题列表
            
        Returns:
            情绪类型
        """
        if not self.llmService or not topics:
            return SentimentType.NEUTRAL
        
        titles = [str(t.get("title", "")) for t in topics[:SENTIMENT_ANALYSIS_TOPICS_LIMIT]]
        
        prompt = f"""
你是社区分析助手。请根据以下话题标题判断社区总体情绪。
只输出一个词：积极 / 中性 / 消极。

话题标题：{titles}
""".strip()
        
        try:
            response = await self.llmService.ainvoke(prompt)
            text = str(getattr(response, "content", response)).strip()
            
            if "积极" in text:
                return SentimentType.POSITIVE
            elif "消极" in text:
                return SentimentType.NEGATIVE
            else:
                return SentimentType.NEUTRAL
                
        except Exception as e:
            self.logger.warning(f"情绪分析失败: {e}")
            return SentimentType.NEUTRAL
    
    async def _fetchPostsFromTopics(self, topics: list[dict]) -> list[dict]:
        """
        从话题中获取帖子
        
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
                allPosts.extend(posts)
            except Exception as e:
                self.logger.warning(f"获取话题帖子失败 topic={topicId}: {e}")
        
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
    
    async def _generateInsights(
        self,
        sentiment: SentimentType,
        activeUserCount: int,
        hotTopics: list[str],
    ) -> list[str]:
        """
        生成分析洞察
        
        Args:
            sentiment: 情绪类型
            activeUserCount: 活跃用户数
            hotTopics: 热门话题列表
            
        Returns:
            洞察列表
        """
        insights: list[str] = []
        
        sentimentMap = {
            SentimentType.POSITIVE: "社区氛围积极向上",
            SentimentType.NEUTRAL: "社区氛围平稳中性",
            SentimentType.NEGATIVE: "社区氛围略显消极，建议关注",
        }
        insights.append(sentimentMap.get(sentiment, "社区情绪未知"))
        
        if activeUserCount > DEFAULT_USER_ACTIVITY_THRESHOLD:
            insights.append(f"当前有{activeUserCount}位活跃用户，社区活跃度较高")
        elif activeUserCount > 0:
            insights.append(f"当前有{activeUserCount}位活跃用户，可考虑提升活跃度")
        
        if hotTopics:
            insights.append(f"热门话题: {', '.join(hotTopics[:3])}")
        
        return insights
    
    def getCommunityState(self, analyticsResult: AnalyticsResult) -> dict[str, Any]:
        """
        获取社区状态字典
        
        Args:
            analyticsResult: 分析结果
            
        Returns:
            社区状态字典
        """
        return {
            "sentiment": analyticsResult.sentiment.value,
            "activeUserCount": analyticsResult.activeUserCount,
            "hotTopics": analyticsResult.hotTopics,
            "insights": analyticsResult.insights,
        }
