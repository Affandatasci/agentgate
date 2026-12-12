"""In-memory stand-in for the Google Sheet. Standalone: imports nothing from AgentGate,
because the worker process loads it by file path next to the bot's own config.py."""
import datetime

HEADERS = {
    "Slots": ["date", "time", "class", "spots", "booked"],
    "Bookings": ["created_at", "booking_id", "wa_id", "name", "email", "class", "date", "time", "status"],
    "Orders": ["created_at", "order_id", "wa_id", "name", "items", "total_pkr", "payment_method",
               "payment_status", "address", "status"],
}


class FakeSheet:
    def __init__(self, today, schedule, days, closed_weekdays):
        self.tabs = {k: [list(v)] for k, v in HEADERS.items()}
        for i in range(days):
            d = today + datetime.timedelta(days=i)
            if d.weekday() in closed_weekdays:
                continue
            for t, cls, spots in schedule:
                self.tabs["Slots"].append([d.isoformat(), t, cls, str(spots), "0"])

    def read(self, title):
        return [list(r) for r in self.tabs[title]]

    def set_cell(self, title, col_letter, row, value):
        col = ord(col_letter.upper()) - 65
        rows = self.tabs[title]
        while len(rows) < row:
            rows.append([])
        r = rows[row - 1]
        while len(r) <= col:
            r.append("")
        r[col] = str(value)

    def append(self, title, values):
        self.tabs[title].append([str(v) for v in values])

    def add_slot(self, date, time, cls, spots, booked=0):
        self.tabs["Slots"].append([date, time, cls, str(spots), str(booked)])

    def fill_slot(self, date, time):
        for r in self.tabs["Slots"][1:]:
            if r[0] == date and r[1] == time:
                r[4] = r[3]


def install(sheet_tools, sheet):
    """Replace only the four functions that touch Google. All business checks stay real."""
    sheet_tools._read = sheet.read
    sheet_tools._set_cell = sheet.set_cell
    sheet_tools._append = sheet.append
    sheet_tools._spreadsheet = lambda: None
