from typing import Any, Optional
from dataclasses import dataclass
import json

from app.agents.base import BaseAgent, AgentContext
from app.models.domain.action import Action, ActionResult
from app.models.enums.actionType import ActionType
from app.config import settings
from app.utils.skillLoader import loadSkillContent


@dataclass
class TopicDecision:
    """
    话题决策数据类
    
    Attributes:
        title: 话题标题
        content: 话题内容
        categoryId: 分类ID
    """
    title: str
    content: str
    categoryId: Optional[int] = None


class TopicAgent(BaseAgent):
    """
    发帖智能体
    
    负责创建新的社区话题，基于社区状态和热点生成高质量内容。
    
    Attributes:
        discourseClient: Discourse API 客户端
        topicHistory: 话题历史记录服务
    """
    
    def __init__(
        self,
        llmService: Optional[Any] = None,
        ruleEngine: Optional[Any] = None,
        discourseClient: Optional[Any] = None,
        topicHistory: Optional[Any] = None,
        skillName: Optional[str] = None,
    ):
        """
        初始化发帖智能体
        
        Args:
            llmService: LLM服务实例
            ruleEngine: 规则引擎实例
            discourseClient: Discourse API 客户端
            topicHistory: 话题历史记录服务
            skillName: 专属 Skill 名称（默认从配置读取）
        """
        super().__init__(
            name="TopicAgent",
            llmService=llmService,
            ruleEngine=ruleEngine,
        )
        self.discourseClient = discourseClient
        self.topicHistory = topicHistory
        self.skillName = skillName or settings.getSkill("topicAgent", "topic-agent-skill")
        self.supportedActionTypes = [ActionType.CREATE_TOPIC]
    
    async def decide(self, context: AgentContext) -> list[Action]:
        """
        决策方法：根据社区状态决定是否发帖及发帖内容
        
        Args:
            context: 智能体上下文
            
        Returns:
            待执行的动作列表
        """
        decisions = await self._generateTopicDecisions(context)
        
        actions: list[Action] = []
        for decision in decisions:
            action = Action(
                actionType=ActionType.CREATE_TOPIC,
                content=decision.content,
                metadata={
                    "title": decision.title,
                    "categoryId": decision.categoryId,
                },
            )
            actions.append(action)
        
        return actions
    
    async def execute(self, action: Action) -> ActionResult:
        """
        执行方法：创建话题
        
        Args:
            action: 待执行的动作
            
        Returns:
            动作执行结果
        """
        if not self.discourseClient:
            return ActionResult(
                success=False,
                action=action,
                errorMessage="Discourse客户端未配置",
            )
        
        title = action.metadata.get("title", "")
        content = action.content or ""
        categoryId = action.metadata.get("categoryId")
        
        # 如果没有指定分类，使用配置中的默认分类
        if not categoryId:
            from app.config import settings
            categoryId = settings.discourseDefaultCategoryId
        
        if not self._validateTopic(title, content):
            return ActionResult(
                success=False,
                action=action,
                errorMessage="话题标题或内容不符合要求",
            )
        
        try:
            result = await self.discourseClient.createTopic(
                title=title,
                raw=content,
                categoryId=categoryId,
            )
            
            if self.topicHistory:
                from app.models.domain.topic import TopicHistory
                from datetime import datetime
                topicId = result.get("topic_id") or result.get("id") or 0
                history = TopicHistory(
                    topicId=topicId,
                    title=title,
                    content=content,
                    createdAt=datetime.now(),
                )
                await self.topicHistory.add(history)
            
            return ActionResult(
                success=True,
                action=action,
                resultData=result,
            )
            
        except Exception as e:
            return ActionResult(
                success=False,
                action=action,
                errorMessage=str(e),
            )
    
    async def _generateTopicDecisions(self, context: AgentContext) -> list[TopicDecision]:
        """
        生成话题决策列表
        
        Args:
            context: 智能体上下文
            
        Returns:
            话题决策列表
        """
        if not self.llmService:
            return []
        
        recentTitles = [t.get("title", "") for t in context.recentTopics[:10]]
        
        prompt = self._buildPrompt(context, recentTitles)
        
        try:
            response = await self.llmService.ainvoke(prompt)
            responseText = str(getattr(response, "content", response))
            
            decision = self._parseResponse(responseText)
            
            if decision and self._isUnique(decision.title, recentTitles):
                return [decision]
                
        except Exception as e:
            self.logger.exception(f"生成话题决策失败: {e}")
        
        return []
    
    def _buildPrompt(self, context: AgentContext, recentTitles: list[str]) -> str:
        """
        构建LLM提示词
        
        Args:
            context: 智能体上下文
            recentTitles: 最近话题标题列表
            
        Returns:
            构建好的提示词
        """
        hotTopics = context.communityState.get("hotTopics", [])
        sentiment = context.communityState.get("sentiment", "中性")
        
        # 从配置获取参数
        minTitleLength = settings.getLimit("topic", "minTitleLength", 5)
        maxTitleLength = settings.getLimit("topic", "maxTitleLength", 255)
        minContentLength = settings.getLimit("topic", "minContentLength", 10)
        maxContentLength = settings.getLimit("topic", "maxContentLength", 10000)
        topicDomains = settings.getTopicDomains()
        
        # 加载 Skill 内容
        skillContent = loadSkillContent(self.skillName)
        skillRules = f"\n<skill>\n{skillContent}\n</skill>" if skillContent else ""
        
        # 尝试加载提示词模板
        template = settings.loadPrompt("topic_generation")
        
        if template:
            # 使用模板
            return template.format(
                hotTopics=hotTopics,
                sentiment=sentiment,
                recentTitles=recentTitles,
                communityName="社区",
                topicDomains=topicDomains,
                minTitleLength=minTitleLength,
                maxTitleLength=maxTitleLength,
                minContentLength=minContentLength,
                maxContentLength=maxContentLength,
            )
        
        
        # 回退到默认提示词
        return f"""
你是一个社区话题创作者，请根据社区状态生成一个新话题。
{skillRules}

社区状态：
- 热门话题：{hotTopics}
- 用户情绪：{sentiment}
- 最近已发话题（禁止重复）：{recentTitles}

要求：
1. 话题多样化：优先{topicDomains}
2. 必须避免与最近已发主题重复或近似
3. 标题长度{minTitleLength}-{maxTitleLength}字符
4. 内容长度{minContentLength}-{maxContentLength}字符

最终只输出JSON：
{{"title": "话题标题", "content": "话题内容"}}
""".strip()
    
    def _parseResponse(self, responseText: str) -> Optional[TopicDecision]:
        """
        解析LLM响应
        
        Args:
            responseText: LLM响应文本
            
        Returns:
            话题决策对象，解析失败返回None
        """
        try:
            text = responseText.strip()
            
            startIndex = text.find("{")
            endIndex = text.rfind("}")
            
            if startIndex != -1 and endIndex != -1 and endIndex > startIndex:
                jsonStr = text[startIndex:endIndex + 1]
                data = json.loads(jsonStr)
                
                title = str(data.get("title", "")).strip()
                content = str(data.get("content", "")).strip()
                
                if title and content:
                    return TopicDecision(title=title, content=content)
                    
        except Exception as e:
            self.logger.warning(f"解析响应失败: {e}")
        
        return None
    
    def _validateTopic(self, title: str, content: str) -> bool:
        """
        校验话题标题和内容
        
        Args:
            title: 话题标题
            content: 话题内容
            
        Returns:
            是否通过校验
        """
        if not title or not content:
            return False
        
        # 从配置获取参数
        minTitleLength = settings.getLimit("topic", "minTitleLength", 5)
        maxTitleLength = settings.getLimit("topic", "maxTitleLength", 255)
        minContentLength = settings.getLimit("topic", "minContentLength", 10)
        maxContentLength = settings.getLimit("topic", "maxContentLength", 10000)
        
        if len(title) < minTitleLength or len(title) > maxTitleLength:
            return False
        
        if len(content) < minContentLength or len(content) > maxContentLength:
            return False
        
        return True
    
    def _isUnique(self, title: str, recentTitles: list[str]) -> bool:
        """
        检查话题是否唯一（不重复）
        
        Args:
            title: 待检查的标题
            recentTitles: 最近话题标题列表
            
        Returns:
            是否唯一
        """
        normalizedTitle = self._normalizeTitle(title)
        
        for recent in recentTitles:
            normalizedRecent = self._normalizeTitle(recent)
            
            if normalizedTitle == normalizedRecent:
                return False
            
            if normalizedTitle in normalizedRecent or normalizedRecent in normalizedTitle:
                return False
        
        return True
    
    def _normalizeTitle(self, title: str) -> str:
        """
        标准化标题（用于去重比较）
        
        Args:
            title: 原始标题
            
        Returns:
            标准化后的标题
        """
        return "".join(
            ch for ch in title.lower().strip()
            if ch.isalnum() or "\u4e00" <= ch <= "\u9fff"
        )
