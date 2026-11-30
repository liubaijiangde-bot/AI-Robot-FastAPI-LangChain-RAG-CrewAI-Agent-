"""插件系统基础：动态工具加载、热更新、沙箱执行。"""
import importlib.util
import inspect
import logging
import sys
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class ToolParameter(BaseModel):
    """工具参数定义"""
    name: str
    type: str  # string, integer, boolean, array, object
    description: str
    required: bool = True
    default: Optional[Any] = None


class ToolMetadata(BaseModel):
    """工具元数据"""
    name: str
    description: str
    parameters: List[ToolParameter] = Field(default_factory=list)
    category: str = "general"
    version: str = "1.0.0"
    author: Optional[str] = None


class ToolPlugin(ABC):
    """工具插件基类"""

    @property
    @abstractmethod
    def metadata(self) -> ToolMetadata:
        """返回工具元数据"""
        pass

    @abstractmethod
    def execute(self, **kwargs) -> Any:
        """执行工具逻辑"""
        pass

    def validate_parameters(self, **kwargs) -> bool:
        """验证参数"""
        metadata = self.metadata

        for param in metadata.parameters:
            if param.required and param.name not in kwargs:
                raise ValueError(f"缺少必需参数: {param.name}")

        return True


class PluginManager:
    """插件管理器"""

    def __init__(self, plugin_dir: Optional[Path] = None):
        self.plugin_dir = plugin_dir or Path(__file__).parent
        self.plugins: Dict[str, ToolPlugin] = {}
        self.plugin_modules: Dict[str, Any] = {}

    def discover_plugins(self):
        """发现并加载所有插件"""
        if not self.plugin_dir.exists():
            logger.warning(f"插件目录不存在: {self.plugin_dir}")
            return

        # 扫描插件目录
        for plugin_file in self.plugin_dir.glob("*_plugin.py"):
            try:
                self.load_plugin(plugin_file)
            except Exception as e:
                logger.error(f"加载插件 {plugin_file} 失败: {e}")

        logger.info(f"已加载 {len(self.plugins)} 个插件")

    def load_plugin(self, plugin_path: Path):
        """加载单个插件"""
        module_name = plugin_path.stem

        # 动态导入模块
        spec = importlib.util.spec_from_file_location(module_name, plugin_path)
        if not spec or not spec.loader:
            raise ImportError(f"无法加载模块: {plugin_path}")

        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)

        # 查找插件类（继承自 ToolPlugin）
        for name, obj in inspect.getmembers(module, inspect.isclass):
            if issubclass(obj, ToolPlugin) and obj != ToolPlugin:
                # 实例化插件
                plugin = obj()
                plugin_name = plugin.metadata.name

                self.plugins[plugin_name] = plugin
                self.plugin_modules[plugin_name] = module

                logger.info(f"加载插件: {plugin_name} v{plugin.metadata.version}")

    def reload_plugin(self, plugin_name: str):
        """重新加载插件（热更新）"""
        if plugin_name not in self.plugin_modules:
            raise ValueError(f"插件不存在: {plugin_name}")

        # 重新加载模块
        module = self.plugin_modules[plugin_name]
        importlib.reload(module)

        # 重新实例化插件
        for name, obj in inspect.getmembers(module, inspect.isclass):
            if issubclass(obj, ToolPlugin) and obj != ToolPlugin:
                plugin = obj()
                self.plugins[plugin_name] = plugin
                logger.info(f"重新加载插件: {plugin_name}")
                break

    def get_plugin(self, name: str) -> Optional[ToolPlugin]:
        """获取插件"""
        return self.plugins.get(name)

    def list_plugins(self) -> List[Dict[str, Any]]:
        """列出所有插件"""
        return [
            {
                "name": plugin.metadata.name,
                "description": plugin.metadata.description,
                "category": plugin.metadata.category,
                "version": plugin.metadata.version,
                "author": plugin.metadata.author,
                "parameters": [p.dict() for p in plugin.metadata.parameters]
            }
            for plugin in self.plugins.values()
        ]

    def execute_plugin(self, name: str, **kwargs) -> Any:
        """执行插件"""
        plugin = self.get_plugin(name)

        if not plugin:
            raise ValueError(f"插件不存在: {name}")

        # 验证参数
        plugin.validate_parameters(**kwargs)

        # 执行（带异常捕获）
        try:
            result = plugin.execute(**kwargs)
            logger.info(f"执行插件 {name} 成功")
            return result
        except Exception as e:
            logger.error(f"执行插件 {name} 失败: {e}")
            raise

    def to_langchain_tools(self) -> List[Any]:
        """转换为 LangChain Tool 格式"""
        from langchain.tools import StructuredTool

        tools = []

        for plugin in self.plugins.values():
            metadata = plugin.metadata

            # 创建参数 schema
            def create_func(p=plugin):
                def func(**kwargs):
                    return p.execute(**kwargs)
                return func

            tool = StructuredTool.from_function(
                func=create_func(),
                name=metadata.name,
                description=metadata.description
            )

            tools.append(tool)

        return tools

    def to_crewai_tools(self) -> List[Any]:
        """转换为 CrewAI Tool 格式"""
        try:
            from crewai_tools import BaseTool

            tools = []

            for plugin in self.plugins.values():
                metadata = plugin.metadata

                # 动态创建 CrewAI 工具类
                class DynamicCrewTool(BaseTool):
                    name: str = metadata.name
                    description: str = metadata.description

                    def _run(self, **kwargs):
                        return plugin.execute(**kwargs)

                tools.append(DynamicCrewTool())

            return tools

        except ImportError:
            logger.warning("crewai_tools 未安装，无法转换为 CrewAI 工具")
            return []


# 全局插件管理器
plugin_manager = PluginManager()
