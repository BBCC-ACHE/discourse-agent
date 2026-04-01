from typing import Any, Optional
from dataclasses import dataclass
import json

from app.agents.base import BaseAgent, AgentContext
from app.models.domain.action import Action, ActionResult
from app.models.enums.actionType import ActionType
from app.config import settings
from app.utils.skillLoader import loadSkillContent


@dataclass
class ReplyDecision:
    """
    回复决策数据类
    
    Attributes:
        postId: 目标帖子ID
        content: 回复内容
        topicId: 所属话题ID
    """
    postId: int
    content: str
    topicId: Optional[int] = None


class SocialAgent(BaseAgent):
    """
    社交互动智能体
    
    负责点赞帖子和回复帖子，维护社区互动活跃度。
    
    Attributes:
        discourseClient: Discourse API 客户端
        maxLikes: 单次最大点赞数
        maxReplies: 单次最大回复数
    """
    
    def __init__(
        self,
        llmService: Optional[Any] = None,
        ruleEngine: Optional[Any] = None,
        discourseClient: Optional[Any] = None,
        maxLikes: Optional[int] = None,
        maxReplies: Optional[int] = None,
        skillName: Optional[str] = None,
    ):
        """
        初始化社交互动智能体
        
        Args:
            llmService: LLM服务实例
            ruleEngine: 规则引擎实例
            discourseClient: Discourse API 客户端
            maxLikes: 单次最大点赞数（默认从配置读取）
            maxReplies: 单次最大回复数（默认从配置读取）
            skillName: 专属 Skill 名称（默认从配置读取）
        """
        super().__init__(
            name="SocialAgent",
            llmService=llmService,
            ruleEngine=ruleEngine,
        )
        self.discourseClient = discourseClient
        # 从配置读取默认值
        self.maxLikes = maxLikes if maxLikes is not None else settings.getLimit("like", "maxPerRun", 5)
        self.maxReplies = maxReplies if maxReplies is not None else settings.getLimit("reply", "maxPerRun", 2)
        self.skillName = skillName or settings.getSkill("socialAgent", "social-agent-skill")
        self.supportedActionTypes = [ActionType.LIKE_POST, ActionType.REPLY_POST]
    
    async def decide(self, context: AgentContext) -> list[Action]:
        """
        决策方法：根据社区状态决定点赞和回复
        
        Args:
            context: 智能体上下文
            
        Returns:
            待执行的动作列表
        """
        actions: list[Action] = []
        
        likeActions = await self._decideLikes(context)
        actions.extend(likeActions[:self.maxLikes])
        
        replyActions = await self._decideReplies(context)
        actions.extend(replyActions[:self.maxReplies])
        
        return actions
    
    async def execute(self, action: Action) -> ActionResult:
        """
        执行方法：执行点赞或回复
        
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
        
        try:
            if action.actionType == ActionType.LIKE_POST:
                return await self._executeLike(action)
            elif action.actionType == ActionType.REPLY_POST:
                return await self._executeReply(action)
            else:
                return ActionResult(
                    success=False,
                    action=action,
                    errorMessage=f"不支持的动作类型: {action.actionType.value}",
                )
                
        except Exception as e:
            return ActionResult(
                success=False,
                action=action,
                errorMessage=str(e),
            )
    
    async def _decideLikes(self, context: AgentContext) -> list[Action]:
        """
        决策点赞动作
        
        Args:
            context: 智能体上下文
            
        Returns:
            点赞动作列表
        """
        candidatePosts = context.candidatePosts
        if not candidatePosts:
            return []
        
        actions: list[Action] = []
        
        postIds = [p.get("postId") or p.get("id") for p in candidatePosts[:self.maxLikes]]
        
        for postId in postIds:
            if postId and str(postId).isdigit():
                actions.append(Action(
                    actionType=ActionType.LIKE_POST,
                    targetId=int(postId),
                ))
        
        return actions
    
    async def _decideReplies(self, context: AgentContext) -> list[Action]:
        """
        决策回复动作
        
        Args:
            context: 智能体上下文
            
        Returns:
            回复动作列表
        """
        if not self.llmService or not context.candidatePosts:
            return []
        
        candidatePosts = context.candidatePosts[:5]
        
        prompt = self._buildReplyPrompt(candidatePosts)
        
        try:
            response = await self.llmService.ainvoke(prompt)
            responseText = str(getattr(response, "content", response))
            
            decisions = self._parseReplyResponse(responseText)
            
            postToTopic = {
                p.get("postId") or p.get("id"): p.get("topicId") or p.get("topic_id")
                for p in context.candidatePosts
            }
            
            actions: list[Action] = []
            for decision in decisions[:self.maxReplies]:
                topicId = postToTopic.get(decision.postId)
                actions.append(Action(
                    actionType=ActionType.REPLY_POST,
                    targetId=decision.postId,
                    content=decision.content,
                    metadata={"topicId": topicId},
                ))
            
            return actions
            
        except Exception as e:
            self.logger.exception(f"决策回复失败: {e}")
            return []
    
    def _buildReplyPrompt(self, candidatePosts: list[dict]) -> str:
        """
        构建回复决策提示词
        
        Args:
            candidatePosts: 候选帖子列表
            
        Returns:
            构建好的提示词
        """
        postsJson = json.dumps(candidatePosts, ensure_ascii=False)
        
        # 从配置获取参数
        minLength = settings.getLimit("reply", "minLength", 10)
        maxLength = settings.getLimit("reply", "maxLength", 1000)
        
        # 加载 Skill 内容
        from app.utils.skillLoader import loadSkillContent
        skillContent = loadSkillContent(self.skillName)
        skillRules = f"\n<skill>\n{skillContent}\n</skill>" if skillContent else ""
        
        # 尝试加载提示词模板
        template = settings.loadPrompt("reply_generation")
        
        if template:
            return template.format(
                postsJson=postsJson,
                minLength=minLength,
                maxLength=maxLength,
                maxReplies=self.maxReplies,
            )
        
        # 回退到默认提示词
        return f"""
