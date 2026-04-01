from typing import Any, Optional
import logging
import json
import httpx

from app.graph.state import AgentGraphState, ActionDecision
from app.agents.topicAgent import TopicAgent
from app.agents.socialAgent import SocialAgent
from app.utils.skillLoader import loadSkillContent, extractSkillRules
from app.config import settings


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
        maxActions: Optional[int] = None,
        maxReplies: Optional[int] = None,
    ):
        """
        初始化决策节点
        
        Args:
            topicAgent: 发帖智能体实例
            socialAgent: 社交智能体实例
            llmService: LLM服务实例
            maxActions: 单次最大动作数（默认从配置读取）
            maxReplies: 单次最大回复数（默认从配置读取）
        """
        self.topicAgent = topicAgent
        self.socialAgent = socialAgent
        self.llmService = llmService
        # 从配置读取默认值
        self.maxActions = maxActions if maxActions is not None else settings.getLimit("action", "maxPerRun", 3)
        self.maxReplies = maxReplies if maxReplies is not None else settings.getLimit("reply", "maxPerRun", 2)
        # 从配置读取 Skill 名称
        self.skillName = settings.getSkill("contentPolicy", "discourse-agent-content-policy")
        self.logger = logging.getLogger("graph.decision")
    
    async def __call__(self, state: dict[str, Any]) -> dict[str, Any]:
        """
        执行决策节点逻辑
        
        Args:
            state: 当前状态
            
        Returns:
            状态更新字典
        """
        self.logger.info("决策节点开始执行")
        
        try:
            # 将字典状态转换为 AgentGraphState
            graphState = AgentGraphState(**state) if isinstance(state, dict) else state
            decision = await self._makeDecision(graphState)
            
            self.logger.info(
                f"决策完成: 发帖={decision.createTopic is not None}, "
                f"点赞={len(decision.likes)}个, "
                f"回复={len(decision.replies)}条"
            )
            
            return {
                "decision": decision,
                "communityState": graphState.communityState,  # 保留 communityState
            }
            
        except Exception as e:
            self.logger.exception(f"决策节点执行失败: {e}")
            
            return {"decision": ActionDecision(), "errors": [f"决策失败: {str(e)}"]}
    
    async def _makeDecision(self, state: AgentGraphState) -> ActionDecision:
        """
        生成决策
            
        优先使用注入的智能体，否则回退到 LLM 直接调用。
            
        Args:
            state: 当前状态
                
        Returns:
            动作决策对象
        """
        # 如果有注入的智能体，优先使用
        if self.topicAgent or self.socialAgent:
            return await self._makeAgentDecision(state)
            
        # 回退到 LLM 直接调用
        if self.llmService:
            return await self._makeLlmDecision(state)
    
        return await self._makeSimpleDecision(state)
        
    async def _makeAgentDecision(self, state: AgentGraphState) -> ActionDecision:
        """
        使用注入的智能体生成决策
            
        Args:
            state: 当前状态
                
        Returns:
            动作决策对象
        """
        from app.agents.base import AgentContext
            
        communityState = state.communityState
            
        # 构建智能体上下文
        context = AgentContext(
            communityState={
                "hotTopics": communityState.hotTopics,
                "sentiment": communityState.sentiment,
                "activeUserCount": communityState.activeUserCount,
            },
            candidatePosts=communityState.candidatePosts,
            recentTopics=[{"title": t} for t in communityState.recentCreatedTopics],
        )
            
        decision = ActionDecision()
            
        # 使用 TopicAgent 决策发帖
        if self.topicAgent:
            try:
                self.logger.info("使用 TopicAgent 进行发帖决策...")
                actions = await self.topicAgent.decide(context)
                if actions:
                    action = actions[0]
                    decision.createTopic = {
                        "title": action.metadata.get("title", ""),
                        "content": action.content or "",
                    }
                    self.logger.info(f"TopicAgent 决策: {decision.createTopic.get('title', '')[:30]}...")
            except Exception as e:
                self.logger.warning(f"TopicAgent 决策失败: {e}")
            
            
        # 使用 SocialAgent 决策点赞和回复
        if self.socialAgent:
            try:
                self.logger.info("使用 SocialAgent 进行社交决策...")
                actions = await self.socialAgent.decide(context)
                    
                for action in actions:
                    from app.models.enums.actionType import ActionType
                    if action.actionType == ActionType.LIKE_POST:
                        decision.likes.append(action.targetId)
                    elif action.actionType == ActionType.REPLY_POST:
                        decision.replies.append({
                            "postId": action.targetId,
                            "content": action.content or "",
                        })
                    
                self.logger.info(f"SocialAgent 决策: 点赞={len(decision.likes)}个, 回复={len(decision.replies)}条")
            except Exception as e:
                self.logger.warning(f"SocialAgent 决策失败: {e}")
            
        # 如果智能体没有生成任何决策，回退到 LLM
        if not decision.createTopic and not decision.likes and not decision.replies:
            self.logger.info("智能体未生成决策，回退到 LLM 直接调用")
            if self.llmService:
                return await self._makeLlmDecision(state)
            return await self._makeSimpleDecision(state)
            
        return decision
    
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
        self.logger.info(f"LLM 提示词长度: {len(prompt)}")
        
        try:
            # 直接调用 DashScope API
            responseText = await self._callDashScope(prompt)
            
            if not responseText:
                self.logger.warning("LLM 返回空文本，回退到简单决策")
                return await self._makeSimpleDecision(state)

            return self._parseResponse(responseText)
            
        except Exception as e:
            self.logger.warning(f"LLM决策失败: {e}，回退到简单决策")
            return await self._makeSimpleDecision(state)
    
    async def _callDashScope(self, prompt: str) -> Optional[str]:
        """
        直接调用 DashScope API
        
        Args:
            prompt: 提示词
            
        Returns:
            响应文本或 None
        """
        from app.config import settings
        
        if not settings.llmApiKey:
            return None
            
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                response = await client.post(
                    'https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions',
                    headers={
                        'Authorization': f'Bearer {settings.llmApiKey}',
                        'Content-Type': 'application/json'
                    },
                    json={
                        'model': settings.llmModel,
                        'messages': [{'role': 'user', 'content': prompt}]
                    }
                )
                
                if response.status_code != 200:
                    self.logger.warning(f"DashScope API 错误: {response.status_code}")
                    return None
                    
                data = response.json()
                return data['choices'][0]['message']['content']
                
        except Exception as e:
            self.logger.warning(f"DashScope API 调用失败: {e}")
            return None

    def _buildPrompt(self, communityState) -> str:
        """
        构建LLM提示词
        
        Args:
            communityState: 社区状态
            
        Returns:
            构建好的提示词
        """
        # 获取热门话题和候选帖子
        hotTopics = communityState.hotTopics[:3] if communityState.hotTopics else []
        candidatePosts = communityState.candidatePosts[:5] if communityState.candidatePosts else []

        # 构建候选帖子信息供回复
        postsInfo = []
        for post in candidatePosts:
            postId = post.get("postId") or post.get("id")
            # 优先使用 topicTitle，兼容 title 字段
            title = (post.get("topicTitle") or post.get("title", ""))[:30]
            rawPreview = (post.get("raw") or "")[:50]
            if postId:
                postsInfo.append(f"postId={postId}, title={title}, preview={rawPreview}...")
        
        return f"""你是社区管理员，需要积极参与社区互动。

当前社区状态：
- 热门话题: {hotTopics}
- 用户情绪: {communityState.sentiment}
- 活跃用户: {communityState.activeUserCount}人

可回复的帖子：
{chr(10).join(postsInfo) if postsInfo else "暂无"}

【重要】你必须执行以下操作：
1. 创建一个新话题（create_topic）- 标题10-50字，内容50-200字，内容要有价值
   话题主题域优先：{settings.getTopicDomains()}
2. 从上面的帖子中选择1个进行回复（replies）- 回复内容20-100字，友好且相关

直接返回JSON格式：
{{"create_topic":{{"title":"你的标题","content":"你的内容"}},"likes":[],"replies":[{{"post_id":帖子ID,"content":"回复内容"}}]}}

注意：create_topic 和 replies 都必须有内容，不能为空或null。""".strip()

    def _loadSkillRules(self) -> str:
        """
        加载 Skill 软限制规则
        
        Returns:
            Skill 规则内容
        """
        skillContent = loadSkillContent(self.skillName)
        
        if not skillContent:
            self.logger.warning(f"Skill 文档未找到: {self.skillName}")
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
        for post in communityState.candidatePosts[:self.maxActions * 2]:  # 多获取一些，因为需要过滤
            # 跳过自己的帖子
            if post.get("yours", False):
                self.logger.debug(f"跳过自己的帖子: {post.get('postId')}")
                continue
                
            # 跳过已点赞的帖子
            if post.get("alreadyLiked", False):
                self.logger.debug(f"跳过已点赞的帖子: {post.get('postId')}")
                continue
                
            # 确保可以点赞
            if not post.get("canLike", True):
                continue
                
            postId = post.get("postId") or post.get("id")
            if postId and str(postId).isdigit():
                likes.append(int(postId))
                    
                if len(likes) >= self.maxActions:
                    break
            
        # 生成发帖决策（如果有 LLM 服务）
        createTopic = None
        if self.llmService and not communityState.recentCreatedTopics:
            createTopic = await self._generateTopicContent(communityState)
            
        self.logger.info(f"简单决策: 可点赞帖子数={len(likes)}, 发帖={'是' if createTopic else '否'}")
        return ActionDecision(likes=likes, createTopic=createTopic)

    async def _generateTopicContent(self, communityState) -> Optional[dict]:
        """
        使用 LLM 生成话题内容
        
        Args:
            communityState: 社区状态
            
        Returns:
            话题内容字典 {"title": ..., "content": ...} 或 None
        """
        try:
            prompt = f"""你是一个技术社区的内容创作者。请生成一个适合技术讨论区的话题。

要求：
1. 标题 10-50 字符
2. 内容 50-500 字符
3. 内容自然、有价值、引发讨论

参考热门话题：{communityState.hotTopics[:3]}

直接返回 JSON 格式：{{"title": "标题", "content": "内容"}}"""

            # 直接调用 DashScope API
            responseText = await self._callDashScope(prompt)
            
            if not responseText:
                self.logger.warning("LLM 返回空文本")
                return None
            
            # 解析 JSON
            text = responseText.strip()
            startIndex = text.find("{")
            endIndex = text.rfind("}")
            
            if startIndex == -1 or endIndex == -1:
                self.logger.warning(f"LLM 返回非 JSON 格式: {text[:100]}")
                return None
                
            jsonStr = text[startIndex:endIndex + 1]
            data = json.loads(jsonStr)
            
            title = str(data.get("title", "")).strip()
            content = str(data.get("content", "")).strip()
            
            if not title or not content:
                self.logger.warning("LLM 返回的标题或内容为空")
                return None
                
            self.logger.info(f"LLM 生成话题: {title}")
            return {"title": title, "content": content}
            
        except Exception as e:
            self.logger.warning(f"生成话题内容失败: {e}")
            return None
