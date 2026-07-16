import customtkinter as ctk

from core.auth import authenticate
from gui.dashboard import DashboardWindow
from gui.windowing import center_window


class LoginWindow(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        self.title("SEIS-VAULT SOC Login")
        center_window(self, 420, 360)
        self.resizable(False, False)

        self.grid_columnconfigure(0, weight=1)

        title = ctk.CTkLabel(self, text="SEIS-VAULT", font=("Segoe UI", 30, "bold"))
        title.grid(row=0, column=0, padx=28, pady=(36, 4), sticky="ew")
        subtitle = ctk.CTkLabel(self, text="SOC Security Operations Console", text_color="#9ca3af")
        subtitle.grid(row=1, column=0, padx=28, pady=(0, 28), sticky="ew")

        self.username = ctk.CTkEntry(self, placeholder_text="Username", height=42)
        self.username.grid(row=2, column=0, padx=40, pady=8, sticky="ew")
        self.password = ctk.CTkEntry(self, placeholder_text="Password", show="*", height=42)
        self.password.grid(row=3, column=0, padx=40, pady=8, sticky="ew")
        self.password.bind("<Return>", lambda _event: self.login())

        self.message = ctk.CTkLabel(self, text="", text_color="#f87171")
        self.message.grid(row=4, column=0, padx=40, pady=(6, 2), sticky="ew")

        button = ctk.CTkButton(self, text="Sign in", height=42, command=self.login)
        button.grid(row=5, column=0, padx=40, pady=14, sticky="ew")

        hint = ctk.CTkLabel(self, text="Default: admin / Admin@123", text_color="#6b7280", font=("Segoe UI", 12))
        hint.grid(row=6, column=0, padx=40, pady=(8, 0), sticky="ew")

    def login(self):
        user = authenticate(self.username.get().strip(), self.password.get())
        if not user:
            self.message.configure(text="Invalid username or password")
            return
        self.destroy()
        dashboard = DashboardWindow(user)
        dashboard.mainloop()
