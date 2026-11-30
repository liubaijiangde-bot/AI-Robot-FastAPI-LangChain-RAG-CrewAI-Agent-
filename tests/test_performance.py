"""性能测试：压测脚本、基准测试。"""
import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from typing import List, Dict

import httpx


class PerformanceTest:
    """性能测试工具"""

    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
        self.results: List[Dict] = []

    async def test_chat_endpoint(self, message: str, session_id: str) -> Dict:
        """测试对话接口"""
        start_time = time.time()

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{self.base_url}/api/v1/chat",
                    json={"message": message, "session_id": session_id}
                )

                elapsed = time.time() - start_time

                return {
                    "status": response.status_code,
                    "elapsed": elapsed,
                    "success": response.status_code == 200,
                    "error": None
                }

        except Exception as e:
            elapsed = time.time() - start_time
            return {
                "status": 0,
                "elapsed": elapsed,
                "success": False,
                "error": str(e)
            }

    async def run_concurrent_requests(self, num_requests: int, concurrency: int):
        """并发测试"""
        print(f"开始压测：{num_requests} 个请求，并发数 {concurrency}")

        messages = [
            "怎么申请退款？",
            "退货运费谁承担？",
            "七天无理由退货规则",
            "查询订单 ORD123456",
            "你好"
        ]

        # 创建任务
        tasks = []
        for i in range(num_requests):
            message = messages[i % len(messages)]
            session_id = f"perf_test_{i % 10}"  # 10 个会话轮询
            tasks.append(self.test_chat_endpoint(message, session_id))

        # 限制并发数
        results = []
        for i in range(0, len(tasks), concurrency):
            batch = tasks[i:i + concurrency]
            batch_results = await asyncio.gather(*batch)
            results.extend(batch_results)

            print(f"完成: {min(i + concurrency, num_requests)}/{num_requests}")

        self.results = results

    def print_report(self):
        """打印测试报告"""
        if not self.results:
            print("没有测试结果")
            return

        total = len(self.results)
        success = sum(1 for r in self.results if r["success"])
        failed = total - success

        latencies = [r["elapsed"] for r in self.results if r["success"]]

        if latencies:
            avg_latency = sum(latencies) / len(latencies)
            min_latency = min(latencies)
            max_latency = max(latencies)
            p95_latency = sorted(latencies)[int(len(latencies) * 0.95)]
        else:
            avg_latency = min_latency = max_latency = p95_latency = 0

        print("\n" + "=" * 60)
        print("性能测试报告")
        print("=" * 60)
        print(f"总请求数: {total}")
        print(f"成功: {success} ({success/total*100:.1f}%)")
        print(f"失败: {failed} ({failed/total*100:.1f}%)")
        print(f"平均延迟: {avg_latency*1000:.1f} ms")
        print(f"最小延迟: {min_latency*1000:.1f} ms")
        print(f"最大延迟: {max_latency*1000:.1f} ms")
        print(f"P95 延迟: {p95_latency*1000:.1f} ms")

        if failed > 0:
            print("\n错误统计:")
            error_counts = {}
            for r in self.results:
                if not r["success"]:
                    error = r.get("error", "Unknown")
                    error_counts[error] = error_counts.get(error, 0) + 1

            for error, count in error_counts.items():
                print(f"  {error}: {count}")

        print("=" * 60)


async def main():
    """主函数"""
    test = PerformanceTest()

    # 参数配置
    num_requests = 100
    concurrency = 10

    # 运行测试
    await test.run_concurrent_requests(num_requests, concurrency)

    # 打印报告
    test.print_report()


if __name__ == "__main__":
    print("AI Robot 性能测试工具")
    print("=" * 60)
    asyncio.run(main())
