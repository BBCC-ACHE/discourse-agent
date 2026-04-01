from typing import Any, Optional
import logging

from app.graph.state import AgentGraphState, ExecutionResult


class ExecutorNode:
    """
    执行节点
    
    负责执行决策节点生成的动作，包括发帖、点赞、回复。
    
    Attributes:
        discourseClient: Discourse客户端
        topicHistory: 话题历史记录服务
        logger: 日志记录器
    """
    
    def __init__(
        self,
        topicAgent: Optional[Any] = None,
        socialAgent: Optional[Any] = None,
        discourseClient: Optional[Any] = None,
        topicHistory: Optional[Any] = None,
    ):
        """
        初始化执行节点
        
        Args:
            topicAgent: 发帖智能体实例
            socialAgent: 社交智能体实例
            discourseClient: Discourse客户端实例
            topicHistory: 话题历史记录服务
        """
        self.topicAgent = topicAgent
        self.socialAgent = socialAgent
        self.discourseClient = discourseClient
        self.topicHistory = topicHistory
        self.logger = logging.getLogger("graph.executor")
    
    async def __call__(self, state: dict[str, Any]) -> dict[str, Any]:
        """
        执行执行节点逻辑
        
        Args:
            state: 当前状态
            
        Returns:
            状态更新字典
        """
        self.logger.info("执行节点开始执行")
        
        try:
            # 将字典状态转换为 AgentGraphState
            graphState = AgentGraphState(**state) if isinstance(state, dict) else state
            result = await self._executeActions(graphState)
            
            self.logger.info(
                f"执行完成: 发帖={result.createdTopic is not None}, "
                f"点赞={result.likesCount}个, "
                f"回复={result.repliesCount}条, "
                f"错误={len(result.errors)}个"
            )
            
            return {"executionResult": result}
            
        except Exception as e:
            self.logger.exception(f"执行节点执行失败: {e}")
            
            return {
                "executionResult": ExecutionResult(
                    success=False,
                    errors=[str(e)],
                )
            }
    
    async def _executeActions(self, state: AgentGraphState) -> ExecutionResult:
        """
        执行所有动作
            
        优先使用注入的智能体执行，否则直接调用 discourseClient。
            
        Args:
            state: 当前状态
                
        Returns:
            执行结果对象
        """
        decision = state.decision
        communityState = state.communityState
            
        result = ExecutionResult()
    
        self.logger.debug(f"candidatePosts 数量: {len(communityState.candidatePosts)}")
                    
        postToTopic = {}
        for p in communityState.candidatePosts:
            postId = p.get("postId")
            topicId = p.get("topicId")
            if postId and topicId:
                postToTopic[int(postId)] = int(topicId)
    
        self.logger.debug(f"postToTopic 映射数量: {len(postToTopic)}")
            
        # 执行发帖
        if decision.createTopic:
            if self.topicAgent:
                # 使用 TopicAgent 执行
                topicResult = await self._executeViaTopicAgent(decision.createTopic)
            else:
                # 直接调用 discourseClient
                topicResult = await self._executeCreateTopic(decision.createTopic)
                
            if topicResult:
                result.createdTopic = topicResult
                if self.topicHistory:
                    from app.models.domain.topic import TopicHistory
                    from datetime import datetime
                    topicHistory = TopicHistory(
                        topicId=topicResult.get("topic_id") or topicResult.get("id") or 0,
                        title=topicResult.get("title", ""),
                        content=decision.createTopic.get("content", ""),
                        createdAt=datetime.now(),
                    )
                    await self.topicHistory.add(topicHistory)
            else:
                result.errors.append("创建话题失败")
            
        # 执行点赞
        for postId in decision.likes:
            try:
                if self.socialAgent:
                    await self._executeLikeViaAgent(postId)
                else:
                    await self._executeLike(postId)
                result.likesCount += 1
            except Exception as e:
                result.errors.append(f"点赞失败 postId={postId}: {str(e)}")
            
        # 执行回复
        for reply in decision.replies:
            postId = reply.get("postId") or reply.get("post_id")
            content = reply.get("content", "")
            topicId = postToTopic.get(postId)
                
            if not topicId:
                self.logger.warning(f"回复跳过，未找到 postId={postId} 对应的 topicId, 可用映射: {list(postToTopic.keys())[:5]}")
                result.errors.append(f"回复跳过，未找到帖子对应的topicId postId={postId}")
                continue
                
            try:
                if self.socialAgent:
                    await self._executeReplyViaAgent(postId, topicId, content)
                else:
                    await self._executeReply(topicId, content)
                result.repliesCount += 1
            except Exception as e:
                result.errors.append(f"回复失败 postId={postId}: {str(e)}")
            
        result.success = len(result.errors) == 0 or (result.likesCount > 0 or result.repliesCount > 0)
    
        return result
        
    async def _executeViaTopicAgent(self, createData: dict) -> Optional[dict[str, Any]]:
        """
        通过 TopicAgent 执行发帖
            
        Args:
            createData: 创建数据
                
        Returns:
            创建结果，失败返回None
        """
        from app.models.domain.action import Action
        from app.models.enums.actionType import ActionType
            
        action = Action(
            actionType=ActionType.CREATE_TOPIC,
            content=createData.get("content", ""),
            metadata={
                "title": createData.get("title", ""),
                "categoryId": createData.get("categoryId"),
            },
        )
            
        result = await self.topicAgent.execute(action)
        if result.success:
            self.logger.info(f"TopicAgent 发帖成功: {createData.get('title', '')[:30]}")
            return result.resultData
        else:
            self.logger.warning(f"TopicAgent 发帖失败: {result.errorMessage}")
            return None
        
    async def _executeLikeViaAgent(self, postId: int) -> None:
        """
        通过 SocialAgent 执行点赞
            
        Args:
            postId: 帖子ID
        """
        from app.models.domain.action import Action
        from app.models.enums.actionType import ActionType
            
        action = Action(
            actionType=ActionType.LIKE_POST,
            targetId=postId,
        )
            
        result = await self.socialAgent.execute(action)
        if result.success:
            self.logger.info(f"SocialAgent 点赞成功: postId={postId}")
        else:
            raise RuntimeError(result.errorMessage or "点赞失败")
        
    async def _executeReplyViaAgent(self, postId: int, topicId: int, content: str) -> None:
        """
        通过 SocialAgent 执行回复
            
        Args:
            postId: 帖子ID
            topicId: 话题ID
            content: 回复内容
        """
        from app.models.domain.action import Action
        from app.models.enums.actionType import ActionType
            
        action = Action(
            actionType=ActionType.REPLY_POST,
            targetId=postId,
            content=content,
            metadata={"topicId": topicId},
        )
            
        result = await self.socialAgent.execute(action)
        if result.success:
            self.logger.info(f"SocialAgent 回复成功: topicId={topicId}")
        else:
            raise RuntimeError(result.errorMessage or "回复失败")
    
    async def _executeCreateTopic(self, createData: dict) -> Optional[dict[str, Any]]:
        """
        执行创建话题
        
        Args:
            createData: 创建数据
            
        Returns:
            创建结果，失败返回None
        """
        if not self.discourseClient:
            self.logger.warning("Discourse客户端未配置")
            return None
        
        from app.config import settings
        
        title = str(createData.get("title") or "").strip()
        content = str(createData.get("content") or "").strip()
        categoryId = createData.get("categoryId") or createData.get("category_id") or settings.discourseDefaultCategoryId
        
        if not title or not content:
            self.logger.warning("话题标题或内容为空")
            return None
        
        try:
            result = await self.discourseClient.createTopic(
                title=title,
                raw=content,
                categoryId=categoryId,
            )
            return result
            
        except Exception as e:
            self.logger.error(f"创建话题失败: {e}")
            return None
    
    async def _executeLike(self, postId: int) -> dict[str, Any]:
        """
        执行点赞
        
        Args:
            postId: 帖子ID
            
        Returns:
            点赞结果
        """
        if not self.discourseClient:
            raise RuntimeError("Discourse客户端未配置")
        
        return await self.discourseClient.likePost(postId=postId)
    
    async def _executeReply(self, topicId: int, content: str) -> dict[str, Any]:
        """
        执行回复
        
        Args:
            topicId: 话题ID
            content: 回复内容
            
        Returns:
            回复结果
        """
        if not self.discourseClient:
            raise RuntimeError("Discourse客户端未配置")
        
        return await self.discourseClient.replyToTopic(
            topicId=topicId,
            raw=content,
        )
