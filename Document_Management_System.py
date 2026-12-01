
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

        self.root.title("DMS - Document Management System")
        self.root.geometry("1150x720")
        self.root.minsize(950, 600)
        self.root.configure(bg="#f1f5f9")

        self.configure_styles()

        if not self.db.categories():
            with self.db.connect() as connection:
                count = connection.execute(
                    "SELECT COUNT(*) FROM categories"
                ).fetchone()[0]

            if count == 0:
                try:
                    self.db.add_category(
                        "General",
                        "Default document category"
                    )
                except sqlite3.IntegrityError:
                    pass

        self.show_initial_setup()

    def configure_styles(self):

        style = ttk.Style()
        style.theme_use("clam")

        style.configure(
            "Treeview",
            background="white",
            foreground="#172033",
            rowheight=32,
            font=("Segoe UI", 9)
        )

        style.configure(
            "Treeview.Heading",
            background="#e2e8f0",
            foreground="#172554",
            font=("Segoe UI", 9, "bold"),
            padding=8
        )

        style.configure(
            "TButton",
            font=("Segoe UI", 9, "bold"),
            padding=7
        )

    def clear_screen(self):

        for widget in self.root.winfo_children():
            widget.destroy()

    # =====================================================
    # INITIAL ADMINISTRATOR
    # =====================================================

    def show_initial_setup(self):

        with self.db.connect() as connection:
            count = connection.execute(
                "SELECT COUNT(*) FROM users"
            ).fetchone()[0]

        if count == 0:

            messagebox.showinfo(
                "Welcome",
                "Create your first administrator account."
            )

            self.create_first_admin()

        self.show_login()

    def create_first_admin(self):

        full_name = simpledialog.askstring(
            "Administrator",
            "Enter your full name:",
            parent=self.root
        )

        if not full_name:
            self.root.destroy()
            return

        username = simpledialog.askstring(
            "Administrator",
            "Create username:",
            parent=self.root
        )

        if not username:
            self.root.destroy()
            return

        password = simpledialog.askstring(
            "Administrator",
            "Create password (minimum 8 characters):",
            show="*",
            parent=self.root
        )

        if not password or len(password) < 8:

            messagebox.showerror(
                "Error",
                "Password must contain at least 8 characters."
            )

            self.root.destroy()
            return

        try:
            self.db.create_user(
                username,
                full_name,
                password,
                "admin"
            )

            messagebox.showinfo(
                "Success",
                "Administrator account created."
            )

        except sqlite3.IntegrityError:

            messagebox.showerror(
                "Error",
                "Username already exists."
            )

            self.root.destroy()

    # =====================================================
    # LOGIN
    # =====================================================

    def show_login(self):

        self.clear_screen()

        container = tk.Frame(
            self.root,
            bg="#ffffff",
            padx=45,
            pady=40
        )

        container.place(
            relx=0.5,
            rely=0.5,
            anchor="center",
            width=420,
            height=420
        )

        tk.Label(
            container,
            text="DMS",
            bg="white",
            fg="#2563eb",
            font=("Segoe UI", 30, "bold")
        ).pack(pady=(15, 5))

        tk.Label(
            container,
            text="DOCUMENT MANAGEMENT SYSTEM",
            bg="white",
            fg="#64748b",
            font=("Segoe UI", 9, "bold")
        ).pack(pady=(0, 25))

        tk.Label(
            container,
            text="Username",
            bg="white",
            font=("Segoe UI", 10, "bold")
        ).pack(anchor="w")

        username = ttk.Entry(container)
        username.pack(fill="x", pady=7, ipady=4)

        tk.Label(
            container,
            text="Password",
            bg="white",
            font=("Segoe UI", 10, "bold")
        ).pack(anchor="w")

        password = ttk.Entry(container, show="*")
        password.pack(fill="x", pady=7, ipady=4)

        def login(event=None):

            user = self.db.authenticate(
                username.get(),
                password.get()
            )

            if not user:

                messagebox.showerror(
                    "Login Failed",
                    "Incorrect username or password."
                )

                return

            self.user = user

            self.db.log(
                user["id"],
                "LOGIN",
                "User logged in"
            )

            self.show_dashboard()

        ttk.Button(
            container,
            text="SIGN IN",
            command=login
        ).pack(fill="x", pady=22, ipady=5)

        password.bind("<Return>", login)
        username.bind("<Return>", lambda event: password.focus_set())
        username.focus_set()

    # =====================================================
    # DASHBOARD
    # =====================================================

    def show_dashboard(self):

        self.clear_screen()

        header = tk.Frame(
            self.root,
            bg="white",
            padx=25,
            pady=18
        )

        header.pack(fill="x")

        tk.Label(
            header,
            text="Document Workspace",
            bg="white",
            fg="#172554",
            font=("Segoe UI", 20, "bold")
        ).pack(side="left")

        tk.Label(
            header,
            text=f'{self.user["full_name"]} | {self.user["role"].upper()}',
            bg="white",
            fg="#64748b",
            font=("Segoe UI", 10, "bold")
        ).pack(side="right")

        body = tk.Frame(
            self.root,
            bg="#f1f5f9",
            padx=22,
            pady=20
        )

        body.pack(fill="both", expand=True)

        sidebar = tk.Frame(
            body,
            bg="#172554",
            width=190
        )

        sidebar.pack(side="left", fill="y", padx=(0, 20))
        sidebar.pack_propagate(False)

        tk.Label(
            sidebar,
            text="MAIN MENU",
            bg="#172554",
            fg="#93c5fd",
            font=("Segoe UI", 10, "bold")
        ).pack(pady=20)

        self.nav_button(sidebar, "Dashboard", self.show_dashboard)
        self.nav_button(sidebar, "Documents", self.show_documents)
        self.nav_button(sidebar, "Upload Document", self.upload_document)
        self.nav_button(sidebar, "Categories", self.show_categories)
        self.nav_button(sidebar, "Change Password", self.change_password)

        if self.user["role"] == "admin":
            self.nav_button(sidebar, "User Management", self.show_users)
            self.nav_button(sidebar, "Activity Logs", self.show_activity)

        self.nav_button(sidebar, "Logout", self.logout)

        content = tk.Frame(body, bg="#f1f5f9")
        content.pack(side="left", fill="both", expand=True)

        documents, categories, users = self.db.statistics(
            self.user
        )

        tk.Label(
            content,
            text="Dashboard Overview",
            bg="#f1f5f9",
            fg="#172033",
            font=("Segoe UI", 17, "bold")
        ).pack(anchor="w", pady=(0, 18))

        cards = tk.Frame(content, bg="#f1f5f9")
        cards.pack(fill="x")

        self.stat_card(cards, "DOCUMENTS", documents, "#2563eb")
        self.stat_card(cards, "CATEGORIES", categories, "#16a34a")
        self.stat_card(cards, "USERS", users, "#d97706")

        recent = tk.Frame(
            content,
            bg="white",
            padx=15,
            pady=15
        )

        recent.pack(fill="both", expand=True, pady=20)

        tk.Label(
            recent,
            text="Recent Documents",
            bg="white",
            fg="#172554",
            font=("Segoe UI", 13, "bold")
        ).pack(anchor="w", pady=10)

        self.create_document_table(
            recent,
            self.db.documents(self.user)[:8]
        )

    def nav_button(self, parent, text, command):

        tk.Button(
            parent,
            text=text,
            command=command,
            bg="#172554",
            fg="white",
            activebackground="#263b70",
            activeforeground="white",
            relief="flat",
            bd=0,
            anchor="w",
            padx=18,
            pady=13,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2"
        ).pack(fill="x", padx=5, pady=2)

    def stat_card(self, parent, title, value, color):

        card = tk.Frame(
            parent,
            bg="white",
            padx=20,
            pady=20,
            highlightbackground="#e2e8f0",
            highlightthickness=1
        )

        card.pack(
            side="left",
            fill="both",
            expand=True,
            padx=(0, 12)
        )

        tk.Label(
            card,
            text=title,
            bg="white",
            fg="#64748b",
            font=("Segoe UI", 9, "bold")
        ).pack(anchor="w")

        tk.Label(
            card,
            text=str(value),
            bg="white",
            fg=color,
            font=("Segoe UI", 27, "bold")
        ).pack(anchor="w", pady=5)

    # =====================================================
    # DOCUMENT TABLE
    # =====================================================

    def create_document_table(self, parent, rows):

        columns = (
            "id",
            "title",
            "category",
            "owner",
            "size",
            "date"
        )

        tree = ttk.Treeview(
            parent,
            columns=columns,
            show="headings"
        )

        headings = {
            "id": "ID",
            "title": "DOCUMENT",
            "category": "CATEGORY",
            "owner": "OWNER",
            "size": "SIZE",
            "date": "UPLOADED"
        }

        widths = {
            "id": 45,
            "title": 220,
            "category": 120,
            "owner": 100,
            "size": 85,
            "date": 150
        }

        for column in columns:

            tree.heading(
                column,
                text=headings[column]
            )

            tree.column(
                column,
                width=widths[column],
                anchor="w"
            )

        for row in rows:

            size = self.format_size(row["file_size"])

            tree.insert(
                "",
                "end",
                iid=str(row["id"]),
                values=(
                    row["id"],
                    row["title"],
                    row["category_name"] or "Uncategorized",
                    row["owner_name"],
                    size,
                    row["uploaded_at"]
                )
            )

        tree.pack(fill="both", expand=True)

        return tree

    @staticmethod
    def format_size(size):

        if size >= 1024 * 1024:
            return f"{size / (1024 * 1024):.1f} MB"

        if size >= 1024:
            return f"{size / 1024:.1f} KB"

        return f"{size} B"

    # =====================================================
    # DOCUMENT MANAGEMENT
    # =====================================================

    def show_documents(self):

        self.clear_screen()

        self.page_header(
            "Documents",
            "Search and manage your documents"
        )

        area = tk.Frame(
            self.root,
            bg="#f1f5f9",
            padx=20,
            pady=20
        )

        area.pack(fill="both", expand=True)

        search_frame = tk.Frame(
            area,
            bg="white",
            padx=12,
            pady=12
        )

        search_frame.pack(fill="x", pady=(0, 12))

        search = ttk.Entry(search_frame, width=35)
        search.pack(side="left", padx=5, ipady=4)

        table_frame = tk.Frame(
            area,
            bg="white",
            padx=12,
            pady=12
        )

        table_frame.pack(fill="both", expand=True)

        tree = self.create_document_table(
            table_frame,
            []
        )

        def refresh():

            tree.delete(*tree.get_children())

            rows = self.db.documents(
                self.user,
                search.get()
            )

            for row in rows:

                tree.insert(
                    "",
                    "end",
                    iid=str(row["id"]),
                    values=(
                        row["id"],
                        row["title"],
                        row["category_name"] or "Uncategorized",
                        row["owner_name"],
                        self.format_size(row["file_size"]),
                        row["uploaded_at"]
                    )
                )

        ttk.Button(
            search_frame,
            text="Search",
            command=refresh
        ).pack(side="left", padx=5)

        ttk.Button(
            search_frame,
            text="Clear",
            command=lambda: (
                search.delete(0, "end"),
                refresh()
            )
        ).pack(side="left")
        search.bind("<Return>", lambda event: refresh())

        def selected_document():

            selected = tree.selection()

            if not selected:

                messagebox.showwarning(
                    "Selection",
                    "Select a document first."
                )

                return None

            return int(selected[0])

        def download():

            document_id = selected_document()

            if document_id is None:
                return

            document = self.db.get_document(document_id)

            source = UPLOAD_DIR / document["stored_name"]

            if not source.is_file():

                messagebox.showerror(
                    "Error",
                    "Document file not found."
                )

                return

            destination = filedialog.asksaveasfilename(
                initialfile=document["original_name"]
            )

            if destination:

                shutil.copy2(source, destination)

                self.db.log(
                    self.user["id"],
                    "DOWNLOAD",
                    document["title"]
                )

                messagebox.showinfo(
                    "Success",
                    "Document downloaded successfully."
                )

        def delete():

            document_id = selected_document()

            if document_id is None:
                return

            document = self.db.get_document(document_id)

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
                "Confirm",
                "Delete this document permanently?"
            ):
                return

            file_path = UPLOAD_DIR / document["stored_name"]

            self.db.delete_document(document_id)

            if file_path.is_file():
                file_path.unlink()

            self.db.log(
                self.user["id"],
                "DELETE",
                document["title"]
            )

            refresh()

        actions = tk.Frame(area, bg="#f1f5f9")
        actions.pack(fill="x", pady=12)

        ttk.Button(
            actions,
            text="Download",
            command=download
        ).pack(side="left")

        ttk.Button(
            actions,
            text="Delete",
            command=delete
        ).pack(side="left", padx=8)

        ttk.Button(
            actions,
            text="Upload New",
            command=self.upload_document
        ).pack(side="left")

        ttk.Button(
            actions,
            text="Dashboard",
            command=self.show_dashboard
        ).pack(side="right")

        refresh()

    # =====================================================
    # UPLOAD DOCUMENT
    # =====================================================

    def upload_document(self):

        file_path = filedialog.askopenfilename(
            title="Select a document"
        )

        if not file_path:
            return

        source = Path(file_path)

        if source.suffix.lower() not in ALLOWED_EXTENSIONS:

            messagebox.showerror(
                "Unsupported File",
                "This file extension is not supported."
            )

            return

        if source.stat().st_size > MAX_FILE_SIZE:

            messagebox.showerror(
                "File Too Large",
                "Maximum file size is 50 MB."
            )

            return

        dialog = tk.Toplevel(self.root)
        dialog.title("Upload Document")
        dialog.geometry("450x390")
        dialog.configure(bg="white")
        dialog.transient(self.root)
        dialog.grab_set()

        tk.Label(
            dialog,
            text="Document Information",
            bg="white",
            fg="#172554",
            font=("Segoe UI", 17, "bold")
        ).pack(pady=20)

        tk.Label(
            dialog,
            text=source.name,
            bg="white",
            fg="#64748b",
            wraplength=400
        ).pack(pady=5)

        tk.Label(
            dialog,
            text="Document Title",
            bg="white"
        ).pack(anchor="w", padx=25)

        title = ttk.Entry(dialog)
        title.insert(0, source.stem)
        title.pack(fill="x", padx=25, pady=7, ipady=4)

        tk.Label(
            dialog,
            text="Description",
            bg="white"
        ).pack(anchor="w", padx=25)

        description = ttk.Entry(dialog)
        description.pack(fill="x", padx=25, pady=7, ipady=4)

        tk.Label(
            dialog,
            text="Category",
            bg="white"
        ).pack(anchor="w", padx=25)

        categories = self.db.categories()

        category_options = {
            row["name"]: row["id"]
            for row in categories
        }

        category = ttk.Combobox(
            dialog,
            values=list(category_options.keys()),
            state="readonly"
        )

        if category_options:
            category.current(0)

        category.pack(fill="x", padx=25, pady=7)

        def save_document():

            document_title = title.get().strip()

            if not document_title:

                messagebox.showwarning(
                    "Required",
                    "Document title is required.",
                    parent=dialog
                )

                return

            stored_name = (
                uuid.uuid4().hex +
                source.suffix.lower()
            )

            destination = UPLOAD_DIR / stored_name

            try:

                shutil.copy2(source, destination)

                category_id = category_options.get(
                    category.get()
                )

                self.db.add_document(
                    document_title,
                    description.get().strip(),
                    source.name,
                    stored_name,
                    category_id,
                    self.user["id"],
                    source.stat().st_size
                )

                self.db.log(
                    self.user["id"],
                    "UPLOAD",
                    document_title
                )

                messagebox.showinfo(
                    "Success",
                    "Document uploaded successfully.",
                    parent=dialog
                )

                dialog.destroy()
                self.show_documents()

            except Exception as error:

                if destination.exists():
                    destination.unlink()

                messagebox.showerror(
                    "Upload Error",
                    str(error),
                    parent=dialog
                )

        ttk.Button(
            dialog,
            text="UPLOAD DOCUMENT",
            command=save_document
        ).pack(pady=20, ipadx=12, ipady=5)

    # =====================================================
    # CATEGORY MANAGEMENT
    # =====================================================

    def show_categories(self):

        self.clear_screen()

        self.page_header(
            "Categories",
            "Organize your documents"
        )

        area = tk.Frame(
            self.root,
            bg="#f1f5f9",
            padx=25,
            pady=20
        )

        area.pack(fill="both", expand=True)

        panel = tk.Frame(area, bg="white", padx=15, pady=15)
        panel.pack(fill="both", expand=True)

        tree = ttk.Treeview(
            panel,
            columns=("id", "name", "description"),
            show="headings"
        )

        tree.heading("id", text="ID")
        tree.heading("name", text="CATEGORY")
        tree.heading("description", text="DESCRIPTION")

        tree.column("id", width=60)
        tree.column("name", width=200)
        tree.column("description", width=400)

        tree.pack(fill="both", expand=True)

        def refresh():

            tree.delete(*tree.get_children())

            for row in self.db.categories():

                tree.insert(
                    "",
                    "end",
                    iid=str(row["id"]),
                    values=(
                        row["id"],
                        row["name"],
                        row["description"]
                    )
                )

        refresh()

        if self.user["role"] == "admin":

            def add_category():

                name = simpledialog.askstring(
                    "New Category",
                    "Category name:"
                )

                if not name or not name.strip():
                    return

                description = simpledialog.askstring(
                    "Description",
                    "Category description:"
                ) or ""

                try:

                    self.db.add_category(
                        name.strip(),
                        description
                    )

                    self.db.log(
                        self.user["id"],
                        "CATEGORY_ADD",
                        name
                    )

                    refresh()

                except sqlite3.IntegrityError:

                    messagebox.showerror(
                        "Error",
                        "Category already exists."
                    )

            ttk.Button(
                area,
                text="Add Category",
                command=add_category
            ).pack(anchor="w", pady=10)

        ttk.Button(
            area,
            text="Dashboard",
            command=self.show_dashboard
        ).pack(anchor="e", pady=10)

    # =====================================================
    # USER MANAGEMENT
    # =====================================================

    def show_users(self):

        if self.user["role"] != "admin":
            return

        self.clear_screen()

        self.page_header(
            "User Management",
            "Manage system accounts and roles"
        )

        area = tk.Frame(
            self.root,
            bg="#f1f5f9",
            padx=25,
            pady=20
        )

        area.pack(fill="both", expand=True)

        panel = tk.Frame(area, bg="white", padx=15, pady=15)
        panel.pack(fill="both", expand=True)

        tree = ttk.Treeview(
            panel,
            columns=("id", "username", "full_name", "role"),
            show="headings"
        )

        for col, label in [
            ("id", "ID"),
            ("username", "USERNAME"),
            ("full_name", "FULL NAME"),
            ("role", "ROLE")
        ]:
            tree.heading(col, text=label)
            tree.column(col, width=180)

        tree.pack(fill="both", expand=True)

        def refresh():

            tree.delete(*tree.get_children())

            with self.db.connect() as db:
                users = db.execute(
                    "SELECT id, username, full_name, role FROM users"
                ).fetchall()

            for user in users:

                tree.insert(
                    "",
                    "end",
                    iid=str(user["id"]),
                    values=tuple(user)
                )

        refresh()

        def add_user():

            username = simpledialog.askstring(
                "New User",
                "Username:"
            )

            if not username:
                return

            full_name = simpledialog.askstring(
                "New User",
                "Full name:"
            )

            if not full_name:
                return

            password = simpledialog.askstring(
                "New User",
                "Password (minimum 8 characters):",
                show="*"
            )

            if not password or len(password) < 8:

                messagebox.showerror(
                    "Error",
                    "Password must be at least 8 characters."
                )

                return

            try:

                self.db.create_user(
                    username,
                    full_name,
                    password,
                    "user"
                )

                self.db.log(
                    self.user["id"],
                    "USER_CREATE",
                    username
                )

                refresh()

            except sqlite3.IntegrityError:

                messagebox.showerror(
                    "Error",
                    "Username already exists."
                )

        def change_role():

            selected = tree.selection()

            if not selected:
                messagebox.showwarning("Warning", "Select a user.")
                return

            user_id = int(selected[0])

            if user_id == self.user["id"]:
                messagebox.showwarning(
                    "Warning",
                    "You cannot change your own role."
                )
                return

            values = tree.item(selected[0], "values")
            new_role = "admin" if values[3] == "user" else "user"

            if messagebox.askyesno(
                "Confirm",
                f"Change {values[1]}'s role to {new_role}?"
            ):

                with self.db.connect() as db:
                    db.execute(
                        "UPDATE users SET role=? WHERE id=?",
                        (new_role, user_id)
                    )

                self.db.log(
                    self.user["id"],
                    "ROLE_CHANGE",
                    f"{values[1]} -> {new_role}"
                )

                refresh()

        ttk.Button(
            area,
            text="Create User",
            command=add_user
        ).pack(side="left", pady=10)

        ttk.Button(
            area,
            text="Change Role",
            command=change_role
        ).pack(side="left", padx=10, pady=10)

        ttk.Button(
            area,
            text="Dashboard",
            command=self.show_dashboard
        ).pack(side="right", pady=10)

    # =====================================================
    # ACTIVITY LOGS
    # =====================================================

    def show_activity(self):

        if self.user["role"] != "admin":
            return

        self.clear_screen()

        self.page_header(
            "Activity Logs",
            "Track user activities"
        )

        area = tk.Frame(
            self.root,
            bg="#f1f5f9",
            padx=25,
            pady=20
        )

        area.pack(fill="both", expand=True)

        panel = tk.Frame(area, bg="white", padx=15, pady=15)
        panel.pack(fill="both", expand=True)

        tree = ttk.Treeview(
            panel,
            columns=("user", "action", "details", "date"),
            show="headings"
        )

        for col, label in [
            ("user", "USER ID"),
            ("action", "ACTION"),
            ("details", "DETAILS"),
            ("date", "DATE")
        ]:
            tree.heading(col, text=label)
            tree.column(col, width=180)

        tree.pack(fill="both", expand=True)

        with self.db.connect() as db:

            rows = db.execute("""
                SELECT user_id, action, details, created_at
                FROM activity_logs
                ORDER BY id DESC
                LIMIT 500
            """).fetchall()

        for row in rows:
            tree.insert("", "end", values=tuple(row))

        ttk.Button(
            area,
            text="Dashboard",
            command=self.show_dashboard
        ).pack(anchor="e", pady=10)

    # =====================================================
    # PASSWORD MANAGEMENT
    # =====================================================

    def change_password(self):

        old_password = simpledialog.askstring(
            "Password",
            "Enter current password:",
            show="*"
        )

        if old_password is None:
            return

        if not self.db.authenticate(
            self.user["username"],
            old_password
        ):

            messagebox.showerror(
                "Error",
                "Incorrect current password."
            )

            return

        new_password = simpledialog.askstring(
            "Password",
            "Enter new password (minimum 8 characters):",
            show="*"
        )

        if not new_password or len(new_password) < 8:
            messagebox.showwarning(
                "Password",
                "Password must be at least 8 characters."
            )
            return

        confirm = simpledialog.askstring(
            "Password",
            "Confirm new password:",
            show="*"
        )

        if new_password != confirm:

            messagebox.showerror(
                "Error",
                "Passwords do not match."
            )

            return

        salt, hashed = hash_password(new_password)

        with self.db.connect() as db:
            db.execute("""
                UPDATE users
                SET salt=?, password_hash=?
                WHERE id=?
            """, (salt, hashed, self.user["id"]))

        self.db.log(
            self.user["id"],
            "PASSWORD_CHANGE",
            "Password changed"
        )

        messagebox.showinfo(
            "Success",
            "Password updated successfully."
        )

    # =====================================================
    # GENERAL HELPERS
    # =====================================================

    def page_header(self, title, subtitle):

        header = tk.Frame(
            self.root,
            bg="white",
            padx=25,
            pady=17
        )

        header.pack(fill="x")

        tk.Label(
            header,
            text=title,
            bg="white",
            fg="#172554",
            font=("Segoe UI", 19, "bold")
        ).pack(side="left")

        tk.Label(
            header,
            text=subtitle,
            bg="white",
            fg="#64748b",
            font=("Segoe UI", 9)
        ).pack(side="right")

    def logout(self):

        if self.user:
            self.db.log(
                self.user["id"],
                "LOGOUT",
                "User logged out"
            )

        self.user = None
        self.show_login()


# =========================================================
# APPLICATION ENTRY POINT
# =========================================================

if __name__ == "__main__":

    root = tk.Tk()

    app = DocumentManagementSystem(root)

    root.mainloop()
