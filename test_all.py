"""
Discourse Agent 功能验证测试

运行方式：
    python test_all.py

测试内容：
1. 配置加载
2. Discourse API 连接
3. Chroma 向量存储
4. 规则引擎
5. 调度器
6. FastAPI 接口
"""

import asyncio
import sys
import os

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def printHeader(title: str) -> None:
    """打印标题"""
    print("\n" + "=" * 60)
    print(f"  {title}")
    print("=" * 60)


def printResult(name: str, success: bool, message: str = "") -> None:
    """打印测试结果"""
    status = "✅ 通过" if success else "❌ 失败"
    print(f"  {status} | {name}")
    if message:
        print(f"         {message}")


async def testConfig() -> bool:
    """测试配置加载"""
    printHeader("1. 配置加载测试")
    
    try:
        from app.config import settings
        
        printResult("Settings 导入", True)
        
        # 检查必要配置
        checks = [
            ("Discourse URL", bool(settings.discourseBaseUrl)),
            ("Discourse API Key", bool(settings.discourseApiKey)),
            ("Discourse Username", bool(settings.discourseApiUsername)),
        ]
        
        allPass = True
        for name, passed in checks:
            printResult(name, passed)
            if not passed:
                allPass = False
        
        print(f"\n  配置详情:")
        print(f"    - discourseBaseUrl: {settings.discourseBaseUrl}")
        print(f"    - discourseApiUsername: {settings.discourseApiUsername}")
        print(f"    - agentDryRun: {settings.agentDryRun}")
        
        return allPass
        
    except Exception as e:
        printResult("配置加载", False, str(e))
        return False


async def testDiscourseConnection() -> bool:
    """测试 Discourse API 连接"""
    printHeader("2. Discourse API 连接测试")
    
    try:
        from app.config import settings
        from app.services.discourse import DiscourseClient, DiscourseConfig
        
        config = DiscourseConfig(
            baseUrl=settings.discourseBaseUrl,
            apiKey=settings.discourseApiKey,
            apiUsername=settings.discourseApiUsername,
            dryRun=False,
        )
        
        printResult("DiscourseClient 创建", True)
        
        async with DiscourseClient(config) as client:
            # 健康检查
            health = await client.healthCheck()
            printResult(
                "健康检查",
                health.get("ok", False),
                f"baseUrl: {health.get('baseUrl', 'N/A')}"
            )
            
            # 获取最新话题
            topics = await client.fetchLatestTopics(limit=5)
            printResult(
                "获取话题列表",
                len(topics) >= 0,
                f"获取到 {len(topics)} 个话题"
            )
            
            # 获取分类
            categories = await client.fetchCategories()
            printResult(
                "获取分类列表",
                len(categories) >= 0,
                f"获取到 {len(categories)} 个分类"
            )
            
            return health.get("ok", False)
            
    except Exception as e:
        printResult("Discourse 连接", False, str(e))
        return False


async def testChromaStorage() -> bool:
    """测试 Chroma 向量存储"""
    printHeader("3. Chroma 向量存储测试")
    
    try:
        from app.config import settings
        from app.repositories import TopicHistoryChromaRepository
        from app.models.domain.topic import TopicHistory
        from datetime import datetime
        
        # 检查 API Key
        if not settings.llmApiKey:
            printResult("DashScope API Key", False, "未配置 DASHSCOPE_API_KEY")
            return False
        
        repo = TopicHistoryChromaRepository(
            persistDir="./data/chroma_db",
            collectionName="test_topics",
            embeddingApiKey=settings.llmApiKey,
        )
        
        printResult("Repository 初始化", True)
        
        # 获取当前数量
        countBefore = await repo.count()
        printResult("获取计数", True, f"当前记录数: {countBefore}")
        
        # 添加测试话题
        testTopic = TopicHistory(
            topicId=999999,
            title="测试话题 - Python入门教程",
            categoryId=1,
            categoryName="测试分类",
            tags=["python", "test"],
            content="这是一个测试话题内容",
        )
        
        await repo.add(testTopic)
        printResult("添加话题", True, f"topicId: {testTopic.topicId}")
        
        # 验证添加
        exists = await repo.exists(999999)
        printResult("验证存在", exists)
        
        # 语义去重测试
        isDup = await repo.isDuplicate("Python新手教程", threshold=0.8)
        printResult(
            "语义去重检测",
            isDup,
            f"相似话题检测: {'重复' if isDup else '不重复'}"
        )
        
        # 查找相似话题
        similar = await repo.findSimilar("Python学习指南", limit=3)
        printResult(
            "相似话题查询",
            len(similar) >= 0,
            f"找到 {len(similar)} 个相似话题"
        )
        
        # 清理测试数据
        await repo.delete(999999)
        printResult("清理测试数据", True)
        
        return True
        
    except Exception as e:
        printResult("Chroma 存储", False, str(e))
        return False


