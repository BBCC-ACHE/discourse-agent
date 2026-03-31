from enum import Enum


class RuleType(Enum):
    """
    规则类型枚举
    
    Attributes:
        BLOCKLIST: 黑名单规则
        ALLOWLIST: 白名单规则
        LENGTH: 长度限制规则
        RATE_LIMIT: 频率限制规则
        COOLDOWN: 冷却时间规则
        DAILY_LIMIT: 每日限制规则
        SIMILARITY: 相似度检测规则
        PATTERN: 正则匹配规则
        QUALITY: 质量评分规则
    """
    BLOCKLIST = "blocklist"
    ALLOWLIST = "allowlist"
    LENGTH = "length"
    RATE_LIMIT = "rate_limit"
    COOLDOWN = "cooldown"
    DAILY_LIMIT = "daily_limit"
    SIMILARITY = "similarity"
    PATTERN = "pattern"
    QUALITY = "quality"


class RuleAction(Enum):
    """
    规则动作枚举
    
    Attributes:
        REJECT: 拒绝执行
        ADJUST: 调整内容
        WARN: 警告但允许
        QUEUE: 放入审核队列
    """
    REJECT = "reject"
    ADJUST = "adjust"
    WARN = "warn"
    QUEUE = "queue"


class RuleScope(Enum):
    """
    规则作用域枚举
    
    Attributes:
        CONTENT: 内容规则（针对文本内容）
        BEHAVIOR: 行为规则（针对操作频率）
        SECURITY: 安全规则（敏感词等）
    """
    CONTENT = "content"
    BEHAVIOR = "behavior"
    SECURITY = "security"
