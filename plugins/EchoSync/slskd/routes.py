"""Slskd (Soulseek daemon) provider routes.

All paths here are relative to the plugin router prefix, which
plugin_loader mounts to /api/v1/plugins/<plugin_id>.

SlskdCard.svelte calls:
  GET  ${apiBase}/download-clients/active
  POST ${apiBase}/download-clients/activate
  GET  ${apiBase}/settings
  POST ${apiBase}/settings
  POST ${apiBase}/connection/test
  GET  ${apiBase}/settings/key
"""

import asyncio

import aiohttp
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from core.tiered_logger import get_logger

logger = get_logger("slskd_routes")

# The router will be mounted automatically by the plugin loader
router = APIRouter()


# ---------------------------------------------------------------------------
# Download-client proxies — SlskdCard needs these under its own apiBase
# ---------------------------------------------------------------------------


@router.get("/download-clients/active")
def get_active_download_client():
    """Proxy: return the currently active download client."""
    try:
        from core.settings import config_manager

        active_name = config_manager.get_active_download_client() or "slskd"
        is_active = active_name.lower() == "slskd"
        return {
            "active": is_active,
            "active_client": active_name,
            "name": active_name,
            "provider": active_name,
        }
    except Exception as e:
        logger.error(f"Failed to get active download client: {e}")
        return {
            "active": False,
            "active_client": None,
            "error": "Failed to get active download client",
        }


class ActivateClientRequest(BaseModel):
    provider: str | None = None
    client: str | None = None


@router.post("/download-clients/activate")
def activate_download_client(data: ActivateClientRequest | None = None):
    """Proxy: activate this plugin as the active download client."""
    try:
        from core.settings import config_manager

        target = (data.provider or data.client or "slskd") if data else "slskd"
        config_manager.set_active_download_client(target)
        config_manager.save_settings(config_manager.get_settings())
        return {"success": True, "active_client": target}
    except Exception as e:
        logger.error(f"Failed to activate download client: {e}")
        raise HTTPException(
            status_code=500, detail="Failed to activate download client"
        )


# ---------------------------------------------------------------------------
# Soulseek / slskd settings
# ---------------------------------------------------------------------------


def _as_bool(val, default: bool = True) -> bool:
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    s = str(val).strip().lower()
    if s in {"false", "0", "no", "off", ""}:
        return False
    if s in {"true", "1", "yes", "on"}:
        return True
    return default


def _sync_webhook_registration(require_secret: bool | None = None) -> dict:
    try:
        from .plugin import sync_webhook_registration
    except ImportError:
        from plugins.EchoSync.slskd.plugin import sync_webhook_registration
    return sync_webhook_registration(require_secret=require_secret)


@router.get("/settings")
def get_settings():
    """Get slskd configuration settings."""
    from core.nexus_framework.plugin_SDK import sdk

    try:
        slskd_url = sdk.config.get("slskd_url", "")
        server_name = sdk.config.get("server_name", "")
        require_webhook_secret = _as_bool(sdk.config.get("require_webhook_secret", True), default=True)
        api_key = sdk.secrets.get("api_key") or ""
        masked_api_key = "****" if api_key else ""

        return {
            "slskd_url": slskd_url,
            "server_name": server_name,
            "api_key": masked_api_key,
            "has_api_key": bool(api_key),
            "configured": bool(slskd_url and api_key),
            "require_webhook_secret": require_webhook_secret,
        }
    except Exception as e:
        logger.error(f"Failed to get slskd settings: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get slskd settings")


class SettingsRequest(BaseModel):
    slskd_url: str | None = ""
    api_key: str | None = ""
    server_name: str | None = ""
    require_webhook_secret: bool | None = None


@router.post("/settings")
def save_settings(data: SettingsRequest):
    """Save slskd configuration settings."""
    from core.nexus_framework.plugin_SDK import sdk

    try:
        if not data.slskd_url:
            raise HTTPException(status_code=400, detail="Server URL is required")

        slskd_url = data.slskd_url.strip()
        api_key = data.api_key.strip() if data.api_key else ""
        server_name = data.server_name.strip() if data.server_name else ""

        sdk.config.set("slskd_url", slskd_url)
        sdk.config.set("server_name", server_name)
        if data.require_webhook_secret is not None:
            sdk.config.set("require_webhook_secret", bool(data.require_webhook_secret))
            _sync_webhook_registration(require_secret=bool(data.require_webhook_secret))
        if api_key:
            sdk.secrets.set("api_key", api_key)

        logger.info(f"Saved slskd settings: url={slskd_url}")
        return {"success": True}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to save slskd settings: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to save slskd settings")


