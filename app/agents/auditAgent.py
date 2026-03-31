from typing import Any, Optional
from dataclasses import dataclass, field
import re

from app.agents.base import BaseAgent, AgentContext
from app.models.domain.action import Action, ActionResult
from app.models.enums.actionType import ActionType


# 常量定义
SENSITIVE_WORDS_DEFAULT = []
MIN_QUALITY_SCORE = 0.3
MAX_QUALITY_SCORE = 1.0
SIMILARITY_THRESHOLD = 0.85


@dataclass
class AuditResult:
    """
    审核结果数据类
    
    Attributes:
        passed: 是否通过审核
        score: 质量评分（0-1）
        issues: 问题列表
        suggestions: 改进建议列表
    """
    passed: bool = True
    score: float = 1.0
    issues: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)


class AuditAgent(BaseAgent):
    """
    内容审核智能体
    
    负责审核生成内容的合规性和质量。
    
    Attributes:
        sensitiveWords: 敏感词列表
        similarityThreshold: 相似度阈值
        minQualityScore: 最低质量评分
    """
    
    def __init__(
        self,
        llmService: Optional[Any] = None,
        ruleEngine: Optional[Any] = None,
        sensitiveWords: Optional[list[str]] = None,
        similarityThreshold: float = SIMILARITY_THRESHOLD,
        minQualityScore: float = MIN_QUALITY_SCORE,
    ):
        """
        初始化内容审核智能体
        
        Args:
            llmService: LLM服务实例
            ruleEngine: 规则引擎实例
            sensitiveWords: 敏感词列表
            similarityThreshold: 相似度阈值
            minQualityScore: 最低质量评分
        """
        super().__init__(
            name="AuditAgent",
            llmService=llmService,
            ruleEngine=ruleEngine,
        )
        self.sensitiveWords = sensitiveWords or SENSITIVE_WORDS_DEFAULT
        self.similarityThreshold = similarityThreshold
        self.minQualityScore = minQualityScore
        self.supportedActionTypes = [ActionType.AUDIT_CONTENT]
    
    async def decide(self, context: AgentContext) -> list[Action]:
        """
        决策方法：生成审核动作
        
        Args:
            context: 智能体上下文
            
        Returns:
            待执行的动作列表
        """
        actions: list[Action] = []
        
        for post in context.candidatePosts:
            content = post.get("raw") or post.get("content")
            if content:
                actions.append(Action(
                    actionType=ActionType.AUDIT_CONTENT,
                    content=content,
                    metadata={"postId": post.get("id") or post.get("postId")},
                ))
        
        return actions
    
    async def execute(self, action: Action) -> ActionResult:
        """
        执行方法：执行内容审核
        
        Args:
            action: 待执行的动作
            
        Returns:
            动作执行结果
        """
        content = action.content
        
        if not content:
            return ActionResult(
                success=False,
                action=action,
                errorMessage="缺少待审核内容",
            )
        
        try:
            result = await self.auditContent(content)
            
            return ActionResult(
                success=True,
                action=action,
                resultData={
                    "passed": result.passed,
                    "score": result.score,
                    "issues": result.issues,
                    "suggestions": result.suggestions,
                },
            )
            
        except Exception as e:
            return ActionResult(
                success=False,
                action=action,
                errorMessage=str(e),
            )
    
    async def auditContent(self, content: str) -> AuditResult:
        """
        审核内容
        
        Args:
            content: 待审核内容
            
        Returns:
            审核结果
        """
        issues: list[str] = []
        suggestions: list[str] = []
        score = MAX_QUALITY_SCORE
        
        sensitiveResult = self._checkSensitiveWords(content)
        if not sensitiveResult["passed"]:
            issues.extend(sensitiveResult["issues"])
            score *= 0.5
        
        qualityResult = await self._checkQuality(content)
        if not qualityResult["passed"]:
            issues.extend(qualityResult["issues"])
            suggestions.extend(qualityResult.get("suggestions", []))
            score *= qualityResult.get("scoreFactor", 0.8)
        
        lengthResult = self._checkLength(content)
        if not lengthResult["passed"]:
            issues.extend(lengthResult["issues"])
            score *= 0.9
        
        passed = len(issues) == 0 and score >= self.minQualityScore
        
        return AuditResult(
            passed=passed,
            score=max(score, 0),
            issues=issues,
            suggestions=suggestions,
        )
    
    def _checkSensitiveWords(self, content: str) -> dict[str, Any]:
        """
        检查敏感词
        
        Args:
            content: 待检查内容
            
        Returns:
            检查结果字典
        """
        issues: list[str] = []
        foundWords: list[str] = []
        
        contentLower = content.lower()
        
        for word in self.sensitiveWords:
            if word.lower() in contentLower:
                foundWords.append(word)
        
        if foundWords:
            issues.append(f"包含敏感词: {', '.join(foundWords[:3])}")
        
        return {
            "passed": len(foundWords) == 0,
            "issues": issues,
            "foundWords": foundWords,
        }
    
    async def _checkQuality(self, content: str) -> dict[str, Any]:
        """
        检查内容质量
        
        Args:
            content: 待检查内容
            
        Returns:
            检查结果字典
        """
        issues: list[str] = []
        suggestions: list[str] = []
        scoreFactor = 1.0
        
        if self._isSpamLike(content):
            issues.append("内容疑似垃圾信息")
            suggestions.append("请增加实质性内容")
            scoreFactor *= 0.5
        
        if self._isRepeatedChars(content):
            issues.append("包含过多重复字符")
            suggestions.append("请减少重复字符")
            scoreFactor *= 0.7
        
        if self._isLowQuality(content):
            issues.append("内容质量较低")
            suggestions.append("请丰富内容表达")
            scoreFactor *= 0.6
        
        if self.llmService:
            llmResult = await self._llmQualityCheck(content)
            if not llmResult["passed"]:
                issues.extend(llmResult["issues"])
                suggestions.extend(llmResult.get("suggestions", []))
                scoreFactor *= llmResult.get("scoreFactor", 0.8)
        
        return {
            "passed": len(issues) == 0,
            "issues": issues,
            "suggestions": suggestions,
            "scoreFactor": scoreFactor,
        }
    
    def _checkLength(self, content: str) -> dict[str, Any]:
        """
        检查内容长度
        
        Args:
            content: 待检查内容
            
        Returns:
            检查结果字典
        """
        issues: list[str] = []
        length = len(content.strip())
        
        if length < 5:
            issues.append("内容过短")
        elif length > 10000:
            issues.append("内容过长")
        
        return {
            "passed": len(issues) == 0,
            "issues": issues,
        }
    
    def _isSpamLike(self, content: str) -> bool:
        """
        判断是否像垃圾信息
        
        Args:
            content: 待检查内容
            
        Returns:
            是否像垃圾信息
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
    
    def _isRepeatedChars(self, content: str) -> bool:
        """
        判断是否包含过多重复字符
        
        Args:
            content: 待检查内容
            
        Returns:
            是否包含过多重复字符
        """
        if len(content) < 10:
            return False
        
        charCounts: dict[str, int] = {}
        for char in content:
            charCounts[char] = charCounts.get(char, 0) + 1
        
        for char, count in charCounts.items():
            if char.isalnum() and count > len(content) * 0.3:
                return True
        
        return False
    
    def _isLowQuality(self, content: str) -> bool:
        """
        判断是否低质量内容
        
        Args:
            content: 待检查内容
            
        Returns:
            是否低质量内容
        """
        content = content.strip()
        
        if len(content) < 10:
            return True
        
        uniqueChars = len(set(content))
        totalChars = len(content)
        
        if uniqueChars < totalChars * 0.1:
            return True
        
        return False
    
    async def _llmQualityCheck(self, content: str) -> dict[str, Any]:
        """
        使用LLM检查内容质量
        
        Args:
            content: 待检查内容
            
        Returns:
            检查结果字典
        """
        if not self.llmService:
            return {"passed": True, "issues": [], "suggestions": []}
        
        prompt = f"""
