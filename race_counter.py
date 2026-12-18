import threading
import time

shared_counter = 0
INCREMENTS_PER_THREAD = 100_000
counter_lock = threading.Lock()          # NEW: one key, shared by both threads


def add_one_many_times():
    global shared_counter
    for _ in range(INCREMENTS_PER_THREAD):
        with counter_lock:               # NEW: take the key (wait if someone has it)
            value_i_read = shared_counter
            time.sleep(0)
            shared_counter = value_i_read + 1
        # leaving the "with" block gives the key back automatically


first_worker = threading.Thread(target=add_one_many_times)
second_worker = threading.Thread(target=add_one_many_times)

start_time = time.perf_counter()
first_worker.start()
second_worker.start()
first_worker.join()
second_worker.join()
elapsed_seconds = time.perf_counter() - start_time

print(f"Expected: {2 * INCREMENTS_PER_THREAD:,}")
print(f"Got:      {shared_counter:,}")
print(f"Time:     {elapsed_seconds:.2f}s")