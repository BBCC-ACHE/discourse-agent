from typing import Any, Optional
import logging
import re
from datetime import datetime, timedelta
import json

from app.models.domain.action import Action
from app.models.domain.rule import (
    RuleDefinition,
    RuleCheckResult,
    RuleViolation,
    RateLimitState,
)
from app.models.enums.ruleType import RuleType, RuleAction, RuleScope
from app.models.enums.actionType import ActionType


# 常量定义
DEFAULT_RATE_LIMIT_WINDOW = 3600  # 默认时间窗口1小时
DEFAULT_MAX_VIOLATIONS = 100      # 最大违规记录数
SENSITIVE_WORDS_DEFAULT = [
    "广告", "推销", "代写", "代做", "兼职", "刷单",
    "赌博", "博彩", "彩票", "投注",
]


class RuleEngine:
    """
    规则引擎核心类
    
    负责管理规则、执行规则检查、记录违规行为。
    
    Attributes:
        rules: 规则字典
        rateLimitStates: 频率限制状态字典
        violations: 违规记录列表
        logger: 日志记录器
    """
    
    def __init__(self):
        """
        初始化规则引擎
        """
        self.rules: dict[str, RuleDefinition] = {}
        self.rateLimitStates: dict[str, RateLimitState] = {}
        self.violations: list[RuleViolation] = []
        self.logger = logging.getLogger("rule_engine")
        
        self._initializeDefaultRules()
    
    def _initializeDefaultRules(self) -> None:
        """
        初始化默认规则
        """
        defaultRules = [
            RuleDefinition(
                ruleId="content_blocklist",
                name="敏感词过滤",
                ruleType=RuleType.BLOCKLIST,
                scope=RuleScope.SECURITY,
                action=RuleAction.REJECT,
                priority=10,
                config={"words": SENSITIVE_WORDS_DEFAULT},
                description="过滤敏感词汇",
            ),
            RuleDefinition(
                ruleId="content_length",
                name="内容长度限制",
                ruleType=RuleType.LENGTH,
                scope=RuleScope.CONTENT,
                action=RuleAction.ADJUST,
                priority=20,
                config={"minLength": 5, "maxLength": 10000},
                description="限制内容长度在5-10000字符",
            ),
            RuleDefinition(
                ruleId="behavior_rate_limit",
                name="操作频率限制",
                ruleType=RuleType.RATE_LIMIT,
                scope=RuleScope.BEHAVIOR,
                action=RuleAction.REJECT,
                priority=30,
                config={
                    "maxCount": 10,
                    "windowSeconds": 3600,
                },
                description="每小时最多10次操作",
            ),
            RuleDefinition(
                ruleId="behavior_daily_limit",
                name="每日发帖限制",
                ruleType=RuleType.DAILY_LIMIT,
                scope=RuleScope.BEHAVIOR,
                action=RuleAction.REJECT,
                priority=25,
                config={"maxCount": 20},
                description="每日最多发帖20次",
            ),
            RuleDefinition(
                ruleId="behavior_cooldown",
                name="操作冷却时间",
                ruleType=RuleType.COOLDOWN,
                scope=RuleScope.BEHAVIOR,
                action=RuleAction.REJECT,
                priority=35,
                config={"intervalSeconds": 300},
                description="操作间隔至少5分钟",
            ),
        ]
        
        for rule in defaultRules:
            self.addRule(rule)
        
        self.logger.info(f"已初始化 {len(self.rules)} 条默认规则")
    
    def addRule(self, rule: RuleDefinition) -> None:
        """
        添加规则
        
        Args:
            rule: 规则定义
        """
        self.rules[rule.ruleId] = rule
        self.logger.debug(f"添加规则: {rule.name} (ID={rule.ruleId})")
    
    def removeRule(self, ruleId: str) -> bool:
        """
        移除规则
        
        Args:
            ruleId: 规则ID
            
        Returns:
            是否移除成功
        """
        if ruleId in self.rules:
            del self.rules[ruleId]
            self.logger.debug(f"移除规则: {ruleId}")
            return True
        return False
    
    def getRule(self, ruleId: str) -> Optional[RuleDefinition]:
        """
        获取规则
        
        Args:
            ruleId: 规则ID
            
        Returns:
            规则定义，不存在返回None
        """
        return self.rules.get(ruleId)
    
    def check(self, action: Action) -> tuple[bool, Optional[str]]:
        """
        检查动作是否符合所有规则
        
        Args:
            action: 待检查的动作
            
        Returns:
            元组（是否通过，错误信息）
        """
        results = self.checkAll(action)
        
        for result in results:
            if not result.passed:
                if result.action == RuleAction.REJECT:
                    return False, result.message
                elif result.action == RuleAction.WARN:
                    self.logger.warning(f"规则警告: {result.message}")
        
        return True, None
    
    def checkAll(self, action: Action) -> list[RuleCheckResult]:
        """
        执行所有相关规则的检查
        
        Args:
            action: 待检查的动作
            
        Returns:
            所有检查结果列表
        """
        results: list[RuleCheckResult] = []
        
        sortedRules = sorted(
            [r for r in self.rules.values() if r.enabled],
            key=lambda r: r.priority,
        )
        
        for rule in sortedRules:
            if not self._isRuleApplicable(rule, action):
                continue
            
            result = self._checkRule(rule, action)
            results.append(result)
            
            if not result.passed and result.action == RuleAction.REJECT:
                self._recordViolation(rule, action)
                break
        
        return results
    
    def _isRuleApplicable(self, rule: RuleDefinition, action: Action) -> bool:
        """
        判断规则是否适用于给定动作
        
        Args:
            rule: 规则定义
            action: 动作
            
        Returns:
            是否适用
        """
        if rule.scope == RuleScope.SECURITY:
            return True
        
        if rule.scope == RuleScope.CONTENT:
            return action.actionType in [
                ActionType.CREATE_TOPIC,
                ActionType.REPLY_POST,
            ]
        
        if rule.scope == RuleScope.BEHAVIOR:
            return action.actionType in [
                ActionType.CREATE_TOPIC,
                ActionType.LIKE_POST,
                ActionType.REPLY_POST,
            ]
        
        return True
    
    def _checkRule(self, rule: RuleDefinition, action: Action) -> RuleCheckResult:
        """
        执行单条规则检查
        
        Args:
            rule: 规则定义
            action: 动作
            
        Returns:
            检查结果
        """
        checkers = {
            RuleType.BLOCKLIST: self._checkBlocklist,
            RuleType.ALLOWLIST: self._checkAllowlist,
            RuleType.LENGTH: self._checkLength,
            RuleType.RATE_LIMIT: self._checkRateLimit,
            RuleType.COOLDOWN: self._checkCooldown,
            RuleType.DAILY_LIMIT: self._checkDailyLimit,
            RuleType.PATTERN: self._checkPattern,
            RuleType.SIMILARITY: self._checkSimilarity,
            RuleType.QUALITY: self._checkQuality,
        }
        
        checker = checkers.get(rule.ruleType)
        
        if not checker:
            return RuleCheckResult(
                passed=True,
                ruleId=rule.ruleId,
                ruleName=rule.name,
            )
        
        return checker(rule, action)
    
    def _checkBlocklist(self, rule: RuleDefinition, action: Action) -> RuleCheckResult:
        """
        检查黑名单规则
        
        Args:
            rule: 规则定义
            action: 动作
            
        Returns:
            检查结果
        """
        content = action.content or ""
        words = rule.config.get("words", [])
        
        contentLower = content.lower()
        foundWords: list[str] = []
        
        for word in words:
            if word.lower() in contentLower:
                foundWords.append(word)
        
        if foundWords:
            return RuleCheckResult(
                passed=False,
                ruleId=rule.ruleId,
                ruleName=rule.name,
                action=rule.action,
                message=f"内容包含敏感词: {', '.join(foundWords[:3])}",
                details={"foundWords": foundWords},
            )
        
        return RuleCheckResult(
            passed=True,
            ruleId=rule.ruleId,
            ruleName=rule.name,
        )
    
    def _checkAllowlist(self, rule: RuleDefinition, action: Action) -> RuleCheckResult:
        """
        检查白名单规则
        
        Args:
            rule: 规则定义
            action: 动作
            
        Returns:
            检查结果
        """
        content = action.content or ""
        patterns = rule.config.get("patterns", [])
        
        if not patterns:
            return RuleCheckResult(
                passed=True,
                ruleId=rule.ruleId,
                ruleName=rule.name,
            )
        
        for pattern in patterns:
            if re.search(pattern, content):
                return RuleCheckResult(
                    passed=True,
                    ruleId=rule.ruleId,
                    ruleName=rule.name,
                )
        
        return RuleCheckResult(
            passed=False,
            ruleId=rule.ruleId,
            ruleName=rule.name,
            action=rule.action,
            message="内容不符合白名单要求",
        )
    
    def _checkLength(self, rule: RuleDefinition, action: Action) -> RuleCheckResult:
        """
        检查长度规则
        
        Args:
            rule: 规则定义
            action: 动作
            
        Returns:
            检查结果
        """
        content = action.content or ""
        length = len(content)
        
        minLength = rule.config.get("minLength", 0)
        maxLength = rule.config.get("maxLength", 10000)
        
        if length < minLength:
            adjustedContent = content + " " * (minLength - length)
            return RuleCheckResult(
                passed=True,
                ruleId=rule.ruleId,
                ruleName=rule.name,
                action=RuleAction.ADJUST,
                message=f"内容长度不足，已自动调整",
                adjustedContent=adjustedContent,
            )
        
        if length > maxLength:
            if rule.action == RuleAction.ADJUST:
                return RuleCheckResult(
                    passed=True,
                    ruleId=rule.ruleId,
                    ruleName=rule.name,
                    action=RuleAction.ADJUST,
                    message=f"内容超长，已自动截断",
                    adjustedContent=content[:maxLength],
                )
            else:
                return RuleCheckResult(
                    passed=False,
                    ruleId=rule.ruleId,
                    ruleName=rule.name,
                    action=rule.action,
                    message=f"内容长度超限: {length} > {maxLength}",
                )
        
        return RuleCheckResult(
            passed=True,
            ruleId=rule.ruleId,
            ruleName=rule.name,
        )
    
    def _checkRateLimit(self, rule: RuleDefinition, action: Action) -> RuleCheckResult:
        """
        检查频率限制规则
        
        Args:
            rule: 规则定义
            action: 动作
            
        Returns:
            检查结果
        """
        actionType = action.actionType.value
        stateKey = f"{actionType}"
        
        maxCount = rule.config.get("maxCount", 10)
        windowSeconds = rule.config.get("windowSeconds", DEFAULT_RATE_LIMIT_WINDOW)
        
        state = self.rateLimitStates.get(stateKey)
        
        now = datetime.now()
        
        if state:
            windowStart = datetime.fromisoformat(state.windowStart)
            windowEnd = windowStart + timedelta(seconds=windowSeconds)
            
            if now > windowEnd:
                state.reset()
            elif state.isExceeded():
                return RuleCheckResult(
                    passed=False,
                    ruleId=rule.ruleId,
                    ruleName=rule.name,
                    action=rule.action,
                    message=f"操作过于频繁，请稍后再试",
                    details={
                        "currentCount": state.count,
                        "maxCount": maxCount,
                    },
                )
        else:
            state = RateLimitState(
                key=stateKey,
                maxCount=maxCount,
                windowSeconds=windowSeconds,
            )
            self.rateLimitStates[stateKey] = state
        
        state.increment()
        
        return RuleCheckResult(
            passed=True,
            ruleId=rule.ruleId,
            ruleName=rule.name,
        )
    
    def _checkCooldown(self, rule: RuleDefinition, action: Action) -> RuleCheckResult:
        """
        检查冷却时间规则
        
        Args:
            rule: 规则定义
            action: 动作
            
        Returns:
            检查结果
        """
        actionType = action.actionType.value
        stateKey = f"cooldown_{actionType}"
        
        intervalSeconds = rule.config.get("intervalSeconds", 300)
        
        state = self.rateLimitStates.get(stateKey)
        
        now = datetime.now()
        
        if state:
            lastTime = datetime.fromisoformat(state.windowStart)
            nextAllowedTime = lastTime + timedelta(seconds=intervalSeconds)
            
            if now < nextAllowedTime:
                remaining = (nextAllowedTime - now).seconds
                return RuleCheckResult(
                    passed=False,
                    ruleId=rule.ruleId,
                    ruleName=rule.name,
                    action=rule.action,
                    message=f"操作冷却中，请等待 {remaining} 秒",
                    details={"remainingSeconds": remaining},
                )
        
        self.rateLimitStates[stateKey] = RateLimitState(
            key=stateKey,
            windowStart=now.isoformat(),
        )
        
        return RuleCheckResult(
            passed=True,
            ruleId=rule.ruleId,
            ruleName=rule.name,
        )
    
    def _checkDailyLimit(self, rule: RuleDefinition, action: Action) -> RuleCheckResult:
        """
        检查每日限制规则
        
        Args:
            rule: 规则定义
            action: 动作
            
        Returns:
            检查结果
        """
        actionType = action.actionType.value
        today = datetime.now().strftime("%Y-%m-%d")
        stateKey = f"daily_{actionType}_{today}"
        
        maxCount = rule.config.get("maxCount", 20)
        
        state = self.rateLimitStates.get(stateKey)
        
        if not state:
            state = RateLimitState(
                key=stateKey,
                maxCount=maxCount,
                windowSeconds=86400,
            )
            self.rateLimitStates[stateKey] = state
        
        if state.isExceeded():
            return RuleCheckResult(
                passed=False,
                ruleId=rule.ruleId,
                ruleName=rule.name,
                action=rule.action,
                message=f"今日操作次数已达上限",
                details={
                    "currentCount": state.count,
                    "maxCount": maxCount,
                },
            )
        
        state.increment()
        
        return RuleCheckResult(
            passed=True,
            ruleId=rule.ruleId,
            ruleName=rule.name,
        )
    
    def _checkPattern(self, rule: RuleDefinition, action: Action) -> RuleCheckResult:
        """
        检查正则匹配规则
        
        Args:
            rule: 规则定义
            action: 动作
            
        Returns:
            检查结果
        """
        content = action.content or ""
        patterns = rule.config.get("patterns", [])
        matchMode = rule.config.get("matchMode", "any")
        
        matches: list[str] = []
        
        for pattern in patterns:
            if re.search(pattern, content):
                matches.append(pattern)
        
        if matchMode == "any" and matches:
            return RuleCheckResult(
                passed=False,
                ruleId=rule.ruleId,
                ruleName=rule.name,
                action=rule.action,
                message=f"内容匹配到禁止模式",
                details={"matchedPatterns": matches},
            )
        
        if matchMode == "all" and len(matches) == len(patterns):
            return RuleCheckResult(
                passed=False,
                ruleId=rule.ruleId,
                ruleName=rule.name,
                action=rule.action,
                message=f"内容匹配到所有禁止模式",
                details={"matchedPatterns": matches},
            )
        
        return RuleCheckResult(
            passed=True,
            ruleId=rule.ruleId,
            ruleName=rule.name,
        )
    
    def _checkSimilarity(self, rule: RuleDefinition, action: Action) -> RuleCheckResult:
        """
        检查相似度规则
        
        Args:
            rule: 规则定义
            action: 动作
            
        Returns:
            检查结果
        """
        threshold = rule.config.get("threshold", 0.85)
        historyKey = rule.config.get("historyKey", "recent_content")
        
        content = action.content or ""
        
        history = self.rateLimitStates.get(historyKey)
        
        if not history:
            self.rateLimitStates[historyKey] = RateLimitState(
                key=historyKey,
                config={"contents": []},
            )
            return RuleCheckResult(
                passed=True,
                ruleId=rule.ruleId,
                ruleName=rule.name,
            )
        
        recentContents = history.config.get("contents", [])
        
        for recent in recentContents:
            similarity = self._calculateSimilarity(content, recent)
            
            if similarity >= threshold:
                return RuleCheckResult(
                    passed=False,
                    ruleId=rule.ruleId,
                    ruleName=rule.name,
                    action=rule.action,
                    message=f"内容与历史内容相似度过高: {similarity:.2%}",
                    details={"similarity": similarity},
                )
        
        return RuleCheckResult(
            passed=True,
            ruleId=rule.ruleId,
            ruleName=rule.name,
        )
    
    def _checkQuality(self, rule: RuleDefinition, action: Action) -> RuleCheckResult:
        """
        检查质量规则
        
        Args:
            rule: 规则定义
            action: 动作
            
        Returns:
            检查结果
        """
        content = action.content or ""
        minScore = rule.config.get("minScore", 0.3)
        
        score = self._calculateQualityScore(content)
        
        if score < minScore:
            return RuleCheckResult(
                passed=False,
                ruleId=rule.ruleId,
                ruleName=rule.name,
                action=rule.action,
                message=f"内容质量评分过低: {score:.2f} < {minScore}",
                details={"score": score},
            )
        
        return RuleCheckResult(
            passed=True,
            ruleId=rule.ruleId,
            ruleName=rule.name,
        )
    
    def _calculateSimilarity(self, text1: str, text2: str) -> float:
        """
        计算文本相似度
        
        Args:
            text1: 文本1
            text2: 文本2
            
        Returns:
            相似度（0-1）
        """
        if not text1 or not text2:
            return 0.0
        
        set1 = set(text1.lower())
        set2 = set(text2.lower())
        
        intersection = len(set1 & set2)
        union = len(set1 | set2)
        
        if union == 0:
            return 0.0
        
        return intersection / union
    
    def _calculateQualityScore(self, content: str) -> float:
        """
        计算内容质量评分
        
        Args:
            content: 内容文本
            
        Returns:
            质量评分（0-1）
        """
        if not content:
            return 0.0
        
        score = 1.0
        
        length = len(content)
        if length < 10:
            score *= 0.5
        elif length < 50:
            score *= 0.8
        
        uniqueChars = len(set(content))
        totalChars = len(content)
        diversity = uniqueChars / totalChars if totalChars > 0 else 0
        
        if diversity < 0.1:
            score *= 0.5
        elif diversity < 0.3:
            score *= 0.8
        
        if self._isSpamLike(content):
            score *= 0.3
        
        return max(0.0, min(1.0, score))
    
    def _isSpamLike(self, content: str) -> bool:
        """
        判断是否像垃圾内容
        
        Args:
            content: 内容文本
            
        Returns:
            是否像垃圾内容
        """
        spamPatterns = [
            r"(.)\1{10,}",
            r"[\d\s\-\(\)]{20,}",
            r"[!@#$%^&*]{5,}",
        ]
        
        for pattern in spamPatterns:
            if re.search(pattern, content):
                return True
        
        return False
    
    def _recordViolation(self, rule: RuleDefinition, action: Action) -> None:
        """
        记录违规行为
        
        Args:
            rule: 触发的规则
            action: 违规动作
        """
        violation = RuleViolation(
            ruleId=rule.ruleId,
            actionType=action.actionType.value,
            content=(action.content or "")[:100],
        )
        
        self.violations.append(violation)
        
        if len(self.violations) > DEFAULT_MAX_VIOLATIONS:
            self.violations = self.violations[-DEFAULT_MAX_VIOLATIONS:]
        
        self.logger.warning(
            f"记录违规: 规则={rule.name}, 动作={action.actionType.value}"
        )
    
    def getViolations(self, limit: int = 50) -> list[RuleViolation]:
        """
        获取违规记录
        
        Args:
            limit: 最大返回数量
            
        Returns:
            违规记录列表
        """
        return self.violations[-limit:]
    
    def clearViolations(self) -> None:
        """
        清空违规记录
        """
        self.violations.clear()
        self.logger.info("违规记录已清空")
    
    def resetRateLimits(self) -> None:
        """
        重置所有频率限制状态
        """
        self.rateLimitStates.clear()
        self.logger.info("频率限制状态已重置")
    
    def getStatus(self) -> dict[str, Any]:
        """
        获取规则引擎状态
        
        Returns:
            状态字典
        """
        return {
            "rulesCount": len(self.rules),
            "enabledRulesCount": sum(1 for r in self.rules.values() if r.enabled),
            "violationsCount": len(self.violations),
            "rateLimitStatesCount": len(self.rateLimitStates),
            "rules": {
                ruleId: {
                    "name": rule.name,
                    "type": rule.ruleType.value,
                    "scope": rule.scope.value,
                    "enabled": rule.enabled,
                    "priority": rule.priority,
                }
                for ruleId, rule in self.rules.items()
            },
        }
    
    def loadRulesFromConfig(self, configPath: str) -> bool:
        """
        从配置文件加载规则
        
        Args:
            configPath: 配置文件路径
            
        Returns:
            是否加载成功
        """
        try:
            with open(configPath, "r", encoding="utf-8") as f:
                config = json.load(f)
            
            rules = config.get("rules", [])
            
            for ruleData in rules:
                rule = RuleDefinition(
                    ruleId=ruleData.get("ruleId", ""),
                    name=ruleData.get("name", ""),
                    ruleType=RuleType(ruleData.get("type", "blocklist")),
                    scope=RuleScope(ruleData.get("scope", "content")),
                    action=RuleAction(ruleData.get("action", "reject")),
                    priority=ruleData.get("priority", 100),
                    config=ruleData.get("config", {}),
                    description=ruleData.get("description", ""),
                    enabled=ruleData.get("enabled", True),
                )
                
                if rule.ruleId:
                    self.addRule(rule)
            
            self.logger.info(f"从配置文件加载了 {len(rules)} 条规则")
            return True
            
        except Exception as e:
            self.logger.error(f"加载规则配置失败: {e}")
            return False