class TestConnectionRequest(BaseModel):
    slskd_url: str | None = None
    api_key: str | None = None


@router.post("/connection/test")
def test_connection(data: TestConnectionRequest | None = None):
    """Test connection to slskd server."""
    from core.nexus_framework.plugin_SDK import sdk

    try:
        slskd_url = (
            data.slskd_url if data and data.slskd_url else None
        ) or sdk.config.get("slskd_url", "")
        slskd_url = slskd_url.rstrip("/") if slskd_url else ""
        api_key = (
            (data.api_key if data and data.api_key else None)
            or sdk.secrets.get("api_key")
            or ""
        )

        if not slskd_url:
            raise HTTPException(status_code=400, detail="slskd URL not configured")
        if not api_key:
            raise HTTPException(status_code=400, detail="API key not configured")

        async def _test():
            try:
                async with aiohttp.ClientSession() as session, session.get(
                    f"{slskd_url}/api/v0/application",
                    headers={"X-API-Key": api_key},
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    if resp.status == 200:
                        d = await resp.json()
                        return {
                            "success": True,
                            "version": d.get("version", "unknown"),
                        }
                    if resp.status == 401:
                        return {"success": False, "error": "Invalid API key"}
                    return {
                        "success": False,
                        "error": f"Server returned {resp.status}",
                    }
            except aiohttp.ClientConnectorError:
                return {
                    "success": False,
                    "error": "Could not connect. Check URL and ensure slskd is running.",
                }
            except TimeoutError:
                return {"success": False, "error": "Connection timed out."}
            except Exception:
                return {"success": False, "error": "Connection failed."}

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            result = loop.run_until_complete(_test())
        finally:
            loop.close()

        if not result["success"]:
            return JSONResponse(status_code=400, content=result)
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to test slskd connection: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Connection test failed")


@router.get("/settings/key")
def get_api_key():
    """Return the raw API key (only used by UI show/hide toggle)."""
    from core.nexus_framework.plugin_SDK import sdk

    try:
        api_key = sdk.secrets.get("api_key") or ""
        if not api_key:
            raise HTTPException(status_code=404, detail="API key not configured")
        return {"api_key": api_key}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to fetch API key: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to fetch API key")


# ---------------------------------------------------------------------------
# Webhook info & test diagnostics
# ---------------------------------------------------------------------------


class WebhookSettingsRequest(BaseModel):
    require_webhook_secret: bool = True


@router.post("/webhooks/settings")
def save_webhook_settings(data: WebhookSettingsRequest):
    """Persist webhook authentication preference and re-register the slskd webhook endpoint."""
    from core.nexus_framework.plugin_SDK import sdk

    try:
        require_secret = bool(data.require_webhook_secret)
        sdk.config.set("require_webhook_secret", require_secret)
        endpoint = _sync_webhook_registration(require_secret=require_secret)
        return {
            "success": True,
            "require_webhook_secret": require_secret,
            "endpoint": endpoint,
        }
    except Exception as e:
        logger.error(f"Failed to save slskd webhook settings: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to save webhook settings")


@router.get("/webhooks/info")
def get_webhook_info():
    """Retrieve registered webhook endpoints and configuration for UI."""
    from core.plugins.sdk import sdk

    try:
        require_secret = _as_bool(sdk.config.get("require_webhook_secret", True), default=True)
        endpoint = sdk.webhooks.get_endpoint("download_status")
        if not endpoint or bool(endpoint.get("allow_unauthenticated", False)) != (not require_secret):
            endpoint = _sync_webhook_registration(require_secret=require_secret)
        return {
            "success": True,
            "require_webhook_secret": require_secret,
            "endpoint": endpoint,
        }
    except Exception as e:
        logger.error(f"Failed to get webhook info: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get webhook info")


@router.post("/webhooks/test")
async def test_webhook():
    """Simulate a test webhook ping to verify local ingress and dispatch."""
    from core.plugins.sdk import compute_plugin_crc32, dispatch_webhook, sdk

    try:
        endpoint = sdk.webhooks.get_endpoint("download_status")
        if not endpoint:
            endpoint = sdk.webhooks.register_endpoint("download_status")

        crc32_id = compute_plugin_crc32("EchoSync.slskd")
        test_payload = {
            "event": "TestPing",
            "message": "EchoSync Webhook Ping Verification",
            "timestamp": "now",
        }
        await dispatch_webhook(crc32_id, "download_status", test_payload)
        return {
            "success": True,
            "message": "Webhook dispatch test succeeded",
            "endpoint": endpoint.get("url"),
        }
    except Exception as e:
        logger.error(f"Webhook test dispatch failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Webhook test failed: {e}")
