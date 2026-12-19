import queue
import threading
import time

order_queue = queue.Queue(maxsize=3)
NUMBER_OF_COOKS = 2


def cook(cook_name):
    while True:
        order_number = order_queue.get()
        if order_number is None:
            order_queue.task_done()                # the sentinel counts too
            print(f"{cook_name}: going home")
            break
        print(f"{cook_name}: cooking order {order_number}")
        time.sleep(0.3)
        order_queue.task_done()                    # "I finished this one"


cook_threads = [
    threading.Thread(target=cook, args=(f"cook_{cook_number}",))
    for cook_number in range(1, NUMBER_OF_COOKS + 1)
]
for cook_thread in cook_threads:
    cook_thread.start()

# main program acts as the waiter this time
for order_number in range(1, 7):
    order_queue.put(order_number)
print("main: all orders placed, waiting for them to be cooked...")

order_queue.join()                                 # wait until all 6 are task_done
print("main: every order is cooked!")

for _ in range(NUMBER_OF_COOKS):                   # now send the cooks home
    order_queue.put(None)
for cook_thread in cook_threads:
    cook_thread.join()
print("main: kitchen closed")