from typing import Any, Optional
import logging
from dataclasses import dataclass

from langgraph.graph import StateGraph, END, START

from app.graph.state import AgentGraphState, WorkflowStatus
from app.graph.nodes.monitor import MonitorNode
from app.graph.nodes.decision import DecisionNode
from app.graph.nodes.executor import ExecutorNode
from app.graph.nodes.feedback import FeedbackNode


# 常量定义
DEFAULT_MAX_ACTIONS = 3
DEFAULT_MAX_REPLIES = 2


@dataclass
class WorkflowConfig:
    """
    工作流配置数据类
    
    Attributes:
        maxActions: 单次最大动作数
        maxReplies: 单次最大回复数
        enableTopicCreation: 是否启用发帖
        enableLikes: 是否启用点赞
        enableReplies: 是否启用回复
    """
    maxActions: int = DEFAULT_MAX_ACTIONS
    maxReplies: int = DEFAULT_MAX_REPLIES
    enableTopicCreation: bool = True
    enableLikes: bool = True
    enableReplies: bool = True


class AgentWorkflow:
    """
    智能体工作流
    
    使用 LangGraph 编排监控 -> 决策 -> 执行 -> 反馈的工作流。
    
    Attributes:
        config: 工作流配置
        llmService: LLM服务实例
        discourseClient: Discourse客户端实例
        logger: 日志记录器
    """
    
    def __init__(
        self,
        llmService: Optional[Any] = None,
        discourseClient: Optional[Any] = None,
        config: Optional[WorkflowConfig] = None,
    ):
        """
        初始化工作流
        
        Args:
            llmService: LLM服务实例
            discourseClient: Discourse客户端实例
            config: 工作流配置
        """
        self.llmService = llmService
        self.discourseClient = discourseClient
        self.config = config or WorkflowConfig()
        self.logger = logging.getLogger("graph.workflow")
        
        self._monitorNode: Optional[MonitorNode] = None
        self._decisionNode: Optional[DecisionNode] = None
        self._executorNode: Optional[ExecutorNode] = None
        self._feedbackNode: Optional[FeedbackNode] = None
        self._graph: Optional[StateGraph] = None
    
    def build(self) -> "AgentWorkflow":
        """
        构建工作流图
        
        Returns:
            self，支持链式调用
        """
        self._initializeNodes()
        
        self._graph = self._buildGraph()
        
        self.logger.info("工作流构建完成")
        
        return self
    
    def _initializeNodes(self) -> None:
        """
        初始化所有节点
        """
        self._monitorNode = MonitorNode(            
            discourseClient=self.discourseClient,
        )
        
        self._decisionNode = DecisionNode(
            llmService=self.llmService,
            maxActions=self.config.maxActions,
            maxReplies=self.config.maxReplies,
        )
        
        self._executorNode = ExecutorNode(
            discourseClient=self.discourseClient,
        )
        
        self._feedbackNode = FeedbackNode()
        
        self.logger.debug("节点初始化完成")
    
    def _buildGraph(self) -> StateGraph:
        """
        构建状态图
        
        Returns:
            编译后的状态图
        """
        builder = StateGraph(AgentGraphState)
        
        builder.add_node("monitor", self._monitorNode)
        builder.add_node("decision", self._decisionNode)
        builder.add_node("executor", self._executorNode)
        builder.add_node("feedback", self._feedbackNode)
        
        builder.add_edge(START, "monitor")
        builder.add_edge("monitor", "decision")
        builder.add_edge("decision", "executor")
        builder.add_edge("executor", "feedback")
        builder.add_edge("feedback", END)
        
        return builder.compile()
    
    async def run(self, initialState: Optional[dict[str, Any]] = None) -> AgentGraphState:
        """
        运行工作流
        
        Args:
            initialState: 初始状态，可选
            
        Returns:
            最终状态
        """
        if not self._graph:
            self.build()
        
        self.logger.info("工作流开始运行")
        
        state = AgentGraphState(**(initialState or {}))
        
        try:
            result = await self._graph.ainvoke(state)
            
            finalState = AgentGraphState(**result)
            
            self.logger.info(f"工作流运行完成: 状态={finalState.status.value}")
            
            return finalState
            
        except Exception as e:
            self.logger.exception(f"工作流运行失败: {e}")
            
            state.addError(f"工作流执行异常: {str(e)}")
            state.status = WorkflowStatus.FAILED
            
            return state
    
    async def runStream(self, initialState: Optional[dict[str, Any]] = None):
        """
        流式运行工作流
        
        Args:
            initialState: 初始状态，可选
            
        Yields:
            每个节点的执行事件
        """
        if not self._graph:
            self.build()
        
        self.logger.info("工作流开始流式运行")
        
        state = AgentGraphState(**(initialState or {}))
        
        try:
            async for event in self._graph.astream_events(state, version="v2"):
                kind = event.get("event")
                name = event.get("name", "")
                
                if kind == "on_chain_start":
                    self.logger.debug(f"节点开始: {name}")
                    yield {"type": "node_start", "node": name}
                
                elif kind == "on_chain_end":
                    self.logger.debug(f"节点完成: {name}")
                    yield {"type": "node_end", "node": name, "output": event.get("data", {}).get("output")}
                
                elif kind == "on_chain_error":
                    error = event.get("data", {}).get("error")
                    self.logger.error(f"节点错误: {name}, 错误: {error}")
                    yield {"type": "node_error", "node": name, "error": str(error)}
            
            self.logger.info("工作流流式运行完成")
            
        except Exception as e:
            self.logger.exception(f"工作流流式运行失败: {e}")
            yield {"type": "workflow_error", "error": str(e)}
    
    def updateLlmService(self, llmService: Any) -> None:
        """
        更新LLM服务
        
        Args:
            llmService: LLM服务实例
        """
        self.llmService = llmService
        
        if self._decisionNode:
            self._decisionNode.llmService = llmService
    
    def updateDiscourseClient(self, discourseClient: Any) -> None:
        """
        更新Discourse客户端
        
        Args:
            discourseClient: Discourse客户端实例
        """
        self.discourseClient = discourseClient
        
        if self._monitorNode:
            self._monitorNode.discourseClient = discourseClient
        
        if self._executorNode:
            self._executorNode.discourseClient = discourseClient
    
    def getGraph(self) -> Optional[StateGraph]:
        """
        获取状态图实例
        
        Returns:
            状态图实例，未构建返回None
        """
        return self._graph
    
    def getNodes(self) -> dict[str, Any]:
        """
        获取所有节点实例
        
        Returns:
            节点名称到实例的映射
        """
        return {
            "monitor": self._monitorNode,
            "decision": self._decisionNode,
            "executor": self._executorNode,
            "feedback": self._feedbackNode,
        }


def createWorkflow(
    llmService: Optional[Any] = None,
    discourseClient: Optional[Any] = None,
    maxActions: int = DEFAULT_MAX_ACTIONS,
    maxReplies: int = DEFAULT_MAX_REPLIES,
) -> AgentWorkflow:
    """
    创建工作流实例的便捷函数
    
    Args:
        llmService: LLM服务实例
        discourseClient: Discourse客户端实例
        maxActions: 单次最大动作数
        maxReplies: 单次最大回复数
        
    Returns:
        构建好的工作流实例
    """
    config = WorkflowConfig(
        maxActions=maxActions,
        maxReplies=maxReplies,
    )
    
    workflow = AgentWorkflow(
        llmService=llmService,
        discourseClient=discourseClient,
        config=config,
    )
    
    return workflow.build()
