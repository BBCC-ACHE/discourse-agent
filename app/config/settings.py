from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field
from typing import Optional, Any
import os
import yaml
from pathlib import Path


def _getProjectRoot() -> Path:
    """获取项目根目录"""
    currentDir = Path(__file__).parent
    return currentDir.parent.parent


def _loadYamlConfig() -> dict[str, Any]:
    """
    加载 YAML 配置文件
    
    Returns:
        配置字典
    """
    projectRoot = _getProjectRoot()
    configPath = projectRoot / "config" / "agent.yaml"
    
    if not configPath.exists():
        return {}
    
    try:
        with open(configPath, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def _loadPromptTemplate(templateName: str) -> str:
    """
    加载提示词模板
    
    Args:
        templateName: 模板名称
        
    Returns:
        模板内容
    """
    projectRoot = _getProjectRoot()
    templatePath = projectRoot / "prompts" / f"{templateName}.txt"
    
    if not templatePath.exists():
        return ""
    
    try:
        with open(templatePath, "r", encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


# 全局 YAML 配置
_yamlConfig = _loadYamlConfig()


class Settings(BaseSettings):
    """
    应用配置类
    
    使用 Pydantic Settings 从环境变量加载配置，
    同时支持 YAML 配置文件覆盖默认值。
    """
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )
    
    # Discourse 配置
    discourseBaseUrl: str = Field(
        default="http://app",
        validation_alias="DISCOURSE_BASE_URL",
    )
    discourseApiKey: str = Field(
        default="",
        validation_alias="DISCOURSE_API_KEY",
    )
    discourseApiUsername: str = Field(
        default="system",
        validation_alias="DISCOURSE_API_USERNAME",
    )
    discourseDefaultCategoryId: int = Field(
        default=4,
        validation_alias="DISCOURSE_DEFAULT_CATEGORY_ID",
    )
    
    # 智能体配置
    agentDryRun: bool = Field(
        default=True,
        validation_alias="DRY_RUN",
    )
    agentScheduleInterval: int = 3600  # 调度间隔（秒）
    
    # 规则引擎配置
    ruleEngineEnabled: bool = True
    
    # 话题历史配置
    topicHistoryPersistDir: str = "./data/chroma_db"
    topicHistoryCollectionName: str = "topic_history"
    
    # API 配置
    apiHost: str = "0.0.0.0"
    apiPort: int = 8000
    apiDebug: bool = False
    
    # 日志配置
    logLevel: str = "INFO"
    
    # LLM 配置
    llmModel: str = Field(
        default="qwen-plus",
        validation_alias="QWEN_MODEL",
    )
    llmApiKey: Optional[str] = Field(
        default="",
        validation_alias="DASHSCOPE_API_KEY",
    )
    llmBaseUrl: Optional[str] = None
    
    # ========== YAML 配置访问方法 ==========
    
    def getLimit(self, category: str, key: str, default: Any = None) -> Any:
        """
        获取行为限制配置
        
        Args:
            category: 分类 (topic/reply/like/action)
            key: 配置键
            default: 默认值
            
        Returns:
            配置值
        """
        limits = _yamlConfig.get("limits", {})
        categoryConfig = limits.get(category, {})
        return categoryConfig.get(key, default)
    
    
    def getMonitor(self, key: str, default: Any = None) -> Any:
        """
        获取监控配置
        
        Args:
            key: 配置键
            default: 默认值
            
        Returns:
            配置值
        """
        monitor = _yamlConfig.get("monitor", {})
        return monitor.get(key, default)
    
    
    def getSchedule(self, key: str, default: Any = None) -> Any:
        """
        获取调度配置
        
        Args:
            key: 配置键
            default: 默认值
            
        Returns:
            配置值
        """
        schedule = _yamlConfig.get("schedule", {})
        return schedule.get(key, default)
    
    
    def getSkill(self, key: str, default: Any = None) -> Any:
        """
        获取 Skill 配置
        
        Args:
            key: 配置键
            default: 默认值
            
        Returns:
            配置值
        """
        skills = _yamlConfig.get("skills", {})
        return skills.get(key, default)
    
    
    def getTopicDomains(self) -> str:
        """
        获取话题主题域
        
        Returns:
            主题域字符串
        """
        return _yamlConfig.get("topicDomains", "生活/技术/代码/学习/职场/效率")
    
    
    def loadPrompt(self, templateName: str) -> str:
        """
        加载提示词模板
        
        Args:
            templateName: 模板名称 (topic_generation/reply_generation/sentiment_analysis/decision)
            
        Returns:
            模板内容
        """
        # 首先检查 YAML 中的路径配置
        prompts = _yamlConfig.get("prompts", {})
        customPath = prompts.get(templateName)
        
        if customPath:
            projectRoot = _getProjectRoot()
            templatePath = projectRoot / customPath
            
            if templatePath.exists():
                try:
                    with open(templatePath, "r", encoding="utf-8") as f:
                        return f.read()
                except Exception:
                    pass
        
        
        # 回退到默认路径
        return _loadPromptTemplate(templateName)
    
    
    def getAgentSkillName(self, agentName: str) -> Optional[str]:
        """
        获取智能体专属 Skill 名称
        
        Args:
            agentName: 智能体名称 (topicAgent/socialAgent/analyticsAgent)
            
        Returns:
            Skill 名称
        """
        skills = _yamlConfig.get("skills", {})
        return skills.get(agentName)
    
    
    
    def loadAgentSkill(self, agentName: str) -> str:
        """
        加载智能体专属 Skill 内容
        
        Args:
            agentName: 智能体名称 (topicAgent/socialAgent/analyticsAgent)
            
        Returns:
            Skill 内容
        """
        skillName = self.getAgentSkillName(agentName)
        
        if not skillName:
            return ""
        
        projectRoot = _getProjectRoot()
        skillPath = projectRoot / "skills" / skillName / "SKILL.md"
        
        if not skillPath.exists():
            return ""
        
        try:
            with open(skillPath, "r", encoding="utf-8") as f:
                return f.read()
        except Exception:
            return ""


# 全局配置实例
settings = Settings()