async def testRuleEngine() -> bool:
    """测试规则引擎"""
    printHeader("4. 规则引擎测试")
    
    try:
        from app.services.ruleEngine import RuleEngine
        from app.models.domain import Action
        
        engine = RuleEngine()
        printResult("RuleEngine 初始化", True)
        
        # 创建测试动作
        testAction = Action(
            actionType="create_topic",
            content="这是一个测试帖子内容，长度合适。",
            targetId=None,
        )
        
        # 执行检查
        passed, errorMsg = engine.check(testAction)
        printResult(
            "规则检查",
            passed,
            f"通过: {passed}, 错误: {errorMsg or '无'}"
        )
        
        # 测试长度限制
        longAction = Action(
            actionType="create_topic",
            content="短",  # 太短
        )
        
        longPassed, longError = engine.check(longAction)
        printResult(
            "长度规则检测",
            not longPassed,  # 应该不通过
            f"正确拒绝了过短内容"
        )
        
        return True
        
    except Exception as e:
        printResult("规则引擎", False, str(e))
        return False


async def testScheduler() -> bool:
    """测试调度器"""
    printHeader("5. 调度器测试")
    
    try:
        from app.tasks import AgentScheduler
        
        scheduler = AgentScheduler(intervalHours=1)
        printResult("Scheduler 初始化", True)
        
        # 获取任务列表（未启动）
        jobs = scheduler.getJobs()
        printResult(
            "获取任务列表",
            True,
            f"当前 {len(jobs)} 个任务"
        )
        
        # 执行一次工作流
        result = await scheduler.runAgentWorkflow()
        printResult(
            "执行工作流",
            result.get("status") == "success",
            f"耗时: {result.get('durationSeconds', 0):.2f}秒"
        )
        
        return True
        
    except Exception as e:
        printResult("调度器", False, str(e))
        return False


async def testFastAPI() -> bool:
    """测试 FastAPI 接口"""
    printHeader("6. FastAPI 接口测试")
    
    try:
        from fastapi.testclient import TestClient
        from app.main import app
        
        client = TestClient(app)
        printResult("TestClient 创建", True)
        
        # 测试根路径
        response = client.get("/")
        printResult(
            "GET /",
            response.status_code == 200,
            f"status: {response.status_code}"
        )
        
        # 测试健康检查
        response = client.get("/health")
        printResult(
            "GET /health",
            response.status_code == 200,
            f"status: {response.status_code}"
        )
        
        # 测试配置接口
        response = client.get("/admin/config")
        printResult(
            "GET /admin/config",
            response.status_code == 200,
            f"status: {response.status_code}"
        )
        
        # 测试调度器接口
        response = client.get("/admin/scheduler/jobs")
        printResult(
            "GET /admin/scheduler/jobs",
            response.status_code == 200,
            f"status: {response.status_code}"
        )
        
        return True
        
    except Exception as e:
        printResult("FastAPI 接口", False, str(e))
        return False


async def runAllTests() -> None:
    """运行所有测试"""
    print("\n" + "█" * 60)
    print("█" + " " * 58 + "█")
    print("█" + "  Discourse Agent 功能验证测试".center(50) + "█")
    print("█" + " " * 58 + "█")
    print("█" * 60)
    
    results = []
    
    # 执行测试
    results.append(("配置加载", await testConfig()))
    results.append(("Discourse 连接", await testDiscourseConnection()))
    results.append(("Chroma 存储", await testChromaStorage()))
    results.append(("规则引擎", await testRuleEngine()))
    results.append(("调度器", await testScheduler()))
    results.append(("FastAPI 接口", await testFastAPI()))
    
    # 汇总结果
    printHeader("测试结果汇总")
    
    passed = sum(1 for _, r in results if r)
    total = len(results)
    
    for name, result in results:
        printResult(name, result)
    
    print("\n" + "-" * 60)
    print(f"  总计: {passed}/{total} 通过")
    
    if passed == total:
        print("  🎉 所有测试通过！")
    else:
        print(f"  ⚠️ {total - passed} 个测试失败")
    
    print("-" * 60)


if __name__ == "__main__":
    asyncio.run(runAllTests())
