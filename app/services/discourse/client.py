from typing import Any, Optional
import logging
import asyncio

import httpx

from app.services.discourse.models import (
    DiscourseConfig,
    TopicCreateRequest,
    PostReplyRequest,
    TopicInfo,
    PostInfo,
    CategoryInfo,
    UserInfo,
)


# 常量定义
DEFAULT_TIMEOUT = 20
DEFAULT_RETRY_COUNT = 3
RETRY_DELAY_BASE = 1.0


class DiscourseError(Exception):
    """
    Discourse API 错误异常
    
    Attributes:
        statusCode: HTTP 状态码
        message: 错误信息
        details: 详细错误信息
    """
    
    def __init__(self, message: str, statusCode: int = 0, details: Any = None):
        """
        初始化异常
        
        Args:
            message: 错误信息
            statusCode: HTTP 状态码
            details: 详细错误信息
        """
        super().__init__(message)
        self.statusCode = statusCode
        self.details = details


class DiscourseClient:
    """
    Discourse API 客户端
    
    封装所有与 Discourse 社区的交互操作。
    
    Attributes:
        config: Discourse 配置
        logger: 日志记录器
        client: HTTP 客户端
    """
    
    def __init__(self, config: DiscourseConfig):
        """
        初始化客户端
            
        Args:
            config: Discourse 配置对象
        """
        isValid, errorMsg = config.validate()
        if not isValid:
            raise ValueError(f"配置无效: {errorMsg}")
    
        self.config = config
        self.logger = logging.getLogger("discourse.client")
        self._client: Optional[httpx.AsyncClient] = None
        self._csrfToken: Optional[str] = None
    
    async def __aenter__(self) -> "DiscourseClient":
        """
        异步上下文管理器入口
        
        Returns:
            客户端实例
        """
        await self._ensureClient()
        return self
    
    async def __aexit__(self, excType, excVal, excTb) -> None:
        """
        异步上下文管理器出口
        """
        await self.close()
    
    async def _ensureClient(self) -> httpx.AsyncClient:
        """
        确保 HTTP 客户端已初始化
        
        Returns:
            HTTP 客户端实例
        """
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=self.config.timeout,
                headers=self._buildHeaders(),
            )
        return self._client
    
    def _buildHeaders(self) -> dict[str, str]:
        """
        构建请求头
        
        Returns:
            请求头字典
        """
        return {
            "Api-Key": self.config.apiKey,
            "Api-Username": self.config.apiUsername,
            "User-Agent": "DiscourseAgent/1.0",
            "X-Requested-With": "XMLHttpRequest",
            "Accept": "application/json",
        }
    
    def _buildUrl(self, path: str) -> str:
        """
        构建完整 URL
        
        Args:
            path: API 路径
            
        Returns:
            完整 URL
        """
        baseUrl = self.config.baseUrl.rstrip("/")
        return f"{baseUrl}{path}"
    
    async def _request(
        self,
        method: str,
        path: str,
        json: Optional[dict] = None,
        params: Optional[dict] = None,
        data: Optional[dict] = None,
        headers: Optional[dict] = None,
    ) -> dict[str, Any]:
        """
        发送请求（带重试机制）
            
        Args:
            method: HTTP 方法
            path: API 路径
            json: JSON 请求体
            params: 查询参数
            data: Form-encoded 请求体
            headers: 额外的请求头
                
        Returns:
            响应数据
                
        Raises:
            DiscourseError: 请求失败
        """
        client = await self._ensureClient()
        url = self._buildUrl(path)
    
        lastError: Optional[Exception] = None
    
        for attempt in range(self.config.retryCount):
            try:
                requestHeaders = headers.copy() if headers else {}
                # 根据数据类型设置 Content-Type
                if data is not None:
                    requestHeaders["Content-Type"] = "application/x-www-form-urlencoded"
                elif json is not None:
                    requestHeaders["Content-Type"] = "application/json"
                
                response = await client.request(
                    method=method,
                    url=url,
                    json=json,
                    params=params,
                    data=data,
                    headers=requestHeaders if requestHeaders else None,
                )
                
                if response.status_code >= 500:
                    raise DiscourseError(
                        f"服务器错误: {response.status_code}",
                        statusCode=response.status_code,
                    )
                
                if response.status_code >= 400:
                    errorDetail = response.text[:500] if response.text else ""
                    raise DiscourseError(
                        f"请求失败: {response.status_code} - {errorDetail}",
                        statusCode=response.status_code,
                        details=response.text,
                    )
                
                if not response.text:
                    return {}
                
                return response.json()
                
            except httpx.TimeoutException as e:
                lastError = e
                self.logger.warning(f"请求超时 (attempt {attempt + 1}): {url}")
                
            except httpx.RequestError as e:
                lastError = e
                self.logger.warning(f"请求错误 (attempt {attempt + 1}): {e}")
            
            if attempt < self.config.retryCount - 1:
                delay = RETRY_DELAY_BASE * (2 ** attempt)
                await asyncio.sleep(delay)
        
        raise DiscourseError(
            f"请求失败，已重试 {self.config.retryCount} 次: {lastError}",
            details=str(lastError),
        )
    
    async def close(self) -> None:
        """
        关闭客户端
        """
        if self._client:
            await self._client.aclose()
            self._client = None
    
    async def fetchCsrfToken(self) -> str:
        """
        获取 CSRF Token
            
        Returns:
            CSRF Token 字符串
        """
        client = await self._ensureClient()
        url = self._buildUrl("/session/csrf.json")
            
        try:
            response = await client.get(url)
            response.raise_for_status()
            data = response.json()
            self._csrfToken = data.get("csrf", "")
            self.logger.info(f"CSRF Token 获取成功: {self._csrfToken[:30]}...")
            return self._csrfToken
        except Exception as e:
            self.logger.warning(f"CSRF Token 获取失败: {e}")
            return ""
    
    # ============================================================
    # 话题相关接口
    # ============================================================
    
    async def createTopic(
        self,
        title: str,
        raw: str,
        categoryId: Optional[int] = None,
        tags: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        """
        创建话题
        
        Args:
            title: 话题标题
            raw: 话题内容
            categoryId: 分类ID
            tags: 标签列表
            
        Returns:
            创建结果
        """
        if self.config.dryRun:
            self.logger.info(f"[DRY RUN] 创建话题: {title}")
            return {
                "dryRun": True,
                "title": title,
                "raw": raw[:100] + "...",
                "categoryId": categoryId,
            }
        
        request = TopicCreateRequest(
            title=title,
            raw=raw,
            categoryId=categoryId,
            tags=tags or [],
        )
        
        result = await self._request(
            method="POST",
            path="/posts.json",
            json=request.toPayload(),
        )
        
        self.logger.info(f"话题创建成功: {title}")
        return result
    
    async def fetchLatestTopics(self, limit: int = 20) -> list[TopicInfo]:
        """
        获取最新话题列表
        
        Args:
            limit: 最大返回数量
            
        Returns:
            话题列表
        """
        result = await self._request(
            method="GET",
            path="/latest.json",
            params={"limit": limit},
        )
        
        topics = result.get("topic_list", {}).get("topics", [])
        return [TopicInfo.fromDict(t) for t in topics[:limit]]
    
    async def fetchTopicPosts(self, topicId: int) -> list[PostInfo]:
        """
        获取话题中的帖子列表
        
        Args:
            topicId: 话题ID
            
        Returns:
            帖子列表
        """
        result = await self._request(
            method="GET",
            path=f"/t/{topicId}.json",
        )
        
        posts = result.get("post_stream", {}).get("posts", [])
        return [PostInfo.fromDict(p) for p in posts]
    
    async def fetchTopic(self, topicId: int) -> TopicInfo:
        """
        获取话题详情
        
        Args:
            topicId: 话题ID
            
        Returns:
            话题信息
        """
        result = await self._request(
            method="GET",
            path=f"/t/{topicId}.json",
        )
        
        return TopicInfo.fromDict(result)
    
    # ============================================================
    # 帖子相关接口
    # ============================================================
    
    async def replyToTopic(
        self,
        topicId: int,
        raw: str,
        replyToPostNumber: Optional[int] = None,
    ) -> dict[str, Any]:
        """
        回复话题
        
        Args:
            topicId: 话题ID
            raw: 回复内容
            replyToPostNumber: 回复的帖子编号
            
        Returns:
            回复结果
        """
        if self.config.dryRun:
            self.logger.info(f"[DRY RUN] 回复话题: {topicId}")
            return {
                "dryRun": True,
                "topicId": topicId,
                "raw": raw[:100] + "...",
            }
        
        request = PostReplyRequest(
            topicId=topicId,
            raw=raw,
            replyToPostNumber=replyToPostNumber,
        )
        
        result = await self._request(
            method="POST",
            path="/posts.json",
            json=request.toPayload(),
        )
        
        self.logger.info(f"回复话题成功: topicId={topicId}")
        return result
    
    async def likePost(self, postId: int) -> dict[str, Any]:
        """
        点赞帖子
        
        Args:
            postId: 帖子ID
            
        Returns:
            点赞结果
        """
        if self.config.dryRun:
            self.logger.info(f"[DRY RUN] 点赞帖子: {postId}")
            return {"dryRun": True, "postId": postId}

        # 获取 CSRF Token 以绕过 CSRF 检查
        csrfToken = await self.fetchCsrfToken()
        self.logger.info(f"使用 CSRF Token: {csrfToken[:30] if csrfToken else 'None'}...")
        
        # Discourse 点赞 API 需要 form-encoded 数据
        # 同时在请求头中添加 CSRF Token
        result = await self._request(
            method="POST",
            path="/post_actions.json",
            data={
                "id": postId,
                "post_action_type_id": 2,
            },
            headers={"X-CSRF-Token": csrfToken} if csrfToken else None,
        )

        self.logger.info(f"点赞帖子成功: postId={postId}")
        return result if result else {"ok": True}
    
    async def unlikePost(self, postId: int) -> dict[str, Any]:
        """
        取消点赞
        
        Args:
            postId: 帖子ID
            
        Returns:
            取消结果
        """
        if self.config.dryRun:
            return {"dryRun": True, "postId": postId}
        
        result = await self._request(
            method="DELETE",
            path=f"/post_actions/{postId}.json",
            params={"post_action_type_id": 2},
        )
        
        return result if result else {"ok": True}
    
    async def fetchPost(self, postId: int) -> PostInfo:
        """
        获取帖子详情
        
        Args:
            postId: 帖子ID
            
        Returns:
            帖子信息
        """
        result = await self._request(
            method="GET",
            path=f"/posts/{postId}.json",
        )
        
        return PostInfo.fromDict(result)
    
    async def editPost(self, postId: int, raw: str) -> dict[str, Any]:
        """
        编辑帖子
        
        Args:
            postId: 帖子ID
            raw: 新内容
            
        Returns:
            编辑结果
        """
        if self.config.dryRun:
            return {"dryRun": True, "postId": postId}
        
        result = await self._request(
            method="PUT",
            path=f"/posts/{postId}.json",
            json={"post": {"raw": raw}},
        )
        
        self.logger.info(f"编辑帖子成功: postId={postId}")
        return result
    
    # ============================================================
    # 分类相关接口
    # ============================================================
    
    async def fetchCategories(self) -> list[CategoryInfo]:
        """
        获取所有分类
        
        Returns:
            分类列表
        """
        result = await self._request(
            method="GET",
            path="/categories.json",
        )
        
        categories = result.get("category_list", {}).get("categories", [])
        return [CategoryInfo.fromDict(c) for c in categories]
    
    async def fetchCategory(self, categoryId: int) -> CategoryInfo:
        """
        获取分类详情
        
        Args:
            categoryId: 分类ID
            
        Returns:
            分类信息
        """
        result = await self._request(
            method="GET",
            path=f"/c/{categoryId}.json",
        )
        
        category = result.get("category", {})
        return CategoryInfo.fromDict(category)
    
    async def pickWritableCategoryId(self) -> Optional[int]:
        """
        选择一个可写入的分类ID
        
        Returns:
            分类ID，无可用分类返回None
        """
        categories = await self.fetchCategories()
        
        for category in categories:
            if category.readRestricted:
                continue
            if category.categoryId == 1:
                continue
            return category.categoryId
        
        for category in categories:
            if category.categoryId:
                return category.categoryId
        
        return None
    
    # ============================================================
    # 用户相关接口
    # ============================================================
    
    async def fetchUser(self, username: str) -> UserInfo:
        """
        获取用户信息
        
        Args:
            username: 用户名
            
        Returns:
            用户信息
        """
        result = await self._request(
            method="GET",
            path=f"/users/{username}.json",
        )
        
        user = result.get("user", {})
        return UserInfo.fromDict(user)
    
    async def fetchActiveUsers(self, limit: int = 50) -> list[UserInfo]:
        """
        获取活跃用户列表
        
        Args:
            limit: 最大返回数量
            
        Returns:
            用户列表
        """
        result = await self._request(
            method="GET",
            path="/admin/users/list/active.json",
            params={"limit": limit},
        )
        
        if isinstance(result, list):
            return [UserInfo.fromDict(u) for u in result[:limit]]
        
        return []
    
    # ============================================================
    # 搜索相关接口
    # ============================================================
    
    async def search(
        self,
        query: str,
        order: Optional[str] = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        """
        搜索内容
        
        Args:
            query: 搜索关键词
            order: 排序方式
            limit: 最大返回数量
            
        Returns:
            搜索结果
        """
        params = {"q": query, "limit": limit}
        
        if order:
            params["order"] = order
        
        result = await self._request(
            method="GET",
            path="/search.json",
            params=params,
        )
        
        return result
    
    # ============================================================
    # 状态检查接口
    # ============================================================
    
    async def healthCheck(self) -> dict[str, Any]:
        """
        健康检查
        
        Returns:
            健康状态
        """
        try:
            await self._request(method="GET", path="/site/basic-info.json")
            return {
                "ok": True,
                "baseUrl": self.config.baseUrl,
                "apiUsername": self.config.apiUsername,
                "dryRun": self.config.dryRun,
            }
        except Exception as e:
            return {
                "ok": False,
                "error": str(e),
                "baseUrl": self.config.baseUrl,
            }
    
    async def getSiteStats(self) -> dict[str, Any]:
        """
        获取站点统计信息
        
        Returns:
            统计信息
        """
        result = await self._request(
            method="GET",
            path="/site/statistics.json",
        )
        
        return result.get("statistics", {})
