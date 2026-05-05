import tkinter as tk
from tkinter import messagebox
from tkinter import ttk
from simulation import BaccaratSimulation
import pandas as pd
from data_access import *
import threading
import queue

class BaccaratGUI:
    MIN_ROUNDS = 1
    MAX_ROUNDS = 50_000_000  # ~667k shoes
    ROUNDS_PER_SHOE = 75

    def __init__(self, root):
        self.root = root
        root.title("Baccarat Simulation")
        root.geometry("900x700")

        # --- Top controls frame ---
        controls_frame = tk.Frame(root)
        controls_frame.pack(pady=10)

        tk.Label(controls_frame, text="Number of Rounds:").grid(row=0, column=0, padx=5)
        self.shoes_entry = tk.Entry(controls_frame, width=14)
        self.shoes_entry.grid(row=0, column=1, padx=5)
        self.shoes_entry.bind("<KeyRelease>", self._update_est_rounds)

        self.est_rounds_var = tk.StringVar(value="")
        tk.Label(controls_frame, textvariable=self.est_rounds_var, fg="gray", width=16, anchor="w").grid(row=0, column=2, padx=5)

        self.start_button = tk.Button(controls_frame, text="Start Simulation", command=self.start_simulation)
        self.start_button.grid(row=0, column=3, padx=10)

        tk.Button(controls_frame, text="Exit", command=root.destroy).grid(row=0, column=4, padx=5)

        # --- Progress bar + status ---
        self.progress_queue = queue.Queue()
        self.progress = ttk.Progressbar(root, orient="horizontal", length=600, mode="determinate")
        self.progress.pack(pady=5)

        self.status_label = tk.Label(root, text="", fg="gray")
        self.status_label.pack()

        self.simulation_complete = threading.Event()

        # --- Stats summary frame ---
        stats_frame = tk.LabelFrame(root, text="Summary", padx=10, pady=5)
        stats_frame.pack(fill="x", padx=20, pady=5)

        self.stat_vars = {}
        stat_fields = [
            ("total_rounds", "Total Rounds"),
            ("banker_wins", "Banker Wins"),
            ("player_wins", "Player Wins"),
            ("ties", "Ties"),
            ("banker_pct", "Banker %"),
            ("player_pct", "Player %"),
            ("tie_pct", "Tie %"),
            ("max_banker_streak", "Max Banker Streak"),
            ("max_player_streak", "Max Player Streak"),
            ("max_tie_streak", "Max Tie Streak"),
        ]

        for i, (key, label) in enumerate(stat_fields):
            col = i % 5
            row = i // 5
            tk.Label(stats_frame, text=label + ":", anchor="e", width=18).grid(row=row, column=col * 2, sticky="e", padx=2)
            var = tk.StringVar(value="—")
            self.stat_vars[key] = var
            tk.Label(stats_frame, textvariable=var, anchor="w", width=10, fg="#1a6b2f", font=("TkDefaultFont", 9, "bold")).grid(row=row, column=col * 2 + 1, sticky="w", padx=2)

        # --- Results table ---
        table_frame = tk.LabelFrame(root, text="Results (last 500 rounds)", padx=5, pady=5)
        table_frame.pack(fill="both", expand=True, padx=20, pady=5)

        columns = ("shoe", "round", "outcome", "player_total", "banker_total", "player_streak", "banker_streak", "tie_streak")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings", height=15)

        headers = {
            "shoe": ("Shoe", 50),
            "round": ("Round", 55),
            "outcome": ("Outcome", 100),
            "player_total": ("P Total", 65),
            "banker_total": ("B Total", 65),
            "player_streak": ("P Streak", 75),
            "banker_streak": ("B Streak", 75),
            "tie_streak": ("T Streak", 70),
        }
        for col, (heading, width) in headers.items():
            self.tree.heading(col, text=heading)
            self.tree.column(col, width=width, anchor="center")

        self.tree.tag_configure("banker", background="#e8f0fe")
        self.tree.tag_configure("player", background="#fce8e8")
        self.tree.tag_configure("tie", background="#e8fce8")

        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def _update_est_rounds(self, _event=None):
        try:
            n = int(self.shoes_entry.get())
            shoes = max(1, n // self.ROUNDS_PER_SHOE)
            self.est_rounds_var.set(f"≈{shoes:,} shoes")
        except ValueError:
            self.est_rounds_var.set("")

    def start_simulation(self):
        try:
            num_rounds = int(self.shoes_entry.get())
            if not self.MIN_ROUNDS <= num_rounds <= self.MAX_ROUNDS:
                raise ValueError(f"Please enter a number between {self.MIN_ROUNDS:,} and {self.MAX_ROUNDS:,}.")
        except ValueError as e:
            messagebox.showerror("Error", str(e))
            return

        num_shoes = max(1, num_rounds // self.ROUNDS_PER_SHOE)

        self.simulation_complete.clear()
        self.progress["value"] = 0
        self.status_label.config(text="Running simulation...", fg="blue")
        self.start_button.config(state="disabled")
        for var in self.stat_vars.values():
            var.set("—")
        self.tree.delete(*self.tree.get_children())

        sim = BaccaratSimulation(progress_queue=self.progress_queue, completion_flag=self.simulation_complete)
        threading.Thread(target=self.run_simulation, args=(sim, num_shoes), daemon=True).start()
        self.check_progress()

    def check_progress(self):
        try:
            progress = self.progress_queue.get_nowait()
            self.progress["value"] = progress
        except queue.Empty:
            pass

        if self.simulation_complete.is_set():
            self.progress["value"] = 100
        else:
            self.root.after(100, self.check_progress)

    def run_simulation(self, sim, num_shoes):
        sim.begin_simulation(shoes=num_shoes)
        sim.get_csv()
        sim.save_to_sqlite_db()
        self.root.after(0, self.display_results, sim.data_frames)

    def display_results(self, df):
        self.status_label.config(text="Simulation complete.", fg="green")
        self.start_button.config(state="normal")

        total = len(df)
        banker_wins = (df["outcome"] == "banker win").sum()
        player_wins = (df["outcome"] == "player win").sum()
        ties = (df["outcome"] == "tie").sum()

        self.stat_vars["total_rounds"].set(f"{total:,}")
        self.stat_vars["banker_wins"].set(f"{banker_wins:,}")
        self.stat_vars["player_wins"].set(f"{player_wins:,}")
        self.stat_vars["ties"].set(f"{ties:,}")
        self.stat_vars["banker_pct"].set(f"{banker_wins / total * 100:.1f}%")
        self.stat_vars["player_pct"].set(f"{player_wins / total * 100:.1f}%")
        self.stat_vars["tie_pct"].set(f"{ties / total * 100:.1f}%")
        self.stat_vars["max_banker_streak"].set(str(int(df["banker streak"].max())))
        self.stat_vars["max_player_streak"].set(str(int(df["player streak"].max())))
        self.stat_vars["max_tie_streak"].set(str(int(df["tie streak"].max())))

        display_df = df.tail(500)
        tag_map = {"banker win": "banker", "player win": "player", "tie": "tie"}
        for _, row in display_df.iterrows():
            tag = tag_map.get(row["outcome"], "")
            self.tree.insert("", "end", values=(
                int(row["shoe number"]),
                int(row["rounds"]),
                row["outcome"],
                int(row["player total"]),
                int(row["b total"]),
                int(row["player streak"]),
                int(row["banker streak"]),
                int(row["tie streak"]),
            ), tags=(tag,))

        self.tree.yview_moveto(1.0)
        messagebox.showinfo("Success", "Simulation completed and data saved.")


if __name__ == "__main__":
    root = tk.Tk()
    app = BaccaratGUI(root)
    root.mainloop()
