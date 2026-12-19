import queue
import threading
import time

order_queue = queue.Queue(maxsize=2)   # the rail holds at most 2 tickets


def waiter():
    for order_number in range(1, 6):
        print(f"waiter: trying to add order {order_number}")
        order_queue.put(order_number)          # blocks (waits) if the queue is full
        print(f"waiter: added order {order_number}")


def cook():
    time.sleep(1)                              # cook shows up 1 second late
    for _ in range(5):
        order_number = order_queue.get()       # blocks (waits) if the queue is empty
        print(f"cook:   cooking order {order_number}")
        time.sleep(0.5)                        # cooking takes time


waiter_thread = threading.Thread(target=waiter)
cook_thread = threading.Thread(target=cook)
waiter_thread.start()
cook_thread.start()
waiter_thread.join()
cook_thread.join()
print("all orders done")