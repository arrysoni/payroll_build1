import queue
import threading
import time

order_queue = queue.Queue(maxsize=3)
NUMBER_OF_COOKS = 2

def waiter():
    for order_number in range(1, 7):
        order_queue.put(order_number)
    for _ in range(NUMBER_OF_COOKS):               # one stop signal per cook
        order_queue.put(None)
    print("waiter: sent the stop signals")

def cook(cook_name):
    while True:
        order_number = order_queue.get()
        if order_number is None:                   # sentinel? stop working
            print(f"{cook_name}: got stop signal, going home")
            break
        print(f"{cook_name}: cooking order {order_number}")
        time.sleep(0.3)

waiter_thread = threading.Thread(target=waiter)
cook_threads = [
    threading.Thread(target=cook, args=("cook_1",)),
    threading.Thread(target=cook, args=("cook_2",)),
]


waiter_thread.start()
for cook_thread in cook_threads:
    cook_thread.start()

waiter_thread.join()
for cook_thread in cook_threads:
    cook_thread.join()
print("all orders done")