请评估以下内容的质量（0-1分），并指出问题：

内容：{content}

请输出JSON：
{{"score": 0.8, "issues": ["问题1"], "suggestions": ["建议1"]}}
""".strip()
        
        try:
            response = await self.llmService.ainvoke(prompt)
            responseText = str(getattr(response, "content", response))
            
            import json
            startIndex = responseText.find("{")
            endIndex = responseText.rfind("}")
            
            if startIndex != -1 and endIndex != -1:
                jsonStr = responseText[startIndex:endIndex + 1]
                result = json.loads(jsonStr)
                
                score = result.get("score", 0.5)
                
                return {
                    "passed": score >= self.minQualityScore,
                    "issues": result.get("issues", []),
                    "suggestions": result.get("suggestions", []),
                    "scoreFactor": score,
                }
                
        except Exception as e:
            self.logger.warning(f"LLM质量检查失败: {e}")
        
        return {"passed": True, "issues": [], "suggestions": []}
    
    def addSensitiveWords(self, words: list[str]) -> None:
        """
        添加敏感词
        
        Args:
            words: 敏感词列表
        """
        for word in words:
            if word and word not in self.sensitiveWords:
                self.sensitiveWords.append(word)
    
    def removeSensitiveWord(self, word: str) -> None:
        """
        移除敏感词
        
        Args:
            word: 要移除的敏感词
        """
        if word in self.sensitiveWords:
            self.sensitiveWords.remove(word)
