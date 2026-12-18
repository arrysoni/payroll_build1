class DatabaseConnection:
    _instance = None

    def __new__(cls, db_path="payroll.db"):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, db_path="payroll.db"):
        self.db_path = db_path


first_connection = DatabaseConnection()
first_connection.db_path = "test.db"

second_connection = DatabaseConnection()

print(f"Same object?  {first_connection is second_connection}")
print(f"first:  {first_connection.db_path}")
print(f"second: {second_connection.db_path}")