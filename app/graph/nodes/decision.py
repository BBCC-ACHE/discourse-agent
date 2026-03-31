from typing import Any, Optional
import logging
import json

from app.graph.state import AgentGraphState, ActionDecision
from app.agents.topicAgent import TopicAgent
from app.agents.socialAgent import SocialAgent
from app.utils.skillLoader import loadSkillContent, extractSkillRules


# 常量定义
MAX_ACTIONS_PER_RUN = 3
MAX_REPLIES_PER_RUN = 2
SKILL_NAME = "discourse-agent-content-policy"  # Skill 文档名称


class DecisionNode:
    """
    决策节点
    
    负责根据社区状态生成动作决策，包括发帖、点赞、回复等。
    
    Attributes:
        topicAgent: 发帖智能体
        socialAgent: 社交智能体
        llmService: LLM服务
        logger: 日志记录器
    """
    
    def __init__(
        self,
        topicAgent: Optional[TopicAgent] = None,
        socialAgent: Optional[SocialAgent] = None,
        llmService: Optional[Any] = None,
        maxActions: int = MAX_ACTIONS_PER_RUN,
        maxReplies: int = MAX_REPLIES_PER_RUN,
    ):
        """
        初始化决策节点
        
        Args:
            topicAgent: 发帖智能体实例
            socialAgent: 社交智能体实例
            llmService: LLM服务实例
            maxActions: 单次最大动作数
            maxReplies: 单次最大回复数
        """
        self.topicAgent = topicAgent
        self.socialAgent = socialAgent
        self.llmService = llmService
        self.maxActions = maxActions
        self.maxReplies = maxReplies
        self.logger = logging.getLogger("graph.decision")
    
    async def __call__(self, state: AgentGraphState) -> dict[str, Any]:
        """
        执行决策节点逻辑
        
        Args:
            state: 当前状态
            
        Returns:
            状态更新字典
        """
        self.logger.info("决策节点开始执行")
        
        try:
            decision = await self._makeDecision(state)
            
            self.logger.info(
                f"决策完成: 发帖={decision.createTopic is not None}, "
                f"点赞={len(decision.likes)}个, "
                f"回复={len(decision.replies)}条"
            )
            
            return {"decision": decision}
            
        except Exception as e:
            self.logger.exception(f"决策节点执行失败: {e}")
            state.addError(f"决策失败: {str(e)}")
            
            return {"decision": ActionDecision()}
    
    async def _makeDecision(self, state: AgentGraphState) -> ActionDecision:
        """
        生成决策
        
        Args:
            state: 当前状态
            
        Returns:
            动作决策对象
        """
        if not self.llmService:
            return await self._makeSimpleDecision(state)
        
        return await self._makeLlmDecision(state)
    
    async def _makeLlmDecision(self, state: AgentGraphState) -> ActionDecision:
        """
        使用LLM生成决策
        
        Args:
            state: 当前状态
            
        Returns:
            动作决策对象
        """
        communityState = state.communityState
        
        prompt = self._buildPrompt(communityState)
        
        try:
            response = await self.llmService.ainvoke(prompt)
            responseText = str(getattr(response, "content", response))
            
            return self._parseResponse(responseText)
            
        except Exception as e:
            self.logger.warning(f"LLM决策失败: {e}")
            return ActionDecision()
    
    def _buildPrompt(self, communityState) -> str:
        """
        构建LLM提示词（包含 Skill 软限制规则）
        
        Args:
            communityState: 社区状态
            
        Returns:
            构建好的提示词
        """
        # 加载 Skill 软限制规则
        skillRules = self._loadSkillRules()
        
        return f"""
你是一个 Discourse 社区智能管理员，请根据社区状态决定接下来的动作。

{skillRules}

社区状态：
- 热门话题：{communityState.hotTopics}
- 用户情绪：{communityState.sentiment}
- 活跃用户数：{communityState.activeUserCount}
- 最近已发主题（禁止重复）：{communityState.recentCreatedTopics}

可操作帖子（用于点赞/回复，请只使用其中出现的 post_id）：
{json.dumps(communityState.candidatePosts[:40], ensure_ascii=False)}

最终只输出 JSON，不要输出其他文本：
{{
  "create_topic": {{"title": "...", "content": "..."}} 或 null,
  "likes": [123, 456],
  "replies": [
    {{"post_id": 123, "content": "..."}},
    {{"post_id": 456, "content": "..."}}
  ]
}}
""".strip()

    def _loadSkillRules(self) -> str:
        """
        加载 Skill 软限制规则
        
        Returns:
            Skill 规则内容
        """
        skillContent = loadSkillContent(SKILL_NAME)
        
        if not skillContent:
            self.logger.warning(f"Skill 文档未找到: {SKILL_NAME}")
            return self._getDefaultRules()
        
        rules = extractSkillRules(skillContent)
        
        if not rules:
            return self._getDefaultRules()
        
        return f"<content_policy>\n{rules}\n</content_policy>"

    def _getDefaultRules(self) -> str:
        """
        获取默认规则（Skill 加载失败时的备用）
        
        Returns:
            默认规则内容
        """
        return """<content_policy>
禁止事项：
- 政治敏感、赌博博彩、色情低俗内容
- 广告推销、代写代做、兼职刷单
- 争议性话题（宗教、种族、性别）

话题要求：
- 标题 10-50 字符，内容 50-500 字符
- 内容自然，避免机器人感

回复要求：
- 长度 20-200 字符
- 与原帖相关，语气友好

点赞限制：
- 每次最多 {self.maxActions} 个
</content_policy>"""
    
    def _parseResponse(self, responseText: str) -> ActionDecision:
        """
        解析LLM响应
        
        Args:
            responseText: LLM响应文本
            
        Returns:
            动作决策对象
        """
        try:
            text = responseText.strip()
            startIndex = text.find("{")
            endIndex = text.rfind("}")
            
            if startIndex == -1 or endIndex == -1:
                return ActionDecision()
            
            jsonStr = text[startIndex:endIndex + 1]
            data = json.loads(jsonStr)
            
            createTopic = data.get("create_topic")
            if createTopic is not None and not isinstance(createTopic, dict):
                createTopic = None
            
            likes = data.get("likes") or []
            likes = [int(x) for x in likes if str(x).isdigit()][:self.maxActions]
            
            replies = []
            for item in (data.get("replies") or [])[:self.maxReplies]:
                if not isinstance(item, dict):
                    continue
                postId = item.get("post_id")
                content = str(item.get("content") or "").strip()
                if str(postId).isdigit() and content:
                    replies.append({"postId": int(postId), "content": content})
            
            return ActionDecision(
                createTopic=createTopic,
                likes=likes,
                replies=replies,
            )
            
        except Exception as e:
            self.logger.warning(f"解析响应失败: {e}")
            return ActionDecision()
    
    async def _makeSimpleDecision(self, state: AgentGraphState) -> ActionDecision:
        """
        简单决策（不使用LLM）
        
        Args:
            state: 当前状态
            
        Returns:
            动作决策对象
        """
        communityState = state.communityState
        
        likes: list[int] = []
        for post in communityState.candidatePosts[:self.maxActions]:
            postId = post.get("postId") or post.get("id")
            if postId and str(postId).isdigit():
                likes.append(int(postId))
        
        return ActionDecision(likes=likes)
