import asyncio
import signal
import sys
import os

# Adjust sys.path to enable imports of backend modules from parent directory
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.utils.logger import setup_logger
from backend.database.init_db import init_database
from worker.worker_engine import WorkerEngine
from worker.cron_scheduler import CronScheduler

# Initialize logging for the worker process
logger = setup_logger("worker_service")

async def main():
    logger.info("Initializing worker node...")
    
    # 1. Initialize database tables and seed defaults
    try:
        init_database()
    except Exception as e:
        logger.error(f"Critical: Database initialization failed: {e}")
        sys.exit(1)
        
    # 2. Instantiate services
    engine = WorkerEngine()
    scheduler = CronScheduler()
    
    loop = asyncio.get_running_loop()
    
    # 3. Graceful shutdown handler
    async def shutdown(sig_name):
        logger.info(f"Received exit signal: {sig_name}")
        # Stop cron scheduling
        await scheduler.shutdown()
        # Gracefully shutdown worker execution tasks
        await engine.shutdown()
        
        # Stop the event loop
        tasks = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
        for task in tasks:
            task.cancel()
        logger.info("Exit handler complete. Halting event loop.")
        loop.stop()

    # Register OS signals for graceful termination
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, lambda s=sig: asyncio.create_task(shutdown(s.name)))
        except NotImplementedError:
            # Signal handlers not implemented on Windows event loop
            pass

    # 4. Start services in concurrent asyncio tasks
    try:
        engine_task = asyncio.create_task(engine.start())
        scheduler_task = asyncio.create_task(scheduler.start())
        
        # Wait until tasks are terminated/cancelled
        await asyncio.gather(engine_task, scheduler_task)
    except asyncio.CancelledError:
        pass
    except Exception as e:
        logger.error(f"Fatal error in worker service loop: {e}")
    finally:
        logger.info("Worker process exited.")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
