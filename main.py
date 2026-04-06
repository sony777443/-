import sqlite3
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, model_validator
import uvicorn

app = FastAPI()
templates = Jinja2Templates(directory="templates")

# --- 1. НАСТРОЙКА БАЗЫ ДАННЫХ ---
def init_db():
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    # Таблица пользователей
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password TEXT
        )
    """)
    # Таблица записей
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            doctor TEXT,
            date TEXT,
            time TEXT,
            address TEXT
        )
    """)

    # ПРОВЕРКА: если колонка address не появилась в старой базе, добавляем её
    try:
        cursor.execute("SELECT address FROM appointments LIMIT 1")
    except sqlite3.OperationalError:
        cursor.execute("ALTER TABLE appointments ADD COLUMN address TEXT")

    conn.commit()
    conn.close()

init_db()

# --- 2. МОДЕЛИ ДАННЫХ ---
class UserRegister(BaseModel):
    username: str = Field(..., min_length=3)
    password: str = Field(..., min_length=6)
    confirm_password: str

    @model_validator(mode='after')
    def check_passwords(self):
        if self.password != self.confirm_password:
            raise ValueError("Пароли не совпадают")
        return self

class UserLogin(BaseModel):
    username: str
    password: str

class Appointment(BaseModel):
    username: str
    doctor: str
    date: str
    time: str
    address: str

class UpdateUser(BaseModel):
    old_username: str
    new_username: str = Field(..., min_length=3)
    new_password: str = Field(..., min_length=6)

# --- 3. СТРАНИЦЫ (Frontend) ---
@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.get("/login-page", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})

@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    return templates.TemplateResponse("dashboard.html", {"request": request})

@app.get("/profile", response_class=HTMLResponse)
async def get_profile(request: Request):
    return templates.TemplateResponse("profile.html", {"request": request})

# --- 4. API (Backend) ---

@app.post("/api/register")
async def register(user: UserRegister):
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT INTO users (username, password) VALUES (?, ?)", (user.username, user.password))
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        raise HTTPException(status_code=400, detail="Этот логин уже занят")
    conn.close()
    return {"status": "success"}

@app.post("/api/login")
async def login(user: UserLogin):
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE username = ? AND password = ?", (user.username, user.password))
    result = cursor.fetchone()
    conn.close()
    if result:
        return {"status": "success"}
    raise HTTPException(status_code=401, detail="Неверный логин или пароль")

@app.post("/api/book")
async def book_appointment(data: Appointment):
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    cursor.execute("INSERT INTO appointments (username, doctor, date, time, address) VALUES (?, ?, ?, ?, ?)",
                   (data.username, data.doctor, data.date, data.time, data.address))
    conn.commit()
    conn.close()
    return {"status": "success"}

@app.get("/api/my-appointments/{username}")
async def get_my_appointments(username: str):
    conn = sqlite3.connect("users.db")
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM appointments WHERE username = ? ORDER BY id DESC", (username,))
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

# ИСПРАВЛЕНО: Теперь возвращает четкий JSON ответ для фронтенда
@app.post("/api/delete-appointment/{appointment_id}")
async def delete_appointment(appointment_id: int):
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    # Проверка наличия записи
    cursor.execute("SELECT id FROM appointments WHERE id = ?", (appointment_id,))
    if not cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=404, detail="Запись не найдена")

    cursor.execute("DELETE FROM appointments WHERE id = ?", (appointment_id,))
    conn.commit()
    conn.close()
    return {"status": "success", "message": "Запись успешно удалена"}

@app.post("/api/update-profile")
async def update_profile(data: UpdateUser):
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    try:
        cursor.execute(
            "UPDATE users SET username = ?, password = ? WHERE username = ?",
            (data.new_username, data.new_password, data.old_username)
        )
        cursor.execute(
            "UPDATE appointments SET username = ? WHERE username = ?",
            (data.new_username, data.old_username)
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        raise HTTPException(status_code=400, detail="Этот логин уже занят")
    finally:
        conn.close()
    return {"status": "success"}

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8003)