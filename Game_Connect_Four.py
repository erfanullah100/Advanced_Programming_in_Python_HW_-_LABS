import tkinter as tk
from tkinter import messagebox

ROWS, COLS = 6, 7
RED, YELLOW = "#ef4444", "#facc15"
BG = "#101827"
PANEL = "#182438"
BOARD = "#2563eb"


class ConnectFour:
    def __init__(self, root):
        self.root = root
        self.root.title("Connect Four")
        self.root.geometry("760x820")
        self.root.minsize(420, 560)
        self.root.configure(bg=BG)
        self.root.resizable(True, True)

        self.red_wins = 0
        self.yellow_wins = 0
        self.hover_col = None
        self.winning_cells = []
        self.board = [[0 for _ in range(COLS)] for _ in range(ROWS)]
        self.player = 1
        self.game_over = False

        self.build_interface()
        self.update_display()
        self.root.after(80, self.draw_board)

    def build_interface(self):
        header = tk.Frame(self.root, bg=BG)
        header.pack(fill="x", padx=16, pady=(14, 8))

        tk.Label(
            header, text="CONNECT FOUR", bg=BG, fg="white",
            font=("Segoe UI", 23, "bold")
        ).pack()
        tk.Label(
            header, text="Drop four pieces in a row to win",
            bg=BG, fg="#a9b8cc", font=("Segoe UI", 10)
        ).pack(pady=(2, 0))

        info = tk.Frame(self.root, bg=PANEL, padx=14, pady=10)
        info.pack(fill="x", padx=16, pady=(5, 8))

        self.dot = tk.Canvas(
            info, width=22, height=22, bg=PANEL, highlightthickness=0
        )
        self.dot.pack(side="left", padx=(0, 8))

        self.status = tk.Label(
            info, text="", bg=PANEL, fg="white",
            font=("Segoe UI", 11, "bold")
        )
        self.status.pack(side="left")

        self.score = tk.Label(
            info, text="", bg=PANEL, fg="#a9b8cc",
            font=("Segoe UI", 9, "bold")
        )
        self.score.pack(side="right")

        # The board canvas expands and contracts with the window.
        board_area = tk.Frame(self.root, bg=BG)
        board_area.pack(fill="both", expand=True, padx=10, pady=2)

        self.canvas = tk.Canvas(
            board_area, bg=BG, highlightthickness=0, borderwidth=0
        )
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self.on_canvas_resize)
        self.canvas.bind("<Button-1>", self.click_column)
        self.canvas.bind("<Motion>", self.show_hover)
        self.canvas.bind("<Leave>", self.clear_hover)

        controls = tk.Frame(self.root, bg=BG)
        controls.pack(fill="x", padx=16, pady=(8, 5))

        self.new_game_button = tk.Button(
            controls, text="NEW GAME", command=self.new_game,
            bg="#22c55e", fg="#07131f", activebackground="#16a34a",
            relief="flat", bd=0, font=("Segoe UI", 10, "bold"),
            padx=18, pady=10, cursor="hand2"
        )
        self.new_game_button.pack(side="left")

        tk.Button(
            controls, text="HOW TO PLAY", command=self.rules,
            bg=PANEL, fg="white", activebackground="#26364e",
            relief="flat", bd=0, font=("Segoe UI", 10, "bold"),
            padx=15, pady=10, cursor="hand2"
        ).pack(side="right")

        tk.Label(
            self.root, text="Click any column to drop your piece",
            bg=BG, fg="#a9b8cc", font=("Segoe UI", 9)
        ).pack(pady=(2, 9))

    def board_geometry(self):
        """Calculate a board size that fits completely inside the canvas."""
        width = max(self.canvas.winfo_width(), 1)
        height = max(self.canvas.winfo_height(), 1)

        margin = max(5, min(14, int(min(width, height) * 0.025)))
        cell = min(
            (width - 2 * margin) / COLS,
            (height - 2 * margin) / ROWS
        )
        cell = max(1, cell)

        board_width = COLS * cell
        board_height = ROWS * cell
        left = (width - board_width) / 2
        top = (height - board_height) / 2
        return cell, left, top, margin

    def draw_board(self):
        if not hasattr(self, "canvas"):
            return

        self.canvas.delete("all")
        cell, left, top, margin = self.board_geometry()

        # Preview piece follows the mouse column.
        if self.hover_col is not None and not self.game_over:
            x = left + self.hover_col * cell + cell / 2
            preview_radius = cell * 0.29
            preview_color = RED if self.player == 1 else YELLOW
            self.canvas.create_oval(
                x - preview_radius, top - cell * 0.43,
                x + preview_radius, top - cell * 0.43 + 2 * preview_radius,
                fill=preview_color, outline=""
            )

        self.canvas.create_rectangle(
            left, top, left + COLS * cell, top + ROWS * cell,
            fill=BOARD, outline="#60a5fa",
            width=max(1, int(cell * 0.025))
        )

        hole_padding = cell * 0.105
        for row in range(ROWS):
            for col in range(COLS):
                x1 = left + col * cell + hole_padding
                y1 = top + row * cell + hole_padding
                x2 = left + (col + 1) * cell - hole_padding
                y2 = top + (row + 1) * cell - hole_padding

                value = self.board[row][col]
                fill = RED if value == 1 else YELLOW if value == 2 else "#e5edf7"
                is_winner = (row, col) in self.winning_cells
                outline = "#ffffff" if is_winner else "#cbd5e1"
                outline_width = max(1, int(cell * (0.065 if is_winner else 0.015)))

                self.canvas.create_oval(
                    x1, y1, x2, y2, fill=fill,
                    outline=outline, width=outline_width
                )

    def on_canvas_resize(self, event=None):
        self.draw_board()

    def get_column_at(self, x, y):
        cell, left, top, margin = self.board_geometry()
        board_right = left + COLS * cell
        board_bottom = top + ROWS * cell

        if left <= x <= board_right and top <= y <= board_bottom:
            col = int((x - left) / cell)
            return min(col, COLS - 1)
        return None

    def show_hover(self, event):
        self.hover_col = self.get_column_at(event.x, event.y)
        self.draw_board()

    def clear_hover(self, event):
        self.hover_col = None
        self.draw_board()

    def click_column(self, event):
        if self.game_over:
            return
        col = self.get_column_at(event.x, event.y)
        if col is not None:
            self.drop_piece(col)

    def new_game(self):
        self.board = [[0 for _ in range(COLS)] for _ in range(ROWS)]
        self.player = 1
        self.game_over = False
        self.winning_cells = []
        self.hover_col = None
        if hasattr(self, "canvas"):
            self.update_display()
            self.draw_board()

    def update_display(self):
        color = RED if self.player == 1 else YELLOW
        name = "Red" if self.player == 1 else "Yellow"

        if hasattr(self, "dot"):
            self.dot.delete("all")
            self.dot.create_oval(2, 2, 20, 20, fill=color, outline="")
            if not self.game_over:
                self.status.config(text=f"{name}'s turn")
            self.score.config(
                text=f"RED  {self.red_wins}     YELLOW  {self.yellow_wins}"
            )

    def drop_piece(self, col):
        for row in range(ROWS - 1, -1, -1):
            if self.board[row][col] == 0:
                self.board[row][col] = self.player

                if self.has_won(row, col):
                    self.game_over = True
                    name = "Red" if self.player == 1 else "Yellow"
                    if self.player == 1:
                        self.red_wins += 1
                    else:
                        self.yellow_wins += 1
                    self.status.config(text=f"{name} wins!")
                    self.update_display()
                    self.draw_board()
                    return

                if all(self.board[0][c] != 0 for c in range(COLS)):
                    self.game_over = True
                    self.status.config(text="It's a draw!")
                    self.draw_board()
                    return

                self.player = 2 if self.player == 1 else 1
                self.update_display()
                self.draw_board()
                return

        self.status.config(text="That column is full. Choose another.")

    def has_won(self, row, col):
        directions = [(0, 1), (1, 0), (1, 1), (1, -1)]
        for dr, dc in directions:
            connected = [(row, col)]
            for sign in (1, -1):
                r, c = row + dr * sign, col + dc * sign
                while (
                    0 <= r < ROWS and 0 <= c < COLS
                    and self.board[r][c] == self.player
                ):
                    connected.append((r, c))
                    r += dr * sign
                    c += dc * sign
            if len(connected) >= 4:
                self.winning_cells = connected
                return True
        return False

    def rules(self):
        messagebox.showinfo(
            "How to Play",
            "1. Two players take turns.\n"
            "2. Click a column to drop your piece.\n"
            "3. Pieces fall to the lowest empty space.\n"
            "4. Connect four horizontally, vertically, or diagonally to win.\n"
            "5. A full board with no winner is a draw."
        )


if __name__ == "__main__":
    window = tk.Tk()
    ConnectFour(window)
    window.mainloop()
