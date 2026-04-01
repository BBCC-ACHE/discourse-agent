from typing import Any, Optional
import logging
from datetime import datetime

from app.graph.state import AgentGraphState, FeedbackData, WorkflowStatus


# 常量定义
DEFAULT_INSIGHTS_LIMIT = 5


class FeedbackNode:
    """
    反馈节点
    
    负责收集执行结果、生成洞察和建议，并记录工作流状态。
    
    Attributes:
        logger: 日志记录器
    """
    
    def __init__(self):
        """
        初始化反馈节点
        """
        self.logger = logging.getLogger("graph.feedback")
    
    async def __call__(self, state: dict[str, Any]) -> dict[str, Any]:
        """
        执行反馈节点逻辑
        
        Args:
            state: 当前状态
            
        Returns:
            状态更新字典
        """
        self.logger.info("反馈节点开始执行")
        
        try:
            # 将字典状态转换为 AgentGraphState
            graphState = AgentGraphState(**state) if isinstance(state, dict) else state
            feedback = await self._generateFeedback(graphState)
            
            self.logger.info(
                f"反馈生成完成: 洞察={len(feedback.insights)}条, "
                f"推荐={len(feedback.recommendations)}条"
            )
            
            return {
                "feedback": feedback,
                "status": WorkflowStatus.COMPLETED,
            }
            
        except Exception as e:
            self.logger.exception(f"反馈节点执行失败: {e}")
            
            return {
                "feedback": FeedbackData(),
                "status": WorkflowStatus.FAILED,
                "errors": [f"反馈生成失败: {str(e)}"],
            }
    
    async def _generateFeedback(self, state: AgentGraphState) -> FeedbackData:
        """
        生成反馈数据
        
        Args:
            state: 当前状态
            
        Returns:
            反馈数据对象
        """
        communityState = state.communityState
        executionResult = state.executionResult
        
        insights = self._generateInsights(communityState, executionResult)
        
        recommendations = self._generateRecommendations(communityState, executionResult)
        
        metrics = self._collectMetrics(state)
        
        return FeedbackData(
            insights=insights,
            recommendations=recommendations,
            metrics=metrics,
            generatedAt=datetime.now(),
        )
    
    def _generateInsights(self, communityState, executionResult) -> list[str]:
        """
        生成洞察
        
        Args:
            communityState: 社区状态
            executionResult: 执行结果
            
        Returns:
            洞察列表
        """
        insights: list[str] = []
        
        sentimentMap = {
            "积极": "社区氛围积极向上，用户活跃度较高",
            "中性": "社区氛围平稳，可考虑引入更多互动话题",
            "消极": "社区氛围略显消极，建议关注用户反馈",
        }
        insights.append(sentimentMap.get(communityState.sentiment, "社区情绪未知"))
        
        if communityState.activeUserCount > 10:
            insights.append(f"当前有{communityState.activeUserCount}位活跃用户，社区活跃度良好")
        elif communityState.activeUserCount > 5:
            insights.append(f"当前有{communityState.activeUserCount}位活跃用户，活跃度适中")
        elif communityState.activeUserCount > 0:
            insights.append(f"当前有{communityState.activeUserCount}位活跃用户，建议提升活跃度")
        
        if executionResult.createdTopic:
            insights.append("成功创建了新话题，有助于引导社区讨论")
        
        if executionResult.likesCount > 0:
            insights.append(f"完成了{executionResult.likesCount}次点赞互动")
        
        if executionResult.repliesCount > 0:
            insights.append(f"完成了{executionResult.repliesCount}条回复互动")
        
        return insights[:DEFAULT_INSIGHTS_LIMIT]
    
    def _generateRecommendations(self, communityState, executionResult) -> list[str]:
        """
        生成推荐
        
        Args:
            communityState: 社区状态
            executionResult: 执行结果
            
        Returns:
            推荐列表
        """
        recommendations: list[str] = []
        
        if communityState.sentiment == "消极":
            recommendations.append("建议发起积极话题，引导社区氛围好转")
        
        if not executionResult.createdTopic and communityState.activeUserCount < 5:
            recommendations.append("建议创建新话题以提升社区活跃度")
        
        if executionResult.likesCount < 2:
            recommendations.append("可增加点赞互动以提升用户积极性")
        
        if len(executionResult.errors) > 0:
            recommendations.append("部分动作执行失败，建议检查API配置或权限")
        
        if communityState.activeUserCount > 15:
            recommendations.append("社区活跃度较高，可考虑发起更多互动话题")
        
        return recommendations[:DEFAULT_INSIGHTS_LIMIT]
    
    def _collectMetrics(self, state: AgentGraphState) -> dict[str, Any]:
        """
        收集指标
        
        Args:
            state: 当前状态
            
        Returns:
            指标字典
        """
        return {
            "communitySentiment": state.communityState.sentiment,
            "activeUserCount": state.communityState.activeUserCount,
            "hotTopicsCount": len(state.communityState.hotTopics),
            "createdTopic": state.executionResult.createdTopic is not None,
            "likesCount": state.executionResult.likesCount,
            "repliesCount": state.executionResult.repliesCount,
            "errorsCount": len(state.executionResult.errors),
            "errors": state.executionResult.errors,
        }
    
    def _getSentimentInsight(self, sentiment: str) -> str:
        """
        获取情绪洞察
        
        Args:
            sentiment: 情绪字符串
            
        Returns:
            情绪洞察
        """
        sentimentMap = {
            "积极": "社区氛围积极向上，用户参与热情高",
            "中性": "社区氛围平稳，可考虑引入更多互动",
            "消极": "社区氛围略显消极，建议关注用户需求",
        }
        return sentimentMap.get(sentiment, "社区情绪未知")
