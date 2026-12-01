
"""
DOCUMENT MANAGEMENT SYSTEM
Technology: Python + Tkinter + SQLite3
No external packages required.

Features:
- Admin and User authentication
- Secure password hashing
- Document uploads and downloads
- Document categories
- Search documents
- User permissions
- Activity logs
- Dashboard statistics
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import sqlite3
import hashlib
import hmac
from contextlib import contextmanager
import os
import shutil
import uuid
from pathlib import Path
from datetime import datetime


# =========================================================
# CONFIGURATION
# =========================================================

BASE_DIR = Path(__file__).resolve().parent
DB_NAME = BASE_DIR / "dms.db"
UPLOAD_DIR = BASE_DIR / "documents"

UPLOAD_DIR.mkdir(exist_ok=True)

ALLOWED_EXTENSIONS = {
    ".pdf", ".doc", ".docx", ".txt",
    ".xlsx", ".xls", ".ppt", ".pptx",
    ".png", ".jpg", ".jpeg"
}

MAX_FILE_SIZE = 50 * 1024 * 1024


def current_time():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def hash_password(password, salt=None):
    salt = salt or os.urandom(16)
    hashed = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt,
        200000
    )
    return salt.hex(), hashed.hex()


# =========================================================
# DATABASE
# =========================================================

class Database:

    def __init__(self):
        self.initialize()

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(DB_NAME)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self):

        with self.connect() as db:

            db.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    full_name TEXT NOT NULL,
                    salt TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT DEFAULT 'user',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS categories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    description TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT,
                    original_name TEXT NOT NULL,
                    stored_name TEXT UNIQUE NOT NULL,
                    category_id INTEGER,
                    owner_id INTEGER NOT NULL,
                    file_size INTEGER,
                    uploaded_at TEXT NOT NULL,
                    FOREIGN KEY(category_id)
                        REFERENCES categories(id)
                        ON DELETE SET NULL,
                    FOREIGN KEY(owner_id)
                        REFERENCES users(id)
                );

                CREATE TABLE IF NOT EXISTS activity_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    action TEXT NOT NULL,
                    details TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(user_id)
                        REFERENCES users(id)
                        ON DELETE SET NULL
                );

                CREATE INDEX IF NOT EXISTS idx_documents_title
                ON documents(title);
            """)

    def log(self, user_id, action, details=""):

        with self.connect() as db:
            db.execute("""
                INSERT INTO activity_logs
                (user_id, action, details, created_at)
                VALUES (?, ?, ?, ?)
            """, (user_id, action, details, current_time()))

    def create_user(self, username, full_name, password, role="user"):

        salt, hashed = hash_password(password)

        with self.connect() as db:
            db.execute("""
                INSERT INTO users
                (username, full_name, salt, password_hash, role, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                username,
                full_name,
                salt,
                hashed,
                role,
                current_time()
            ))

    def authenticate(self, username, password):

        with self.connect() as db:
            user = db.execute(
                "SELECT * FROM users WHERE username = ?",
                (username,)
            ).fetchone()

        if not user:
            return None

        salt = bytes.fromhex(user["salt"])
        _, hashed = hash_password(password, salt)

        if hmac.compare_digest(hashed, user["password_hash"]):
            return dict(user)

        return None

    def categories(self):

        with self.connect() as db:
            return db.execute(
                "SELECT * FROM categories ORDER BY name"
            ).fetchall()

    def add_category(self, name, description=""):

        with self.connect() as db:
            db.execute("""
                INSERT INTO categories
                (name, description, created_at)
                VALUES (?, ?, ?)
            """, (name, description, current_time()))

    def documents(self, user, keyword=""):

        query = """
            SELECT
                d.*,
                c.name AS category_name,
                u.username AS owner_name
            FROM documents d
            LEFT JOIN categories c
                ON d.category_id = c.id
            JOIN users u
                ON d.owner_id = u.id
            WHERE 1=1
        """

        params = []

        if user["role"] != "admin":
            query += " AND d.owner_id = ?"
            params.append(user["id"])

        if keyword.strip():
            query += """
                AND (
                    d.title LIKE ?
                    OR d.description LIKE ?
                    OR d.original_name LIKE ?
                    OR c.name LIKE ?
                )
            """

            term = f"%{keyword.strip()}%"
            params.extend([term] * 4)

        query += " ORDER BY d.uploaded_at DESC"

        with self.connect() as db:
            return db.execute(query, params).fetchall()

    def add_document(
        self, title, description, original_name,
        stored_name, category_id, owner_id, size
    ):

        with self.connect() as db:
            db.execute("""
                INSERT INTO documents
                (
                    title, description, original_name,
                    stored_name, category_id, owner_id,
                    file_size, uploaded_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                title,
                description,
                original_name,
                stored_name,
                category_id,
                owner_id,
                size,
                current_time()
            ))

    def get_document(self, document_id):

        with self.connect() as db:
            result = db.execute(
                "SELECT * FROM documents WHERE id = ?",
                (document_id,)
            ).fetchone()

        return dict(result) if result else None

    def delete_document(self, document_id):

        with self.connect() as db:
            db.execute(
                "DELETE FROM documents WHERE id = ?",
                (document_id,)
            )

    def statistics(self, user):

        with self.connect() as db:

            if user["role"] == "admin":
                documents = db.execute(
                    "SELECT COUNT(*) FROM documents"
                ).fetchone()[0]

                users = db.execute(
                    "SELECT COUNT(*) FROM users"
                ).fetchone()[0]

            else:
                documents = db.execute(
                    "SELECT COUNT(*) FROM documents WHERE owner_id = ?",
                    (user["id"],)
                ).fetchone()[0]

                users = 1

            categories = db.execute(
                "SELECT COUNT(*) FROM categories"
            ).fetchone()[0]

        return documents, categories, users


