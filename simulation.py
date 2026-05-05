from get_cards import BaccaratDeck
from the_deal import DealCards
import pandas as pd
from data_access import *
from tkinter import filedialog
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import cpu_count


def _simulate_shoe(shoe_num):
    """Top-level function required for multiprocessing pickling."""
    from get_cards import BaccaratDeck
    from the_deal import DealCards
    c = BaccaratDeck()
    c.get_shoe(total_decks=8)
    d = DealCards(c.deck)
    df = d.deal_cards()
    df['shoe number'] = shoe_num
    return df


class BaccaratSimulation:
    """Simulates multiple shoes of Baccarat."""
    def __init__(self, progress_queue=None, completion_flag=None):
        self.results = []
        self.data_frames = None
        self.shoe_count = 0
        self.db = database()
        self.progress_queue = progress_queue
        self.completion_flag = completion_flag

    def begin_simulation(self, shoes):
        print(f'running simulation for {shoes} shoes')
        workers = max(1, cpu_count() - 1)
        batch_size = max(1, shoes // 100)  # ~100 progress updates total
        print(f'using {workers} worker processes')

        accumulated = []
        completed = 0

        with ProcessPoolExecutor(max_workers=workers) as executor:
            futures = {executor.submit(_simulate_shoe, i + 1): i for i in range(shoes)}
            for future in as_completed(futures):
                accumulated.append(future.result())
                completed += 1

                # Flush intermediate results every 5000 shoes to control memory
                if len(accumulated) >= 5000:
                    self.results.append(pd.concat(accumulated, ignore_index=True))
                    accumulated = []

                if self.progress_queue and completed % batch_size == 0:
                    self.progress_queue.put(completed / shoes * 100)

        if accumulated:
            self.results.append(pd.concat(accumulated, ignore_index=True))

        if self.progress_queue:
            self.progress_queue.put(100)

        print('simulation complete, building final dataframe')
        self.data_frames = pd.concat(self.results, ignore_index=True)

        if self.completion_flag is not None:
            self.completion_flag.set()

        return self.data_frames

    def get_csv(self):
        file_path = filedialog.asksaveasfilename(
            defaultextension='.csv',
            filetypes=[('CSV Files', '*.csv')],
            title="Save CSV File"
        )
        if file_path:
            self.data_frames.to_csv(file_path, index=False)
            print(f"Data saved to {file_path}")
        else:
            print("Save file operation cancelled.")

    def save_to_sqlite_db(self, append: bool = True):
        save_to_db(self.data_frames, self.db)
