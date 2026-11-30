"""示例插件：天气查询工具。"""
from typing import Any

from app.plugins.base import ToolPlugin, ToolMetadata, ToolParameter


class WeatherPlugin(ToolPlugin):
    """天气查询插件"""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="weather_query",
            description="查询指定城市的天气信息",
            parameters=[
                ToolParameter(
                    name="city",
                    type="string",
                    description="城市名称（如：北京、上海、广州）",
                    required=True
                ),
                ToolParameter(
                    name="days",
                    type="integer",
                    description="查询未来几天的天气（1-7天）",
                    required=False,
                    default=1
                )
            ],
            category="utility",
            version="1.0.0",
            author="AI Robot Team"
        )

    def execute(self, city: str, days: int = 1, **kwargs) -> Any:
        """执行天气查询"""
        # 这里是 Mock 数据，实际应调用天气 API
        # 例如：https://api.openweathermap.org/data/2.5/weather

        mock_weather = {
            "北京": {"temp": "15°C", "condition": "晴", "humidity": "45%"},
            "上海": {"temp": "20°C", "condition": "多云", "humidity": "60%"},
            "广州": {"temp": "28°C", "condition": "阴", "humidity": "75%"},
            "深圳": {"temp": "27°C", "condition": "小雨", "humidity": "80%"}
        }

        weather_data = mock_weather.get(city, {
            "temp": "N/A",
            "condition": "未知",
            "humidity": "N/A"
        })

        result = (
            f"{city}的天气情况：\n"
            f"温度：{weather_data['temp']}\n"
            f"天气：{weather_data['condition']}\n"
            f"湿度：{weather_data['humidity']}"
        )

        if days > 1:
            result += f"\n（未来{days}天预报功能开发中）"

        return result
