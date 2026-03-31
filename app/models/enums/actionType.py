from enum import Enum


class ActionType(Enum):
    """
    智能体动作类型枚举
    
    Attributes:
        CREATE_TOPIC: 创建新话题
        REPLY_POST: 回复帖子
        LIKE_POST: 点赞帖子
        ANALYZE_SENTIMENT: 情绪分析
        AUDIT_CONTENT: 内容审核
    """
    CREATE_TOPIC = "create_topic"
    REPLY_POST = "reply_post"
    LIKE_POST = "like_post"
    ANALYZE_SENTIMENT = "analyze_sentiment"
    AUDIT_CONTENT = "audit_content"
