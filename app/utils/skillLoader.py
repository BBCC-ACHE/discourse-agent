from typing import Optional
import os


def _getSkillDir() -> str:
    """
    获取 Skill 目录路径
    
    Returns:
        Skill 目录的绝对路径
    """
    currentDir = os.path.dirname(os.path.abspath(__file__))
    projectRoot = os.path.dirname(os.path.dirname(currentDir))
    return os.path.join(projectRoot, "skills")


def loadSkillContent(skillName: str) -> str:
    """
    加载 Skill 文档内容
    
    Args:
        skillName: Skill 名称
        
    Returns:
        Skill 内容，不存在返回空字符串
    """
    skillDir = _getSkillDir()
    skillPath = os.path.join(skillDir, skillName, "SKILL.md")
    
    if not os.path.exists(skillPath):
        return ""
    
    try:
        with open(skillPath, "r", encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


def extractSkillRules(skillContent: str) -> str:
    """
    提取 Skill 中的规则部分
    
    Args:
        skillContent: Skill 完整内容
        
    Returns:
        提取的规则内容
    """
    lines = skillContent.split("\n")
    rules: list[str] = []
    inRules = False
    
    for line in lines:
        if "## 禁止事项" in line or "## 话题生成规范" in line:
            inRules = True
        
        if inRules:
            rules.append(line)
            
            if line.startswith("## ") and "禁止事项" not in line and "话题生成规范" not in line and "回复生成规范" not in line and "点赞行为规范" not in line and "格式输出规范" not in line:
                inRules = False
    
    return "\n".join(rules)


def buildSystemPromptWithContext(basePrompt: str, skillName: Optional[str] = None) -> str:
    """
    构建包含 Skill 规则的系统提示词
    
    Args:
        basePrompt: 基础提示词
        skillName: Skill 名称
        
    Returns:
        完整的系统提示词
    """
    if not skillName:
        return basePrompt
    
    skillContent = loadSkillContent(skillName)
    
    if not skillContent:
        return basePrompt
    
    rules = extractSkillRules(skillContent)
    
    return f"""{basePrompt}

<content_policy>
{rules}
</content_policy>
"""
