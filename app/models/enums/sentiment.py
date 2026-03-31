from enum import Enum


class SentimentType(Enum):
    """
    情绪类型枚举
    
    Attributes:
        POSITIVE: 积极情绪
        NEUTRAL: 中性情绪
        NEGATIVE: 消极情绪
    """
    POSITIVE = "积极"
    NEUTRAL = "中性"
    NEGATIVE = "消极"
