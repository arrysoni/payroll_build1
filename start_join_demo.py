import threading
import time


def slow_worker():
    time.sleep(1)
    print("worker: finished")


worker = threading.Thread(target=slow_worker)
worker.start()
print("main: worker started")
worker.join()
print("main: done")