"""Locust 压测脚本：用于负载测试和压力测试。

使用方式：
    pip install locust
    locust -f tests/locustfile.py --host=http://localhost:8000

然后访问 http://localhost:8089 进入 Web UI 配置用户数和启动压测。
"""
from locust import HttpUser, task, between


class AIRobotUser(HttpUser):
    """模拟用户"""

    wait_time = between(1, 3)  # 每个请求间隔 1-3 秒

    def on_start(self):
        """用户启动时执行"""
        # 可以在这里进行登录等初始化操作
        self.session_id = f"locust_user_{self.environment.runner.user_count}"

    @task(5)
    def chat_knowledge(self):
        """知识问答（权重 5）"""
        messages = [
            "怎么申请退款？",
            "退货运费谁承担？",
            "七天无理由退货规则是什么？",
            "售后政策是什么？"
        ]

        self.client.post("/api/v1/chat", json={
            "message": messages[hash(self.session_id) % len(messages)],
            "session_id": self.session_id
        })

    @task(2)
    def chat_order(self):
        """订单查询（权重 2）"""
        self.client.post("/api/v1/chat", json={
            "message": "查询订单 ORD123456",
            "session_id": self.session_id
        })

    @task(3)
    def chat_general(self):
        """闲聊（权重 3）"""
        messages = ["你好", "谢谢", "再见", "你能做什么？"]

        self.client.post("/api/v1/chat", json={
            "message": messages[hash(self.session_id) % len(messages)],
            "session_id": self.session_id
        })

    @task(1)
    def get_stats(self):
        """获取统计信息（权重 1）"""
        self.client.get("/api/v1/stats")

    @task(1)
    def health_check(self):
        """健康检查（权重 1）"""
        self.client.get("/health")


class AdminUser(HttpUser):
    """管理员用户（测试管理接口）"""

    wait_time = between(5, 10)  # 管理操作较慢

    @task
    def list_knowledge_bases(self):
        """列出知识库"""
        self.client.get("/api/v1/knowledge-bases")

    @task
    def get_traces(self):
        """获取链路追踪"""
        self.client.get("/api/v1/traces")
