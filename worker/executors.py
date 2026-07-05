import asyncio
import httpx
import random
import logging
from typing import Dict, Any, Callable, Awaitable

logger = logging.getLogger(__name__)

# Type definition for logging callback: (level: str, message: str) -> None
LogCallback = Callable[[str, str], None]

async def execute_http_request(payload: Dict[str, Any], log: LogCallback) -> Dict[str, Any]:
    """Execute an HTTP request job type."""
    url = payload.get("url")
    if not url:
        raise ValueError("Missing required 'url' parameter in payload")
        
    method = payload.get("method", "GET").upper()
    headers = payload.get("headers", {})
    body = payload.get("body")
    timeout = float(payload.get("timeout", 10.0))
    
    log("INFO", f"Initiating HTTP {method} request to URL: {url} with timeout {timeout}s")
    
    async with httpx.AsyncClient() as client:
        try:
            response = await client.request(
                method=method,
                url=url,
                headers=headers,
                content=body if isinstance(body, str) else None,
                json=body if isinstance(body, dict) else None,
                timeout=timeout
            )
            
            log("INFO", f"HTTP Response status code: {response.status_code}")
            log("INFO", f"Headers: {dict(response.headers)}")
            
            # If response is unsuccessful, raise error to trigger retry policy
            if response.status_code >= 400:
                log("ERROR", f"HTTP request failed with status {response.status_code}")
                raise httpx.HTTPStatusError(
                    message=f"Request failed with status code {response.status_code}",
                    request=response.request,
                    response=response
                )
                
            log("INFO", "HTTP request completed successfully.")
            return {
                "status_code": response.status_code,
                "text": response.text[:2000],  # Truncate text if too long
                "headers": dict(response.headers)
            }
            
        except httpx.RequestError as exc:
            log("ERROR", f"An HTTP error occurred while requesting {exc.request.url!r}: {exc}")
            raise

async def execute_computation(payload: Dict[str, Any], log: LogCallback) -> Dict[str, Any]:
    """Simulate a heavy calculation / CPU bound task."""
    iterations = int(payload.get("iterations", 5))
    sleep_ms = int(payload.get("sleep_ms", 1000))
    
    log("INFO", f"Starting computation task with {iterations} iterations and {sleep_ms}ms step delay")
    
    total = 0
    for i in range(1, iterations + 1):
        # Simulate processing step
        await asyncio.sleep(sleep_ms / 1000.0)
        total += i * 42
        log("INFO", f"Iteration {i}/{iterations} complete. Subtotal: {total}")
        
    log("INFO", "Computation task completed successfully.")
    return {"status": "success", "result": total, "iterations": iterations}

async def execute_email_simulation(payload: Dict[str, Any], log: LogCallback) -> Dict[str, Any]:
    """Simulate sending an email (with error injection capabilities to test retries)."""
    to_email = payload.get("to_email")
    subject = payload.get("subject", "Test Email")
    body = payload.get("body", "")
    should_fail = payload.get("should_fail", False)
    failure_rate = float(payload.get("failure_rate", 0.0))
    
    if not to_email:
        raise ValueError("Missing 'to_email' parameter")
        
    log("INFO", f"Preparing email dispatch. Destination: {to_email}")
    log("INFO", f"Subject: {subject}")
    await asyncio.sleep(1.0)
    
    log("INFO", "Connecting to SMTP server at smtp.mail-simulator.local:587...")
    await asyncio.sleep(0.5)
    
    # Inject errors
    if should_fail or (failure_rate > 0.0 and random.random() < failure_rate):
        log("ERROR", "SMTP Connection lost during handshake.")
        raise ConnectionError("SMTP Connection timeout: Failed to connect to server smtp.mail-simulator.local")
        
    log("INFO", f"SMTP handshake successful. Transferring message payload...")
    await asyncio.sleep(0.5)
    
    log("INFO", f"Email successfully accepted by recipient SMTP daemon. Message-ID: <{random.randint(10000, 99999)}@smtp.local>")
    return {"status": "sent", "recipient": to_email, "timestamp": str(asyncio.get_event_loop().time())}

async def execute_db_query(payload: Dict[str, Any], log: LogCallback) -> Dict[str, Any]:
    """Simulate running an expensive analytical DB query."""
    sql = payload.get("sql", "SELECT COUNT(*) FROM analytics;")
    log("INFO", f"Compiling database query plan for: {sql}")
    await asyncio.sleep(0.5)
    
    log("INFO", "Executing sequential table scans on historical partitions...")
    await asyncio.sleep(1.0)
    
    rows_processed = random.randint(1000, 50000)
    log("INFO", f"Query executed successfully. Processed {rows_processed} rows.")
    return {"status": "success", "query": sql, "rows_processed": rows_processed}


# Registry of available executors
EXECUTORS: Dict[str, Callable[[Dict[str, Any], LogCallback], Awaitable[Dict[str, Any]]]] = {
    "http_request": execute_http_request,
    "computation": execute_computation,
    "email_simulation": execute_email_simulation,
    "db_query": execute_db_query
}

async def run_executor(name: str, payload: Dict[str, Any], log: LogCallback) -> Dict[str, Any]:
    """Dispatch execution to the appropriate executor function based on name."""
    if name not in EXECUTORS:
        log("ERROR", f"Executor type '{name}' is not registered.")
        raise ValueError(f"No executor registered for type '{name}'")
    return await EXECUTORS[name](payload, log)