# =========================================================
# MAIN APPLICATION
# =========================================================

class DocumentManagementSystem:

    def __init__(self, root):
        self.root = root
        self.db = Database()
        self.user = None
        self.active_page = "Dashboard"

        self.root.title("Document Management System")
        self.root.geometry("1180x760")
        self.root.minsize(900, 620)
        self.root.configure(bg="#f1f5f9")

        self.configure_styles()
        self.seed_categories()
        self.show_initial_setup()

    def configure_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Treeview", background="white", foreground="#172033",
            rowheight=31, fieldbackground="white",
            font=("Segoe UI", 9)
        )
        style.configure(
            "Treeview.Heading", background="#e2e8f0",
            foreground="#172554", font=("Segoe UI", 9, "bold"),
            padding=8
        )
        style.configure("TButton", font=("Segoe UI", 9, "bold"), padding=7)
        style.configure("TEntry", padding=6)
        style.configure("TCombobox", padding=6)

    def seed_categories(self):
        if not self.db.categories():
            try:
                self.db.add_category("General", "Default document category")
            except sqlite3.IntegrityError:
                pass

    def clear_window(self):
        for widget in self.root.winfo_children():
            widget.destroy()
        self.content = None
        self.sidebar = None

    def clear_content(self):
        if self.content and self.content.winfo_exists():
            for widget in self.content.winfo_children():
                widget.destroy()

    def show_initial_setup(self):
        with self.db.connect() as db:
            count = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if count == 0:
            self.create_first_admin()
        if self.root.winfo_exists():
            self.show_login()

    def create_first_admin(self):
        messagebox.showinfo(
            "First Setup",
            "Welcome! Create the first administrator account."
        )
        full_name = simpledialog.askstring(
            "Administrator Setup", "Full name:", parent=self.root
        )
        if not full_name or not full_name.strip():
            self.root.destroy()
            return

        username = simpledialog.askstring(
            "Administrator Setup", "Username:", parent=self.root
        )
        if not username or not username.strip():
            self.root.destroy()
            return

        password = simpledialog.askstring(
            "Administrator Setup", "Password (at least 8 characters):",
            show="*", parent=self.root
        )
        if not password or len(password) < 8:
            messagebox.showerror(
                "Invalid Password", "Password must contain at least 8 characters.",
                parent=self.root
            )
            self.root.destroy()
            return

        try:
            self.db.create_user(
                username.strip(), full_name.strip(), password, "admin"
            )
            messagebox.showinfo(
                "Account Created", "Administrator account created successfully.",
                parent=self.root
            )
        except sqlite3.IntegrityError:
            messagebox.showerror(
                "Error", "That username is already in use.", parent=self.root
            )
            self.root.destroy()

    def show_login(self):
        self.user = None
        self.clear_window()
        self.root.configure(bg="#101827")

        wrapper = tk.Frame(self.root, bg="#101827")
        wrapper.pack(fill="both", expand=True)

        card = tk.Frame(wrapper, bg="white", padx=42, pady=38)
        card.place(relx=0.5, rely=0.5, anchor="center", width=430, height=430)

        tk.Label(
            card, text="DMS", bg="white", fg="#2563eb",
            font=("Segoe UI", 31, "bold")
        ).pack(pady=(12, 3))
        tk.Label(
            card, text="DOCUMENT MANAGEMENT SYSTEM", bg="white",
            fg="#64748b", font=("Segoe UI", 9, "bold")
        ).pack(pady=(0, 28))

        tk.Label(card, text="Username", bg="white", fg="#172033",
                 font=("Segoe UI", 10, "bold")).pack(anchor="w")
        username = ttk.Entry(card)
        username.pack(fill="x", pady=(6, 15), ipady=3)

        tk.Label(card, text="Password", bg="white", fg="#172033",
                 font=("Segoe UI", 10, "bold")).pack(anchor="w")
        password = ttk.Entry(card, show="*")
        password.pack(fill="x", pady=(6, 8), ipady=3)

        def login(event=None):
            account = self.db.authenticate(username.get().strip(), password.get())
            if not account:
                messagebox.showerror(
                    "Login Failed", "Incorrect username or password.",
                    parent=self.root
                )
                password.delete(0, "end")
                password.focus_set()
                return

            self.user = account
            self.db.log(account["id"], "LOGIN", "User logged in")
            self.build_shell()
            self.show_dashboard()

        ttk.Button(card, text="SIGN IN", command=login).pack(
            fill="x", pady=(20, 8), ipady=5
        )
        password.bind("<Return>", login)
        username.bind("<Return>", lambda event: password.focus_set())
        username.focus_set()

    def build_shell(self):
        self.clear_window()
        self.root.configure(bg="#f1f5f9")

        topbar = tk.Frame(self.root, bg="white", height=70)
        topbar.pack(side="top", fill="x")
        topbar.pack_propagate(False)

        tk.Label(
            topbar, text="DMS  |  Document Workspace",
            bg="white", fg="#172554",
            font=("Segoe UI", 17, "bold")
        ).pack(side="left", padx=24)

        user_text = f'{self.user["full_name"]}  •  {self.user["role"].upper()}'
        tk.Label(
            topbar, text=user_text, bg="white", fg="#64748b",
            font=("Segoe UI", 10, "bold")
        ).pack(side="right", padx=24)

        main = tk.Frame(self.root, bg="#f1f5f9")
        main.pack(fill="both", expand=True)

        self.sidebar = tk.Frame(main, bg="#172554", width=205)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        tk.Label(
            self.sidebar, text="MAIN MENU", bg="#172554", fg="#93c5fd",
            font=("Segoe UI", 9, "bold")
        ).pack(anchor="w", padx=20, pady=(25, 13))

        self.menu_buttons = {}
        menu_items = [
            ("Dashboard", self.show_dashboard),
            ("Documents", self.show_documents),
            ("Upload Document", self.upload_document),
            ("Categories", self.show_categories),
        ]
        if self.user["role"] == "admin":
            menu_items.extend([
                ("User Management", self.show_users),
                ("Activity Logs", self.show_activity),
            ])
        menu_items.extend([
            ("Change Password", self.change_password),
            ("Logout", self.logout),
        ])

        for label, command in menu_items:
            button = tk.Button(
                self.sidebar, text=label, command=command,
                bg="#172554", fg="white", activebackground="#263b70",
                activeforeground="white", relief="flat", bd=0,
                anchor="w", padx=20, pady=13,
                font=("Segoe UI", 9, "bold"), cursor="hand2"
            )
            button.pack(fill="x", padx=8, pady=2)
            self.menu_buttons[label] = button

        self.content = tk.Frame(main, bg="#f1f5f9")
        self.content.pack(side="left", fill="both", expand=True)

    def set_active_menu(self, name):
        self.active_page = name
        for label, button in self.menu_buttons.items():
            if label == name:
                button.configure(bg="#2563eb")
            else:
                button.configure(bg="#172554")

    def page_header(self, title, subtitle):
        header = tk.Frame(self.content, bg="white", padx=25, pady=17)
        header.pack(fill="x")
        tk.Label(
            header, text=title, bg="white", fg="#172554",
            font=("Segoe UI", 19, "bold")
        ).pack(side="left")
        tk.Label(
            header, text=subtitle, bg="white", fg="#64748b",
            font=("Segoe UI", 9)
        ).pack(side="right")

    def page_area(self):
        area = tk.Frame(self.content, bg="#f1f5f9", padx=22, pady=20)
        area.pack(fill="both", expand=True)
        return area

    def stat_card(self, parent, title, value, color):
        card = tk.Frame(
            parent, bg="white", padx=18, pady=18,
            highlightbackground="#e2e8f0", highlightthickness=1
        )
        card.pack(side="left", fill="both", expand=True, padx=(0, 12))
        tk.Label(
            card, text=title, bg="white", fg="#64748b",
            font=("Segoe UI", 9, "bold")
        ).pack(anchor="w")
        tk.Label(
            card, text=str(value), bg="white", fg=color,
            font=("Segoe UI", 26, "bold")
        ).pack(anchor="w", pady=(5, 0))

    @staticmethod
    def format_size(size):
        if size >= 1024 * 1024:
            return f"{size / (1024 * 1024):.1f} MB"
        if size >= 1024:
            return f"{size / 1024:.1f} KB"
        return f"{size} B"

    def create_document_table(self, parent, rows):
        columns = ("id", "title", "category", "owner", "size", "date")
        tree = ttk.Treeview(parent, columns=columns, show="headings")
        headings = {
            "id": "ID", "title": "DOCUMENT", "category": "CATEGORY",
            "owner": "OWNER", "size": "SIZE", "date": "UPLOADED"
        }
        widths = {
            "id": 45, "title": 220, "category": 130,
            "owner": 110, "size": 85, "date": 145
        }
        for col in columns:
            tree.heading(col, text=headings[col])
            tree.column(col, width=widths[col], anchor="w")
        for row in rows:
            tree.insert(
                "", "end", iid=str(row["id"]),
                values=(
                    row["id"], row["title"],
                    row["category_name"] or "Uncategorized",
                    row["owner_name"], self.format_size(row["file_size"]),
                    row["uploaded_at"]
                )
            )
        tree.pack(fill="both", expand=True)
        return tree

    def show_dashboard(self):
        if not self.user:
            return
        if not self.content or not self.content.winfo_exists():
            self.build_shell()
        self.clear_content()
        self.set_active_menu("Dashboard")
        self.page_header("Dashboard", "Overview of your document workspace")

        area = self.page_area()
        documents, categories, users = self.db.statistics(self.user)

        tk.Label(
            area, text="Workspace Overview", bg="#f1f5f9",
            fg="#172033", font=("Segoe UI", 16, "bold")
        ).pack(anchor="w", pady=(0, 15))

        cards = tk.Frame(area, bg="#f1f5f9")
        cards.pack(fill="x")
        self.stat_card(cards, "DOCUMENTS", documents, "#2563eb")
        self.stat_card(cards, "CATEGORIES", categories, "#16a34a")
        self.stat_card(cards, "USERS", users, "#d97706")

        recent = tk.Frame(area, bg="white", padx=14, pady=14)
        recent.pack(fill="both", expand=True, pady=18)
        tk.Label(
            recent, text="Recent Documents", bg="white", fg="#172554",
            font=("Segoe UI", 13, "bold")
        ).pack(anchor="w", pady=(0, 10))
        self.create_document_table(recent, self.db.documents(self.user)[:8])

    def show_documents(self):
        self.clear_content()
        self.set_active_menu("Documents")
        self.page_header("Documents", "Search, download, and manage files")
        area = self.page_area()

        search_panel = tk.Frame(area, bg="white", padx=12, pady=12)
        search_panel.pack(fill="x", pady=(0, 12))
        search = ttk.Entry(search_panel)
        search.pack(side="left", fill="x", expand=True, padx=(0, 8))

        panel = tk.Frame(area, bg="white", padx=10, pady=10)
        panel.pack(fill="both", expand=True)
        tree = self.create_document_table(panel, [])

        def refresh(event=None):
            tree.delete(*tree.get_children())
            for row in self.db.documents(self.user, search.get()):
                tree.insert(
                    "", "end", iid=str(row["id"]),
                    values=(
                        row["id"], row["title"],
                        row["category_name"] or "Uncategorized",
                        row["owner_name"], self.format_size(row["file_size"]),
                        row["uploaded_at"]
                    )
                )

        ttk.Button(search_panel, text="Search", command=refresh).pack(side="left")
        ttk.Button(
            search_panel, text="Clear",
            command=lambda: (search.delete(0, "end"), refresh())
        ).pack(side="left", padx=(7, 0))
        search.bind("<Return>", refresh)

        actions = tk.Frame(area, bg="#f1f5f9")
        actions.pack(fill="x", pady=12)

        def selected_document():
            selected = tree.selection()
            if not selected:
                messagebox.showwarning("Selection", "Select a document first.")
                return None
            return int(selected[0])

        def download():
            doc_id = selected_document()
            if doc_id is None:
                return
            document = self.db.get_document(doc_id)
            source = UPLOAD_DIR / document["stored_name"]
            if not source.is_file():
                messagebox.showerror("File Missing", "The stored document was not found.")
                return
            destination = filedialog.asksaveasfilename(
                initialfile=document["original_name"],
                title="Save Document"
            )
            if destination:
                try:
                    shutil.copy2(source, destination)
                    self.db.log(self.user["id"], "DOWNLOAD", document["title"])
                    messagebox.showinfo("Downloaded", "Document saved successfully.")
                except OSError as error:
                    messagebox.showerror("Download Error", str(error))

        def delete():
            doc_id = selected_document()
            if doc_id is None:
                return
            document = self.db.get_document(doc_id)
            if (
                self.user["role"] != "admin"
                and document["owner_id"] != self.user["id"]
            ):
                messagebox.showerror(
                    "Permission Denied",
                    "You cannot delete another user's document."
                )
                return
            if not messagebox.askyesno(
                "Confirm Delete", "Delete this document permanently?"
            ):
                return
            file_path = UPLOAD_DIR / document["stored_name"]
            try:
                self.db.delete_document(doc_id)
                if file_path.is_file():
                    file_path.unlink()
                self.db.log(self.user["id"], "DELETE", document["title"])
                refresh()
            except (OSError, sqlite3.Error) as error:
                messagebox.showerror("Delete Error", str(error))

        ttk.Button(actions, text="Download Selected", command=download).pack(side="left")
        ttk.Button(actions, text="Delete Selected", command=delete).pack(
            side="left", padx=8
        )
        ttk.Button(actions, text="Upload New", command=self.upload_document).pack(
            side="left"
        )
        refresh()

    def upload_document(self):
        if not self.user:
            return
        file_path = filedialog.askopenfilename(
            title="Choose a document",
            filetypes=[
                ("Supported documents", "*.pdf *.doc *.docx *.txt *.xlsx *.xls *.ppt *.pptx *.png *.jpg *.jpeg"),
                ("All files", "*.*")
            ]
        )
        if not file_path:
            return

        source = Path(file_path)
        try:
            if source.suffix.lower() not in ALLOWED_EXTENSIONS:
                messagebox.showerror("Unsupported File", "This file type is not supported.")
                return
            if source.stat().st_size > MAX_FILE_SIZE:
                messagebox.showerror("File Too Large", "Maximum file size is 50 MB.")
                return
        except OSError as error:
            messagebox.showerror("File Error", str(error))
            return

        dialog = tk.Toplevel(self.root)
        dialog.title("Upload Document")
        dialog.geometry("460x420")
        dialog.minsize(420, 390)
        dialog.configure(bg="white")
        dialog.transient(self.root)
        dialog.grab_set()

        tk.Label(
            dialog, text="Document Information", bg="white",
            fg="#172554", font=("Segoe UI", 17, "bold")
        ).pack(pady=(20, 8))
        tk.Label(
            dialog, text=source.name, bg="white", fg="#64748b",
            wraplength=410
        ).pack(pady=(0, 15))

        form = tk.Frame(dialog, bg="white")
        form.pack(fill="both", expand=True, padx=25)

        tk.Label(form, text="Document Title", bg="white").pack(anchor="w")
        title = ttk.Entry(form)
        title.insert(0, source.stem)
        title.pack(fill="x", pady=(5, 12))

        tk.Label(form, text="Description", bg="white").pack(anchor="w")
        description = ttk.Entry(form)
        description.pack(fill="x", pady=(5, 12))

        tk.Label(form, text="Category", bg="white").pack(anchor="w")
        categories = self.db.categories()
        category_map = {row["name"]: row["id"] for row in categories}
        category = ttk.Combobox(
            form, values=list(category_map), state="readonly"
        )
        if category_map:
            category.current(0)
        category.pack(fill="x", pady=(5, 12))

        def save_document():
            document_title = title.get().strip()
            if not document_title:
                messagebox.showwarning(
                    "Required", "Enter a document title.", parent=dialog
                )
                title.focus_set()
                return

            stored_name = uuid.uuid4().hex + source.suffix.lower()
            destination = UPLOAD_DIR / stored_name
            try:
                shutil.copy2(source, destination)
                self.db.add_document(
                    document_title, description.get().strip(), source.name,
                    stored_name, category_map.get(category.get()),
                    self.user["id"], source.stat().st_size
                )
                self.db.log(self.user["id"], "UPLOAD", document_title)
                messagebox.showinfo(
                    "Uploaded", "Document uploaded successfully.", parent=dialog
                )
                dialog.destroy()
                self.show_documents()
            except Exception as error:
                if destination.exists():
                    destination.unlink()
                messagebox.showerror("Upload Error", str(error), parent=dialog)

        ttk.Button(
            dialog, text="UPLOAD DOCUMENT", command=save_document
        ).pack(pady=15, ipadx=12, ipady=4)

    def show_categories(self):
        self.clear_content()
        self.set_active_menu("Categories")
        self.page_header("Categories", "Organize documents by category")
        area = self.page_area()
        panel = tk.Frame(area, bg="white", padx=14, pady=14)
        panel.pack(fill="both", expand=True)

        tree = ttk.Treeview(
            panel, columns=("id", "name", "description"), show="headings"
        )
        for col, label, width in [
            ("id", "ID", 60), ("name", "CATEGORY", 220),
            ("description", "DESCRIPTION", 450)
        ]:
            tree.heading(col, text=label)
            tree.column(col, width=width, anchor="w")
        tree.pack(fill="both", expand=True)

        def refresh():
            tree.delete(*tree.get_children())
            for row in self.db.categories():
                tree.insert(
                    "", "end", iid=str(row["id"]),
                    values=(row["id"], row["name"], row["description"] or "")
                )

        refresh()
        if self.user["role"] == "admin":
            def add_category():
                name = simpledialog.askstring(
                    "New Category", "Category name:", parent=self.root
                )
                if not name or not name.strip():
                    return
                description = simpledialog.askstring(
                    "Description", "Category description:",
                    parent=self.root
                ) or ""
                try:
                    self.db.add_category(name.strip(), description.strip())
                    self.db.log(self.user["id"], "CATEGORY_ADD", name.strip())
                    refresh()
                except sqlite3.IntegrityError:
                    messagebox.showerror("Error", "That category already exists.")

            ttk.Button(
                area, text="Add Category", command=add_category
            ).pack(anchor="w", pady=12)

    def show_users(self):
        if self.user["role"] != "admin":
            messagebox.showerror("Access Denied", "Administrator access required.")
            return
        self.clear_content()
        self.set_active_menu("User Management")
        self.page_header("User Management", "Create accounts and manage roles")
        area = self.page_area()
        panel = tk.Frame(area, bg="white", padx=14, pady=14)
        panel.pack(fill="both", expand=True)

        tree = ttk.Treeview(
            panel, columns=("id", "username", "full_name", "role"),
            show="headings"
        )
        for col, label in [
            ("id", "ID"), ("username", "USERNAME"),
            ("full_name", "FULL NAME"), ("role", "ROLE")
        ]:
            tree.heading(col, text=label)
            tree.column(col, width=170, anchor="w")
        tree.pack(fill="both", expand=True)

        def refresh():
            tree.delete(*tree.get_children())
            with self.db.connect() as db:
                rows = db.execute(
                    "SELECT id, username, full_name, role FROM users ORDER BY id"
                ).fetchall()
            for row in rows:
                tree.insert("", "end", iid=str(row["id"]), values=tuple(row))

        def add_user():
            username = simpledialog.askstring(
                "Create User", "Username:", parent=self.root
            )
            if not username or not username.strip():
                return
            full_name = simpledialog.askstring(
                "Create User", "Full name:", parent=self.root
            )
            if not full_name or not full_name.strip():
                return
            password = simpledialog.askstring(
                "Create User", "Password (at least 8 characters):",
                show="*", parent=self.root
            )
            if not password or len(password) < 8:
                messagebox.showerror(
                    "Invalid Password", "Password must contain at least 8 characters."
                )
                return
            try:
                self.db.create_user(
                    username.strip(), full_name.strip(), password, "user"
                )
                self.db.log(self.user["id"], "USER_CREATE", username.strip())
                refresh()
            except sqlite3.IntegrityError:
                messagebox.showerror("Error", "That username already exists.")

        def change_role():
            selected = tree.selection()
            if not selected:
                messagebox.showwarning("Selection", "Select a user first.")
                return
            user_id = int(selected[0])
            if user_id == self.user["id"]:
                messagebox.showwarning(
                    "Not Allowed", "You cannot change your own role."
                )
                return
            values = tree.item(selected[0], "values")
            new_role = "admin" if values[3] == "user" else "user"
            if messagebox.askyesno(
                "Confirm Role Change",
                f"Change {values[1]}'s role to {new_role}?"
            ):
                with self.db.connect() as db:
                    db.execute(
                        "UPDATE users SET role=? WHERE id=?",
                        (new_role, user_id)
                    )
                self.db.log(
                    self.user["id"], "ROLE_CHANGE",
                    f"{values[1]} -> {new_role}"
                )
                refresh()

        refresh()
        buttons = tk.Frame(area, bg="#f1f5f9")
        buttons.pack(fill="x", pady=12)
        ttk.Button(buttons, text="Create User", command=add_user).pack(side="left")
        ttk.Button(
            buttons, text="Change Selected Role", command=change_role
        ).pack(side="left", padx=8)

    def show_activity(self):
        if self.user["role"] != "admin":
            messagebox.showerror("Access Denied", "Administrator access required.")
            return
        self.clear_content()
        self.set_active_menu("Activity Logs")
        self.page_header("Activity Logs", "Recent actions performed in the system")
        area = self.page_area()
        panel = tk.Frame(area, bg="white", padx=14, pady=14)
        panel.pack(fill="both", expand=True)

        tree = ttk.Treeview(
            panel, columns=("user", "action", "details", "date"),
            show="headings"
        )
        for col, label, width in [
            ("user", "USER ID", 90), ("action", "ACTION", 150),
            ("details", "DETAILS", 330), ("date", "DATE", 180)
        ]:
            tree.heading(col, text=label)
            tree.column(col, width=width, anchor="w")
        tree.pack(fill="both", expand=True)

        with self.db.connect() as db:
            rows = db.execute("""
                SELECT user_id, action, details, created_at
                FROM activity_logs ORDER BY id DESC LIMIT 500
            """).fetchall()
        for row in rows:
            tree.insert("", "end", values=tuple(row))

    def change_password(self):
        if not self.user:
            return
        old_password = simpledialog.askstring(
            "Change Password", "Current password:",
            show="*", parent=self.root
        )
        if old_password is None:
            return
        if not self.db.authenticate(self.user["username"], old_password):
            messagebox.showerror("Password Error", "Current password is incorrect.")
            return
        new_password = simpledialog.askstring(
            "Change Password", "New password (at least 8 characters):",
            show="*", parent=self.root
        )
        if not new_password or len(new_password) < 8:
            messagebox.showwarning(
                "Invalid Password", "Password must contain at least 8 characters."
            )
            return
        confirm = simpledialog.askstring(
            "Change Password", "Confirm new password:",
            show="*", parent=self.root
        )
        if new_password != confirm:
            messagebox.showerror("Password Error", "Passwords do not match.")
            return
        salt, hashed = hash_password(new_password)
        with self.db.connect() as db:
            db.execute(
                "UPDATE users SET salt=?, password_hash=? WHERE id=?",
                (salt, hashed, self.user["id"])
            )
        self.db.log(self.user["id"], "PASSWORD_CHANGE", "Password changed")
        messagebox.showinfo("Success", "Your password has been changed.")

    def logout(self):
        if self.user:
            self.db.log(self.user["id"], "LOGOUT", "User logged out")
        self.show_login()


if __name__ == "__main__":
    root = tk.Tk()
    app = DocumentManagementSystem(root)
    root.mainloop()
