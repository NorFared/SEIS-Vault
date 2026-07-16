import queue
import re
import threading

import customtkinter as ctk

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    serial = None
    list_ports = None

from core.database import (
    active_sessions,
    dashboard_counts,
    eid_card_details,
    erase_eid_card,
    latest_scanned_card,
    recent_events,
    write_eid_card,
)
from core.monitor import computer_activity
from gui.windowing import center_window


class DashboardWindow(ctk.CTk):
    def __init__(self, user):
        super().__init__()
        self.user = user
        self.title("SEIS-VAULT SOC Dashboard")
        center_window(self, 1260, 760)
        self.minsize(1040, 650)
        self.configure(fg_color="#0b1220")

        self.active_page = "dashboard"
        self.cards = {}
        self.form_entries = {}
        self.serial_connection = None
        self.serial_running = False
        self.serial_queue = queue.Queue()
        self.preferred_serial_port = "COM3"
        self.serial_auto_enabled = True
        self.serial_waiting_announced = False

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.protocol("WM_DELETE_WINDOW", self.on_close)

        self.build_sidebar()
        self.content = ctk.CTkFrame(self, fg_color="transparent")
        self.content.grid(row=0, column=1, sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)

        self.dashboard_page = self.build_dashboard_page()
        self.create_card_page = self.build_create_card_page()
        self.terminal_page = self.build_terminal_page()
        self.show_page("dashboard")
        self.refresh()
        self.poll_serial_queue()
        self.after(800, self.auto_connect_serial)

    def build_sidebar(self):
        sidebar = ctk.CTkFrame(self, width=210, corner_radius=0, fg_color="#070d18")
        sidebar.grid(row=0, column=0, sticky="ns")
        sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(sidebar, text="SEIS-VAULT", font=("Segoe UI", 23, "bold")).grid(
            row=0, column=0, padx=18, pady=(26, 4), sticky="w"
        )
        ctk.CTkLabel(sidebar, text="SOC Console", text_color="#94a3b8").grid(
            row=1, column=0, padx=18, pady=(0, 28), sticky="w"
        )

        self.nav_dashboard = ctk.CTkButton(
            sidebar, text="Dashboard", height=42, anchor="w", command=lambda: self.show_page("dashboard")
        )
        self.nav_dashboard.grid(row=2, column=0, padx=14, pady=6, sticky="ew")

        self.nav_create = ctk.CTkButton(
            sidebar, text="Create Card", height=42, anchor="w", command=lambda: self.show_page("create_card")
        )
        self.nav_create.grid(row=3, column=0, padx=14, pady=6, sticky="ew")

        self.nav_terminal = ctk.CTkButton(
            sidebar, text="SEIS Terminal", height=42, anchor="w", command=lambda: self.show_page("terminal")
        )
        self.nav_terminal.grid(row=4, column=0, padx=14, pady=6, sticky="ew")

        sidebar.grid_rowconfigure(5, weight=1)
        ctk.CTkLabel(
            sidebar,
            text=f"{self.user['username']}\n{self.user['role']}",
            text_color="#94a3b8",
            justify="left",
        ).grid(row=6, column=0, padx=18, pady=22, sticky="sw")

    def build_dashboard_page(self):
        page = ctk.CTkFrame(self.content, fg_color="transparent")
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(2, weight=1)

        header = ctk.CTkFrame(page, fg_color="transparent")
        header.grid(row=0, column=0, padx=22, pady=(18, 8), sticky="ew")
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(header, text="SOC Live Dashboard", font=("Segoe UI", 28, "bold")).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            header,
            text="IoT listener: http://0.0.0.0:5000/api/event",
            text_color="#94a3b8",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        cards = ctk.CTkFrame(page, fg_color="transparent")
        cards.grid(row=1, column=0, padx=22, pady=8, sticky="ew")
        for i in range(6):
            cards.grid_columnconfigure(i, weight=1)
        for index, key in enumerate(["Authorized Today", "Denied Today", "High Alerts", "Active Desks", "CPU", "Memory"]):
            frame = ctk.CTkFrame(cards, corner_radius=8, fg_color="#111827")
            frame.grid(row=0, column=index, padx=5, sticky="ew")
            ctk.CTkLabel(frame, text=key, text_color="#94a3b8", font=("Segoe UI", 12)).pack(
                anchor="w", padx=14, pady=(12, 0)
            )
            value = ctk.CTkLabel(frame, text="0", font=("Segoe UI", 24, "bold"))
            value.pack(anchor="w", padx=14, pady=(2, 12))
            self.cards[key] = value

        body = ctk.CTkFrame(page, fg_color="transparent")
        body.grid(row=2, column=0, padx=22, pady=(8, 18), sticky="nsew")
        body.grid_columnconfigure(0, weight=3)
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        live_frame = ctk.CTkFrame(body, corner_radius=8, fg_color="#111827")
        live_frame.grid(row=0, column=0, padx=(0, 10), sticky="nsew")
        live_frame.grid_columnconfigure(0, weight=1)
        live_frame.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(live_frame, text="Live Activity", font=("Segoe UI", 18, "bold")).grid(
            row=0, column=0, padx=16, pady=14, sticky="w"
        )
        self.activity = ctk.CTkTextbox(live_frame, wrap="none", font=("Consolas", 12), fg_color="#0f172a")
        self.activity.grid(row=1, column=0, padx=14, pady=(0, 14), sticky="nsew")

        side = ctk.CTkFrame(body, fg_color="transparent")
        side.grid(row=0, column=1, sticky="nsew")
        side.grid_rowconfigure(0, weight=1)
        side.grid_rowconfigure(1, weight=1)
        side.grid_columnconfigure(0, weight=1)

        alerts = ctk.CTkFrame(side, corner_radius=8, fg_color="#111827")
        alerts.grid(row=0, column=0, pady=(0, 10), sticky="nsew")
        alerts.grid_columnconfigure(0, weight=1)
        alerts.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(alerts, text="Security Alerts", font=("Segoe UI", 18, "bold")).grid(
            row=0, column=0, padx=16, pady=14, sticky="w"
        )
        self.alerts = ctk.CTkTextbox(alerts, wrap="word", font=("Segoe UI", 12), fg_color="#0f172a")
        self.alerts.grid(row=1, column=0, padx=14, pady=(0, 14), sticky="nsew")

        sessions = ctk.CTkFrame(side, corner_radius=8, fg_color="#111827")
        sessions.grid(row=1, column=0, sticky="nsew")
        sessions.grid_columnconfigure(0, weight=1)
        sessions.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(sessions, text="Active Desk Sessions", font=("Segoe UI", 18, "bold")).grid(
            row=0, column=0, padx=16, pady=14, sticky="w"
        )
        self.sessions = ctk.CTkTextbox(sessions, wrap="word", font=("Segoe UI", 12), fg_color="#0f172a")
        self.sessions.grid(row=1, column=0, padx=14, pady=(0, 14), sticky="nsew")
        return page

    def build_create_card_page(self):
        page = ctk.CTkFrame(self.content, fg_color="transparent")
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(page, fg_color="transparent")
        header.grid(row=0, column=0, padx=22, pady=(18, 8), sticky="ew")
        ctk.CTkLabel(header, text="Create EID Card", font=("Segoe UI", 28, "bold")).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            header,
            text="Place the DESFire EV3 card on the SOC desk dock, then write/read the employee EID record.",
            text_color="#94a3b8",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        body = ctk.CTkFrame(page, fg_color="transparent")
        body.grid(row=1, column=0, padx=22, pady=(8, 18), sticky="nsew")
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        form = ctk.CTkFrame(body, corner_radius=8, fg_color="#111827")
        form.grid(row=0, column=0, padx=(0, 10), sticky="nsew")
        form.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(form, text="Employee Information", font=("Segoe UI", 18, "bold")).grid(
            row=0, column=0, columnspan=2, padx=16, pady=16, sticky="w"
        )

        fields = [
            ("Name", "Example: Ahmad"),
            ("ID", "Example: EMP003"),
            ("Department", "Example: SOC"),
            ("DeskID", "Example: DESK-01"),
            ("SOC Dock Unit", "DESK-01"),
            ("Scanned Card UID", "Tap card on dock, then press Use Latest Scan"),
        ]
        for row, (label, placeholder) in enumerate(fields, start=1):
            ctk.CTkLabel(form, text=label, text_color="#cbd5e1").grid(row=row, column=0, padx=16, pady=9, sticky="w")
            entry = ctk.CTkEntry(form, placeholder_text=placeholder, height=38)
            entry.grid(row=row, column=1, padx=(0, 16), pady=9, sticky="ew")
            self.form_entries[label] = entry

        self.form_entries["Department"].insert(0, "SOC")
        self.form_entries["SOC Dock Unit"].insert(0, "DESK-01")

        actions = ctk.CTkFrame(form, fg_color="transparent")
        actions.grid(row=7, column=0, columnspan=2, padx=16, pady=(12, 8), sticky="ew")
        actions.grid_columnconfigure((0, 1), weight=1)
        ctk.CTkButton(actions, text="Use Latest Scan", height=40, command=self.use_latest_scan).grid(
            row=0, column=0, padx=(0, 6), sticky="ew"
        )
        ctk.CTkButton(actions, text="Write EID Card", height=40, command=self.write_card).grid(
            row=0, column=1, padx=(6, 0), sticky="ew"
        )

        self.create_status = ctk.CTkLabel(form, text="", text_color="#94a3b8", wraplength=440, justify="left")
        self.create_status.grid(row=8, column=0, columnspan=2, padx=16, pady=(8, 16), sticky="w")

        read = ctk.CTkFrame(body, corner_radius=8, fg_color="#111827")
        read.grid(row=0, column=1, sticky="nsew")
        read.grid_columnconfigure(0, weight=1)
        read.grid_rowconfigure(2, weight=1)
        ctk.CTkLabel(read, text="Read EID Card", font=("Segoe UI", 18, "bold")).grid(
            row=0, column=0, padx=16, pady=16, sticky="w"
        )
        read_actions = ctk.CTkFrame(read, fg_color="transparent")
        read_actions.grid(row=1, column=0, padx=16, pady=(0, 12), sticky="ew")
        read_actions.grid_columnconfigure((0, 1), weight=1)
        ctk.CTkButton(read_actions, text="Read EID Card", height=40, command=self.read_card).grid(
            row=0, column=0, padx=(0, 6), sticky="ew"
        )
        ctk.CTkButton(
            read_actions,
            text="Erase Card",
            height=40,
            fg_color="#b91c1c",
            hover_color="#991b1b",
            command=self.erase_card,
        ).grid(row=0, column=1, padx=(6, 0), sticky="ew")
        self.read_output = ctk.CTkTextbox(read, wrap="word", font=("Consolas", 13), fg_color="#0f172a")
        self.read_output.grid(row=2, column=0, padx=16, pady=(0, 16), sticky="nsew")
        return page

    def build_terminal_page(self):
        page = ctk.CTkFrame(self.content, fg_color="transparent")
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(page, fg_color="transparent")
        header.grid(row=0, column=0, padx=22, pady=(18, 8), sticky="ew")
        ctk.CTkLabel(header, text="SEIS Terminal", font=("Segoe UI", 28, "bold")).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            header,
            text="ESP32 serial monitor and relay test console.",
            text_color="#94a3b8",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        terminal = ctk.CTkFrame(page, corner_radius=8, fg_color="#111827")
        terminal.grid(row=1, column=0, padx=22, pady=(8, 18), sticky="nsew")
        terminal.grid_columnconfigure(0, weight=1)
        terminal.grid_rowconfigure(4, weight=1)

        ctk.CTkLabel(terminal, text="ESP32 Serial Monitor", font=("Segoe UI", 18, "bold")).grid(
            row=0, column=0, padx=16, pady=16, sticky="w"
        )
        serial_controls = ctk.CTkFrame(terminal, fg_color="transparent")
        serial_controls.grid(row=1, column=0, padx=16, pady=(0, 10), sticky="ew")
        serial_controls.grid_columnconfigure(0, weight=1)
        serial_controls.grid_columnconfigure(1, weight=1)

        ports = self.available_serial_ports()
        self.serial_port = ctk.CTkOptionMenu(serial_controls, values=ports or ["COM3"])
        self.serial_port.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        self.serial_baud = ctk.CTkEntry(serial_controls, height=32)
        self.serial_baud.insert(0, "115200")
        self.serial_baud.grid(row=0, column=1, padx=6, sticky="ew")
        ctk.CTkButton(serial_controls, text="Connect", height=34, command=self.connect_serial).grid(
            row=1, column=0, padx=(0, 6), pady=(8, 0), sticky="ew"
        )
        ctk.CTkButton(serial_controls, text="Disconnect", height=34, command=self.disconnect_serial).grid(
            row=1, column=1, padx=6, pady=(8, 0), sticky="ew"
        )

        relay_test = ctk.CTkFrame(terminal, fg_color="transparent")
        relay_test.grid(row=2, column=0, padx=16, pady=(0, 10), sticky="ew")
        relay_test.grid_columnconfigure((0, 1, 2, 3), weight=1)
        for channel in range(1, 5):
            column = channel - 1
            ctk.CTkButton(
                relay_test,
                text=f"CH{channel} ON",
                height=30,
                command=lambda channel=channel: self.send_relay_command(f"RELAY {channel} ON"),
            ).grid(row=0, column=column, padx=3, pady=(0, 6), sticky="ew")
            ctk.CTkButton(
                relay_test,
                text=f"CH{channel} OFF",
                height=30,
                command=lambda channel=channel: self.send_relay_command(f"RELAY {channel} OFF"),
            ).grid(row=1, column=column, padx=3, sticky="ew")
        ctk.CTkButton(
            relay_test,
            text="ALL OFF",
            height=30,
            fg_color="#b91c1c",
            hover_color="#991b1b",
            command=lambda: self.send_relay_command("RELAY ALL OFF"),
        ).grid(row=2, column=0, columnspan=4, padx=3, pady=(6, 0), sticky="ew")

        self.serial_output = ctk.CTkTextbox(terminal, wrap="word", font=("Consolas", 12), fg_color="#020617")
        self.serial_output.grid(row=4, column=0, padx=16, pady=(0, 16), sticky="nsew")
        return page

    def show_page(self, page_name):
        self.active_page = page_name
        self.dashboard_page.grid_forget()
        self.create_card_page.grid_forget()
        self.terminal_page.grid_forget()
        self.nav_dashboard.configure(fg_color="#2563eb" if page_name == "dashboard" else "#1f2937")
        self.nav_create.configure(fg_color="#2563eb" if page_name == "create_card" else "#1f2937")
        self.nav_terminal.configure(fg_color="#2563eb" if page_name == "terminal" else "#1f2937")

        if page_name == "dashboard":
            self.dashboard_page.grid(row=0, column=0, sticky="nsew")
        elif page_name == "create_card":
            self.create_card_page.grid(row=0, column=0, sticky="nsew")
            self.use_latest_scan(show_empty=False)
        else:
            self.terminal_page.grid(row=0, column=0, sticky="nsew")

    def use_latest_scan(self, show_empty=True):
        dock_unit = self.form_entries["SOC Dock Unit"].get().strip().upper() or "DESK-01"
        scan = latest_scanned_card("desk")
        if not scan:
            if show_empty:
                self.create_status.configure(text="No card scan found. Place card on SOC desk dock first.", text_color="#f87171")
            return
        self.form_entries["Scanned Card UID"].delete(0, "end")
        self.form_entries["Scanned Card UID"].insert(0, scan["card_uid"])
        if show_empty:
            self.create_status.configure(
                text=f"Latest card detected from {scan['unit_id']} at {scan['created_at']}.",
                text_color="#93c5fd",
            )
        if scan["unit_id"] != dock_unit:
            self.create_status.configure(
                text=f"Latest card came from {scan['unit_id']}. Expected SOC dock {dock_unit}.",
                text_color="#fbbf24",
            )

    def write_card(self):
        name = self.form_entries["Name"].get()
        emp_code = self.form_entries["ID"].get()
        department = self.form_entries["Department"].get()
        desk_id = self.form_entries["DeskID"].get()
        card_uid = self.form_entries["Scanned Card UID"].get()

        if not card_uid:
            self.use_latest_scan(show_empty=False)
            card_uid = self.form_entries["Scanned Card UID"].get()

        ok, message = write_eid_card(
            emp_code,
            name,
            department,
            desk_id,
            card_uid,
            replace_existing_desk=True,
        )
        if ok:
            self.create_status.configure(
                text=f'Write EID Card success: "{name.strip()}" / "{emp_code.strip().upper()}" linked to UID {card_uid.strip().upper()}',
                text_color="#86efac",
            )
        else:
            reason = "Card type wrong" if "card" in message.lower() else message
            self.create_status.configure(text=f"Write failed because {reason}", text_color="#f87171")

    def read_card(self):
        self.use_latest_scan(show_empty=False)
        card_uid = self.form_entries["Scanned Card UID"].get().strip()
        details = eid_card_details(card_uid)
        self.read_output.configure(state="normal")
        self.read_output.delete("1.0", "end")
        if not details:
            self.read_output.insert("end", "Read failed: no EID record found for this card UID.")
        else:
            for key, value in details.items():
                self.read_output.insert("end", f"{key}: {value}\n")
        self.read_output.configure(state="disabled")

    def erase_card(self):
        self.use_latest_scan(show_empty=False)
        card_uid = self.form_entries["Scanned Card UID"].get().strip()
        details = eid_card_details(card_uid)
        employee_name = details["Name"] if details else "Card"
        ok, message = erase_eid_card(card_uid)

        self.read_output.configure(state="normal")
        self.read_output.delete("1.0", "end")
        if ok:
            self.read_output.insert("end", message)
            self.create_status.configure(text=message, text_color="#86efac")
        else:
            prompt = message if message.startswith("Erase failed") else f"{employee_name} card failed to erase"
            self.read_output.insert("end", prompt)
            self.create_status.configure(text=prompt, text_color="#f87171")
        self.read_output.configure(state="disabled")

    def available_serial_ports(self):
        if list_ports is None:
            return []
        ports = [port.device for port in list_ports.comports()]
        return ports or []

    def auto_connect_serial(self):
        if not self.serial_auto_enabled:
            return
        if self.serial_running:
            self.after(3000, self.auto_connect_serial)
            return
        if serial is None or list_ports is None:
            if not self.serial_waiting_announced:
                self.append_serial("pyserial is not installed. Run: pip install pyserial\n")
                self.serial_waiting_announced = True
            return

        ports = self.available_serial_ports()
        values = ports or [self.preferred_serial_port]
        self.serial_port.configure(values=values)
        if self.preferred_serial_port in ports:
            self.serial_port.set(self.preferred_serial_port)
            self.connect_serial(auto=True)
        elif not self.serial_waiting_announced:
            self.append_serial(f"Waiting for {self.preferred_serial_port}. Plug in ESP32 USB cable.\n")
            self.serial_waiting_announced = True
        self.after(3000, self.auto_connect_serial)

    def connect_serial(self, auto=False):
        if not auto:
            self.serial_auto_enabled = True
        if serial is None:
            self.append_serial("pyserial is not installed. Run: pip install pyserial\n")
            return False
        if self.serial_running:
            if not auto:
                self.append_serial("Serial monitor already connected.\n")
            return True
        try:
            port = self.serial_port.get().strip()
            baud = int(self.serial_baud.get().strip() or "115200")
            self.serial_connection = serial.Serial(port, baud, timeout=1)
            self.serial_running = True
            threading.Thread(target=self.read_serial_loop, daemon=True).start()
            self.serial_waiting_announced = False
            prefix = "Auto-connected" if auto else "Connected"
            self.append_serial(f"{prefix} to {port} at {baud}.\n")
            return True
        except Exception as exc:
            if auto:
                if not self.serial_waiting_announced:
                    self.append_serial(f"Waiting for {self.preferred_serial_port}: {exc}\n")
                    self.serial_waiting_announced = True
            else:
                self.append_serial(f"Serial connect failed: {exc}\n")
            return False

    def disconnect_serial(self, manual=True):
        if manual:
            self.serial_auto_enabled = False
        self.serial_running = False
        if self.serial_connection:
            try:
                self.serial_connection.close()
            except Exception:
                pass
        self.serial_connection = None
        self.append_serial("Serial monitor disconnected.\n")

    def read_serial_loop(self):
        while self.serial_running and self.serial_connection:
            try:
                raw = self.serial_connection.readline()
                if raw:
                    self.serial_queue.put(raw.decode("utf-8", errors="replace").strip())
            except Exception as exc:
                self.serial_queue.put(f"Serial read stopped: {exc}")
                self.serial_running = False
                try:
                    self.serial_connection.close()
                except Exception:
                    pass
                self.serial_connection = None

    def poll_serial_queue(self):
        while not self.serial_queue.empty():
            line = self.serial_queue.get()
            self.append_serial(line + "\n")
            self.capture_uid_from_serial(line)
        self.after(250, self.poll_serial_queue)

    def append_serial(self, text):
        if not hasattr(self, "serial_output"):
            return
        self.serial_output.configure(state="normal")
        self.serial_output.insert("end", text)
        self.serial_output.see("end")
        self.serial_output.configure(state="disabled")

    def send_relay_command(self, command):
        if not self.serial_running or not self.serial_connection:
            self.append_serial("Connect ESP32 serial before relay test.\n")
            return
        try:
            self.serial_connection.write((command + "\n").encode("ascii"))
            self.append_serial(f"> {command}\n")
        except Exception as exc:
            self.append_serial(f"Relay command failed: {exc}\n")

    def capture_uid_from_serial(self, line):
        match = re.search(r"([0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){3,9})", line)
        if not match:
            return
        uid = match.group(1).upper()
        self.form_entries["Scanned Card UID"].delete(0, "end")
        self.form_entries["Scanned Card UID"].insert(0, uid)
        self.create_status.configure(text=f"Card UID captured from serial: {uid}", text_color="#93c5fd")

    def on_close(self):
        self.disconnect_serial(manual=False)
        self.destroy()

    def refresh(self):
        if self.active_page == "dashboard":
            counts = dashboard_counts()
            activity = computer_activity()
            self.cards["Authorized Today"].configure(text=str(counts["authorized_today"]))
            self.cards["Denied Today"].configure(text=str(counts["denied_today"]))
            self.cards["High Alerts"].configure(text=str(counts["high_alerts"]))
            self.cards["Active Desks"].configure(text=str(counts["active_desks"]))
            self.cards["CPU"].configure(text=activity["cpu"])
            self.cards["Memory"].configure(text=activity["memory"])

            events = recent_events()
            self.activity.configure(state="normal")
            self.activity.delete("1.0", "end")
            for event in events:
                line = (
                    f"{event['created_at']} | {event['severity']:<6} | {event['event_type']:<12} | "
                    f"{event['unit_id']:<8} | {event['action']:<14} | {event['emp_name'] or '-':<16} | {event['message']}\n"
                )
                self.activity.insert("end", line)
            self.activity.configure(state="disabled")

            self.alerts.configure(state="normal")
            self.alerts.delete("1.0", "end")
            high_events = [event for event in events if event["severity"] in ("HIGH", "MEDIUM")][:12]
            if not high_events:
                self.alerts.insert("end", "No active alerts.")
            for event in high_events:
                self.alerts.insert("end", f"[{event['severity']}] {event['created_at']}\n{event['message']}\n\n")
            self.alerts.configure(state="disabled")

            self.sessions.configure(state="normal")
            self.sessions.delete("1.0", "end")
            sessions = active_sessions()
            if not sessions:
                self.sessions.insert("end", "No active desk sessions.")
            for session in sessions:
                self.sessions.insert(
                    "end",
                    f"{session['desk_id']} - {session['name']}\nDepartment: {session['department']}\nStarted: {session['started_at']}\n\n",
                )
            self.sessions.configure(state="disabled")

        self.after(2000, self.refresh)
