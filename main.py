from core.database import init_database
from iot.listener import start_iot_server
from gui.login import LoginWindow


def main():
    init_database()
    start_iot_server()
    app = LoginWindow()
    app.mainloop()


if __name__ == "__main__":
    main()
