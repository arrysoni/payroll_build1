import threading
import time


class DatabaseConnection:
    _instance = None
    _creation_lock = threading.Lock()                 # one lock, shared by everyone

    def __new__(cls):
        if cls._instance is None:                     # CHECK 1: no lock, fast path
            with cls._creation_lock:                  # only one thread at a time past here
                if cls._instance is None:             # CHECK 2: inside the lock
                    time.sleep(0.01)                  # pretend connecting is slow
                    cls._instance = super().__new__(cls)
        return cls._instance


created_instance_ids = []


def get_connection():
    connection = DatabaseConnection()
    created_instance_ids.append(id(connection))


workers = [threading.Thread(target=get_connection) for _ in range(5)]
for worker in workers:
    worker.start()
for worker in workers:
    worker.join()

print(f"Threads that asked: {len(created_instance_ids)}")
print(f"Different objects created: {len(set(created_instance_ids))}")