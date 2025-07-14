"""backend.routers.control
任务控制相关路由：启动、停止、重启等
"""
from __future__ import annotations

import logging
from fastapi import APIRouter, HTTPException, Depends

from backend.deps import require_authenticated_user
from backend.schemas import MessageResponse
from schemas import User

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/control",
    tags=["任务控制"],
)


@router.post("/stop-ocr", response_model=MessageResponse, summary="停止OCR服务")
async def stop_ocr_service(
    current_user: User = Depends(require_authenticated_user)
):
    """
    停止本地OCR服务
    
    需要认证用户权限
    """
    logger.info(f"用户 {current_user.username} 请求停止OCR服务")
    
    try:
        # 尝试获取现有OCR服务实例并停止
        from core.ocr.providers.local_service.service import OCRService
        
        # 直接访问已存在的实例，不创建新实例
        if OCRService._instance is not None:
            service = OCRService._instance
            if hasattr(service, 'stop_service'):
                service.stop_service()
                logger.info("OCR服务已成功停止")
                return MessageResponse(message="OCR服务已停止")
            else:
                logger.warning("OCR服务实例没有停止方法")
                return MessageResponse(message="OCR服务停止方法不可用")
        else:
            logger.info("OCR服务实例不存在，可能已经停止")
            return MessageResponse(message="OCR服务未运行或已停止")
            
    except ImportError as import_error:
        logger.error(f"导入OCR服务模块失败: {import_error}")
        raise HTTPException(
            status_code=500, 
            detail="本地OCR服务不可用"
        )
    except Exception as e:
        logger.error(f"停止OCR服务失败: {e}", exc_info=True)
        raise HTTPException(
            status_code=500, 
            detail=f"停止OCR服务失败: {str(e)}"
        )


@router.post("/restart-ocr", response_model=MessageResponse, summary="重启OCR服务")
async def restart_ocr_service(
    current_user: User = Depends(require_authenticated_user)
):
    """
    重启本地OCR服务
    
    需要认证用户权限
    """
    logger.info(f"用户 {current_user.username} 请求重启OCR服务")
    
    try:
        from core.ocr.providers.local_service.service import get_ocr_service
        
        try:
            service = get_ocr_service()
            if service and hasattr(service, 'stop_service'):
                # 先停止服务
                service.stop_service()
                logger.info("OCR服务已停止")
                
                # 重新启动服务
                if hasattr(service, 'start_service'):
                    service.start_service()
                    logger.info("OCR服务已重新启动")
                    return MessageResponse(message="OCR服务已重启")
                else:
                    logger.warning("OCR服务没有启动方法")
                    return MessageResponse(message="OCR服务已停止，但无法自动重启")
            else:
                logger.warning("OCR服务实例不存在")
                return MessageResponse(message="OCR服务未运行")
                
        except Exception as service_error:
            logger.error(f"重启OCR服务失败: {service_error}")
            raise HTTPException(
                status_code=500,
                detail=f"重启OCR服务失败: {str(service_error)}"
            )
            
    except ImportError as import_error:
        logger.error(f"导入OCR服务模块失败: {import_error}")
        raise HTTPException(
            status_code=500, 
            detail="本地OCR服务不可用"
        )
    except Exception as e:
        logger.error(f"重启OCR服务时发生未知错误: {e}", exc_info=True)
        raise HTTPException(
            status_code=500, 
            detail=f"重启OCR服务失败: {str(e)}"
        )


@router.get("/ocr-status", summary="获取OCR服务状态")
async def get_ocr_service_status(
    current_user: User = Depends(require_authenticated_user)
):
    """
    获取本地OCR服务运行状态
    
    需要认证用户权限
    """
    logger.debug(f"用户 {current_user.username} 查询OCR服务状态")
    
    try:
        from core.ocr.providers.local_service.service import get_ocr_service
        
        try:
            service = get_ocr_service()
            if service and hasattr(service, '_process'):
                is_alive = service._process and service._process.is_alive()
                return {
                    "running": is_alive,
                    "message": "OCR服务正在运行" if is_alive else "OCR服务已停止",
                    "service_exists": True
                }
            else:
                return {
                    "running": False,
                    "message": "OCR服务实例不存在",
                    "service_exists": False
                }
                
        except Exception as service_error:
            logger.error(f"获取OCR服务状态失败: {service_error}")
            return {
                "running": False,
                "message": f"无法获取服务状态: {str(service_error)}",
                "service_exists": False
            }
            
    except ImportError as import_error:
        logger.error(f"导入OCR服务模块失败: {import_error}")
        return {
            "running": False,
            "message": "本地OCR服务模块不可用",
            "service_exists": False
        } 