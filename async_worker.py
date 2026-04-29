"""
Async processing infrastructure for non-blocking UI operations.
"""
import os
import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor

# ==========================================
# ⚡ Async Processing Infrastructure
# ==========================================

class AsyncProcessor:
    """Manages async processing for non-blocking UI operations."""
    
    def __init__(self, max_workers=None):
        self.max_workers = max_workers or max(4, (os.cpu_count() or 2) * 2)
        self.executor = ThreadPoolExecutor(max_workers=self.max_workers)
        self.loop = None
        self.loop_thread = None
        self._lock = threading.Lock()
        self._init_event = threading.Event()
        self._start_event_loop()
    
    def _start_event_loop(self):
        """Start the event loop in a dedicated thread."""
        def run_loop():
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)
            self._init_event.set()
            self.loop.run_forever()
        
        self.loop_thread = threading.Thread(target=run_loop, daemon=True, name="AsyncEventLoop")
        self.loop_thread.start()
        self._init_event.wait(timeout=5)
    
    def submit(self, func, *args, **kwargs):
        """Submit a task to be processed asynchronously. Returns a Future."""
        import concurrent.futures
        
        if not self.loop or not self.loop.is_running():
            return self.executor.submit(func, *args, **kwargs)
        
        future = concurrent.futures.Future()
        
        def create_task():
            try:
                coro = self._wrap_func(func, *args, **kwargs)
                task = self.loop.create_task(coro)
                
                def on_done(t):
                    try:
                        result = t.result()
                        future.set_result(result)
                    except Exception as e:
                        future.set_exception(e)
                
                task.add_done_callback(on_done)
            except Exception as e:
                future.set_exception(e)
        
        if self.loop.is_running():
            self.loop.call_soon_threadsafe(create_task)
        else:
            return self.executor.submit(func, *args, **kwargs)
        
        return future
    
    async def _wrap_func(self, func, *args, **kwargs):
        """Wrap a synchronous function for async execution."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(self.executor, func, *args, **kwargs)
    
    def shutdown(self):
        """Graceful shutdown of async processor."""
        if self.loop and self.loop.is_running():
            self.loop.call_soon_threadsafe(self.loop.stop)
        self.executor.shutdown(wait=True)
        if self.loop_thread and self.loop_thread.is_alive():
            self.loop_thread.join(timeout=5)