你是一个社区互动助手，请选择合适的帖子进行回复。
{skillRules}

可操作帖子（只使用其中出现的post_id/id）：
{postsJson}

要求：
1. 回复内容自然，不像机器人模板
2. 回复内容长度{minLength}-{maxLength}字符
3. 最多选择{self.maxReplies}个帖子回复

最终只输出JSON数组：
[
  {{"post_id": 123, "content": "回复内容"}}
]
""".strip()
    
    def _parseReplyResponse(self, responseText: str) -> list[ReplyDecision]:
        """
        解析回复决策响应
        
        Args:
            responseText: LLM响应文本
            
        Returns:
            回复决策列表
        """
        decisions: list[ReplyDecision] = []
        
        try:
            text = responseText.strip()
            startIndex = text.find("[")
            endIndex = text.rfind("]")
            
            if startIndex != -1 and endIndex != -1:
                jsonStr = text[startIndex:endIndex + 1]
                dataList = json.loads(jsonStr)
                
                for item in dataList:
                    if not isinstance(item, dict):
                        continue
                    
                    postId = item.get("post_id")
                    content = str(item.get("content", "")).strip()
                    
                    if postId and str(postId).isdigit() and content:
                        maxLength = settings.getLimit("reply", "maxLength", 1000)
                        decisions.append(ReplyDecision(
                            postId=int(postId),
                            content=content[:maxLength],
                        ))
                        
        except Exception as e:
            self.logger.warning(f"解析回复响应失败: {e}")
        
        return decisions
    
    async def _executeLike(self, action: Action) -> ActionResult:
        """
        执行点赞
        
        Args:
            action: 点赞动作
            
        Returns:
            执行结果
        """
        postId = action.targetId
        
        if not postId:
            return ActionResult(
                success=False,
                action=action,
                errorMessage="缺少帖子ID",
            )
        
        result = await self.discourseClient.likePost(postId=postId)
        
        return ActionResult(
            success=True,
            action=action,
            resultData=result,
        )
    
    async def _executeReply(self, action: Action) -> ActionResult:
        """
        执行回复
        
        Args:
            action: 回复动作
            
        Returns:
            执行结果
        """
        topicId = action.metadata.get("topicId")
        content = action.content
        
        if not topicId or not content:
            return ActionResult(
                success=False,
                action=action,
                errorMessage="缺少话题ID或回复内容",
            )
        
        result = await self.discourseClient.replyToTopic(
            topicId=topicId,
            raw=content,
        )
        
        return ActionResult(
            success=True,
            action=action,
            resultData=result,
        )
