"""插件管理相关 API 端点"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.plugins.base import plugin_manager
from app.services.auth import require_editor, require_role

router = APIRouter(prefix="/api/v1/plugins", tags=["插件"])


class ExecutePluginRequest(BaseModel):
    """执行插件请求"""
    name: str
    parameters: dict


@router.get("/")
def list_plugins(_auth=Depends(require_role)):
    """列出所有插件"""
    return {"plugins": plugin_manager.list_plugins()}


@router.get("/{plugin_name}")
def get_plugin(plugin_name: str, _auth=Depends(require_role)):
    """获取插件详情"""
    plugin = plugin_manager.get_plugin(plugin_name)

    if not plugin:
        raise HTTPException(status_code=404, detail="插件不存在")

    metadata = plugin.metadata

    return {
        "name": metadata.name,
        "description": metadata.description,
        "category": metadata.category,
        "version": metadata.version,
        "author": metadata.author,
        "parameters": [p.model_dump() if hasattr(p, "model_dump") else p.dict() for p in metadata.parameters]
    }


@router.post("/execute")
def execute_plugin(req: ExecutePluginRequest, _auth=Depends(require_editor)):
    """执行插件"""
    try:
        result = plugin_manager.execute_plugin(req.name, **req.parameters)
        return {"success": True, "result": result}

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"插件执行失败: {str(e)}")


@router.post("/{plugin_name}/reload")
def reload_plugin(plugin_name: str, _auth=Depends(require_editor)):
    """重新加载插件（热更新）"""
    try:
        plugin_manager.reload_plugin(plugin_name)
        return {"reloaded": True}

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"重载失败: {str(e)}")
