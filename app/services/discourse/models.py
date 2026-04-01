from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class DiscourseConfig:
    """
    Discourse 配置数据类
    
    Attributes:
        baseUrl: Discourse 社区地址
        apiKey: API 密钥
        apiUsername: API 用户名
        timeout: 请求超时时间（秒）
        retryCount: 重试次数
        dryRun: 是否为模拟运行模式
    """
    baseUrl: str
    apiKey: str
    apiUsername: str
    timeout: int = 20
    retryCount: int = 3
    dryRun: bool = False

    def validate(self) -> tuple[bool, Optional[str]]:
        """
        校验配置是否有效
        
        Returns:
            元组（是否有效，错误信息）
        """
        if not self.baseUrl:
            return False, "Discourse baseUrl 不能为空"
        
        if not self.apiKey:
            return False, "Discourse apiKey 不能为空"
        
        if not self.apiUsername:
            return False, "Discourse apiUsername 不能为空"
        
        if self.timeout <= 0:
            return False, "timeout 必须大于 0"
        
        return True, None


@dataclass
class TopicCreateRequest:
    """
    创建话题请求数据类
    
    Attributes:
        title: 话题标题
        raw: 话题内容（Markdown格式）
        categoryId: 分类ID
        tags: 标签列表
    """
    title: str
    raw: str
    categoryId: Optional[int] = None
    tags: list[str] = field(default_factory=list)

    def toPayload(self) -> dict[str, Any]:
        """
        转换为请求载荷
        
        Returns:
            请求载荷字典
        """
        payload: dict[str, Any] = {
            "title": self.title,
            "raw": self.raw,
        }
        
        if self.categoryId is not None:
            payload["category"] = self.categoryId
        
        if self.tags:
            payload["tags"] = self.tags
        
        return payload


@dataclass
class PostReplyRequest:
    """
    回复帖子请求数据类
    
    Attributes:
        topicId: 话题ID
        raw: 回复内容（Markdown格式）
        replyToPostNumber: 回复的帖子编号
    """
    topicId: int
    raw: str
    replyToPostNumber: Optional[int] = None

    def toPayload(self) -> dict[str, Any]:
        """
        转换为请求载荷
        
        Returns:
            请求载荷字典
        """
        payload: dict[str, Any] = {
            "topic_id": self.topicId,
            "raw": self.raw,
        }
        
        if self.replyToPostNumber is not None:
            payload["reply_to_post_number"] = self.replyToPostNumber
        
        return payload


@dataclass
class TopicInfo:
    """
    话题信息数据类
    
    Attributes:
        topicId: 话题ID
        title: 标题
        postsCount: 帖子数量
        replyCount: 回复数量
        views: 浏览次数
        likeCount: 点赞数
        createdAt: 创建时间
        lastPostedAt: 最后发帖时间
        categoryId: 分类ID
        tags: 标签列表
    """
    topicId: int
    title: str
    postsCount: int = 0
    replyCount: int = 0
    views: int = 0
    likeCount: int = 0
    createdAt: str = ""
    lastPostedAt: str = ""
    categoryId: Optional[int] = None
    tags: list[str] = field(default_factory=list)

    @classmethod
    def fromDict(cls, data: dict[str, Any]) -> "TopicInfo":
        """
        从字典创建实例
        
        Args:
            data: 源数据字典
            
        Returns:
            TopicInfo 实例
        """
        return cls(
            topicId=data.get("id", 0),
            title=data.get("title", ""),
            postsCount=data.get("posts_count", 0),
            replyCount=data.get("reply_count", 0),
            views=data.get("views", 0),
            likeCount=data.get("like_count", 0),
            createdAt=data.get("created_at", ""),
            lastPostedAt=data.get("last_posted_at", ""),
            categoryId=data.get("category_id"),
            tags=data.get("tags", []),
        )


@dataclass
class PostInfo:
    """
    帖子信息数据类
    
    Attributes:
        postId: 帖子ID
        topicId: 话题ID
        postNumber: 帖子编号
        username: 用户名
        raw: 原始内容
        cooked: 渲染后内容
        createdAt: 创建时间
        likeCount: 点赞数
        replyCount: 回复数
        yours: 是否为当前用户的帖子
        actionsSummary: 动作摘要（包含点赞状态）
    """
    postId: int
    topicId: int = 0
    postNumber: int = 1
    username: str = ""
    raw: str = ""
    cooked: str = ""
    createdAt: str = ""
    likeCount: int = 0
    replyCount: int = 0
    yours: bool = False
    actionsSummary: list[dict] = field(default_factory=list)

    @classmethod
    def fromDict(cls, data: dict[str, Any]) -> "PostInfo":
        """
        从字典创建实例
        
        Args:
            data: 源数据字典
            
        Returns:
            PostInfo 实例
        """
        return cls(
            postId=data.get("id", 0),
            topicId=data.get("topic_id", 0),
            postNumber=data.get("post_number", 1),
            username=data.get("username", ""),
            raw=data.get("raw", ""),
            cooked=data.get("cooked", ""),
            createdAt=data.get("created_at", ""),
            likeCount=data.get("like_count", 0),
            replyCount=data.get("reply_count", 0),
            yours=data.get("yours", False),
            actionsSummary=data.get("actions_summary", []),
        )


@dataclass
class CategoryInfo:
    """
    分类信息数据类
    
    Attributes:
        categoryId: 分类ID
        name: 分类名称
        slug: 分类别名
        description: 描述
        topicCount: 话题数量
        postCount: 帖子数量
        readRestricted: 是否受限
        parentId: 父分类ID
    """
    categoryId: int
    name: str = ""
    slug: str = ""
    description: str = ""
    topicCount: int = 0
    postCount: int = 0
    readRestricted: bool = False
    parentId: Optional[int] = None

    @classmethod
    def fromDict(cls, data: dict[str, Any]) -> "CategoryInfo":
        """
        从字典创建实例
        
        Args:
            data: 源数据字典
            
        Returns:
            CategoryInfo 实例
        """
        return cls(
            categoryId=data.get("id", 0),
            name=data.get("name", ""),
            slug=data.get("slug", ""),
            description=data.get("description", ""),
            topicCount=data.get("topic_count", 0),
            postCount=data.get("post_count", 0),
            readRestricted=data.get("read_restricted", False),
            parentId=data.get("parent_category_id"),
        )


@dataclass
class UserInfo:
    """
    用户信息数据类
    
    Attributes:
        userId: 用户ID
        username: 用户名
        name: 显示名称
        trustLevel: 信任等级
        active: 是否活跃
        admin: 是否管理员
        moderator: 是否版主
        topicCount: 发帖数
        postCount: 回复数
    """
    userId: int
    username: str = ""
    name: str = ""
    trustLevel: int = 0
    active: bool = True
    admin: bool = False
    moderator: bool = False
    topicCount: int = 0
    postCount: int = 0

    @classmethod
    def fromDict(cls, data: dict[str, Any]) -> "UserInfo":
        """
        从字典创建实例
        
        Args:
            data: 源数据字典
            
        Returns:
            UserInfo 实例
        """
        return cls(
            userId=data.get("id", 0),
            username=data.get("username", ""),
            name=data.get("name", ""),
            trustLevel=data.get("trust_level", 0),
            active=data.get("active", True),
            admin=data.get("admin", False),
            moderator=data.get("moderator", False),
            topicCount=data.get("topic_count", 0),
            postCount=data.get("post_count", 0),
        )
