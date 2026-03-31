from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field
from typing import Optional


class Settings(BaseSettings):
    """
    应用配置类
    
    使用 Pydantic Settings 从环境变量加载配置。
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
        default="4379c711544d8cf753b137cd12cbc69410a14a9d3258fd39917f8c355578389e",
        validation_alias="DISCOURSE_API_KEY",
    )
    discourseApiUsername: str = Field(
        default="system",
        validation_alias="DISCOURSE_API_USERNAME",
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
        default="sk-96841a654aba4d9aba617613cdaca101",
        validation_alias="DASHSCOPE_API_KEY",
    )
    llmBaseUrl: Optional[str] = None


# 全局配置实例
settings = Settings()
