import asyncio
import json
import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from typing import List

from backend.utils.redis_client import redis_client

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ws", tags=["WebSockets"])

class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(f"New WebSocket client connected. Active connections: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
            logger.info(f"WebSocket client disconnected. Active connections: {len(self.active_connections)}")

    async def broadcast(self, message: dict):
        # Send json formatted data to all subscribers
        inactive = []
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception as e:
                # Connection is broken
                logger.debug(f"Failed to send websocket message: {e}")
                inactive.append(connection)
                
        # Clean up stale connections
        for conn in inactive:
            self.disconnect(conn)

manager = ConnectionManager()

# Background Redis Listener
async def redis_pubsub_listener():
    """Listens to Redis pub/sub channels and broadcasts events to active WebSockets."""
    if not redis_client:
        logger.warning("Redis client unavailable. WebSocket live updates will be disabled.")
        return
        
    pubsub = redis_client.pubsub()
    pubsub.subscribe("job_updates", "job_logs", "worker_heartbeats")
    logger.info("Redis Pub/Sub WebSocket listener thread started.")
    
    while True:
        try:
            # Check for messages (non-blocking sleep/poll)
            message = pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if message:
                channel = message["channel"]
                data_str = message["data"]
                
                payload = {"channel": channel, "data": {}}
                
                # Format specific data payload based on channel
                try:
                    if channel == "job_updates":
                        # Format: {status}:{job_id}:{project_id}
                        parts = data_str.split(":", 2)
                        if len(parts) == 3:
                            payload["data"] = {
                                "status": parts[0],
                                "job_id": parts[1],
                                "project_id": parts[2]
                            }
                    elif channel == "job_logs":
                        # Format: {job_id}:{level}:{message}
                        parts = data_str.split(":", 2)
                        if len(parts) == 3:
                            payload["data"] = {
                                "job_id": parts[0],
                                "level": parts[1],
                                "message": parts[2]
                            }
                    elif channel == "worker_heartbeats":
                        # Format: {worker_id}:{cpu}:{memory}:{active_tasks}
                        parts = data_str.split(":", 3)
                        if len(parts) == 4:
                            payload["data"] = {
                                "worker_id": parts[0],
                                "cpu": float(parts[1]),
                                "memory": float(parts[2]),
                                "active_tasks": int(parts[3])
                            }
                except ValueError as val_err:
                    logger.debug(f"Parsing error for pubsub msg: {val_err}")
                    # fallback
                    payload["data"] = {"raw": data_str}
                
                await manager.broadcast(payload)
            else:
                await asyncio.sleep(0.1)
        except asyncio.CancelledError:
            logger.info("Redis Pub/Sub WebSocket listener cancelled.")
            break
        except Exception as e:
            logger.error(f"Error in Redis Pub/Sub WebSocket listener: {e}")
            await asyncio.sleep(2)


@router.websocket("/dashboard")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket route to streams live telemetry to clients."""
    await manager.connect(websocket)
    try:
        while True:
            # Maintain connection alive by listening for ping-like signals
            # Clients do not need to send frames, but we must read to detect disconnects
            data = await websocket.receive_text()
            # Echo back to verify connection
            await websocket.send_json({"type": "pong", "message": "Connection active"})
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"WebSocket execution error: {e}")
        manager.disconnect(websocket)
