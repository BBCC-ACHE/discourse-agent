from enum import Enum


class WorkflowStatus(Enum):
    """
    工作流状态枚举
    
    Attributes:
        PENDING: 待执行
        RUNNING: 运行中
        COMPLETED: 已完成
        FAILED: 失败
    """
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
