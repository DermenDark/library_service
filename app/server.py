import os
import time
from functools import wraps

from flask import Flask, flash, redirect, render_template, request, send_from_directory, session, url_for
from psycopg import OperationalError, errors

from . import db
from .services import (
    admin_add_book,
    admin_add_copy,
    admin_delete_book,
    admin_get_book,
    admin_update_book,
    admin_audit_actions,
    admin_audit_logs,
    admin_audit_users,
    admin_books,
    admin_create_reader,
    admin_readers,
    admin_reference_data,
    authenticate,
    borrow_book,
    extend_subscription,
    get_book,
    get_reader,
    log_event,
    list_available_books,
    list_cities,
    list_genres,
    list_streets,
    my_subscriptions,
    return_book,
)

app = Flask(
    __name__,
    static_folder=os.path.join(os.path.dirname(__file__), "static"),
    static_url_path="/static",
)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-secret-change-me")


@app.get("/favicon.ico")
def favicon():
    """Serve the conventional favicon URL as well as Flask static assets."""
    return send_from_directory(app.static_folder, "favicon.ico", mimetype="image/x-icon")

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Сначала войдите в систему.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def role_required(role):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if session.get("role") != role:
                flash("Недостаточно прав.", "error")
                return redirect(url_for("index"))
            return view(*args, **kwargs)

        return wrapped
    return decorator


def public_data():
    return {
        "genres": list_genres(),
        "search": request.args.get("q", ""),
        "genre_id": request.args.get("genre", ""),
    }


@app.context_processor
def inject_session():
    return {"current_user": session}


@app.route("/")
def index():
    data = public_data()
    books = list_available_books(data["search"], data["genre_id"])
    return render_template("index.html", books=books, **data)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = authenticate(
            request.form.get("login", ""),
            request.form.get("password", ""),
            request.remote_addr,
        )
        if user:
            session.clear()
            session.update(user)
            flash("Вы вошли в систему.", "success")
            return redirect(url_for("admin_panel" if user["role"] == "admin" else "reader_panel"))
        flash("Неверный логин или пароль.", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    if session.get("user_id"):
        log_event(session["user_id"], "LOGOUT", "app_user", session["user_id"], {"login": session.get("login")}, request.remote_addr)
    session.clear()
    flash("Вы вышли из системы.", "success")
    return redirect(url_for("index"))


@app.route("/book/<int:book_id>")
@login_required
def book_detail(book_id):
    book = get_book(book_id)
    if not book:
        flash("Книга не найдена.", "error")
        return redirect(url_for("index"))
    log_event(
        session["user_id"],
        "VIEW_BOOK",
        "book",
        book_id,
        {"book_name": book["book_name"]},
        request.remote_addr,
    )
    return render_template("book_detail.html", book=book)


@app.route("/reader")
@login_required
@role_required("reader")
def reader_panel():
    return render_template("reader.html", reader=get_reader(session["reader_id"]))


@app.route("/reader/subscriptions")
@login_required
@role_required("reader")
def subscriptions():
    return render_template("subscriptions.html", subscriptions=my_subscriptions(session["reader_id"]))


@app.route("/reader/borrow/<int:book_id>", methods=["POST"])
@login_required
@role_required("reader")
def borrow(book_id):
    try:
        ok, message = borrow_book(session["reader_id"], book_id, request.form.get("days", 14), session["user_id"])
        flash(message, "success" if ok else "error")
    except (ValueError, errors.CheckViolation) as exc:
        flash(f"Не удалось выдать книгу: {exc}", "error")
    return redirect(request.referrer or url_for("index"))


@app.route("/reader/return/<int:subscription_id>", methods=["POST"])
@login_required
@role_required("reader")
def return_subscription(subscription_id):
    if return_book(session["reader_id"], subscription_id, session["user_id"]):
        flash("Книга возвращена.", "success")
    else:
        flash("Выдача не найдена или книга уже возвращена.", "error")
    return redirect(url_for("subscriptions"))


@app.route("/reader/extend/<int:subscription_id>", methods=["POST"])
@login_required
@role_required("reader")
def extend(subscription_id):
    try:
        changed = extend_subscription(session["reader_id"], subscription_id, request.form.get("days", 7), session["user_id"])
        flash("Срок продлён." if changed else "Выдача не найдена или уже закрыта.", "success" if changed else "error")
    except ValueError:
        flash("Количество дней должно быть числом.", "error")
    return redirect(url_for("subscriptions"))


@app.route("/admin")
@login_required
@role_required("admin")
def admin_panel():
    return render_template("admin.html", books=admin_books(), readers=admin_readers())


@app.route("/admin/book/add", methods=["GET", "POST"])
@login_required
@role_required("admin")
def add_book():
    if request.method == "POST":
        try:
            admin_add_book(request.form, session["user_id"])
            flash("Книга добавлена.", "success")
            return redirect(url_for("admin_panel"))
        except Exception as exc:
            flash(f"Ошибка добавления книги: {exc}", "error")
    authors, publishers, genres, books = admin_reference_data()
    return render_template("admin_book_add.html", authors=authors, publishers=publishers, genres=genres)


@app.route("/admin/book/<int:book_id>/edit", methods=["GET", "POST"])
@login_required
@role_required("admin")
def edit_book(book_id):
    book = admin_get_book(book_id)
    if not book:
        flash("Книга не найдена.", "error")
        return redirect(url_for("admin_panel"))
    if request.method == "POST":
        try:
            if admin_update_book(book_id, request.form, session["user_id"]):
                flash("Книга изменена.", "success")
                return redirect(url_for("admin_panel"))
            flash("Книга не найдена.", "error")
        except Exception as exc:
            flash(f"Ошибка изменения книги: {exc}", "error")
    authors, publishers, genres, _ = admin_reference_data()
    return render_template(
        "admin_book_edit.html",
        book=book,
        authors=authors,
        publishers=publishers,
        genres=genres,
    )


@app.route("/admin/book/<int:book_id>/delete", methods=["POST"])
@login_required
@role_required("admin")
def delete_book(book_id):
    ok, message = admin_delete_book(book_id, session["user_id"])
    flash(message, "success" if ok else "error")
    return redirect(url_for("admin_panel"))


@app.route("/admin/copy/add", methods=["GET", "POST"])
@login_required
@role_required("admin")
def add_copy():
    if request.method == "POST":
        try:
            admin_add_copy(request.form, session["user_id"])
            flash("Экземпляр добавлен.", "success")
            return redirect(url_for("admin_panel"))
        except Exception as exc:
            flash(f"Ошибка добавления экземпляра: {exc}", "error")
    _, _, _, books = admin_reference_data()
    return render_template("admin_copy_add.html", books=books)


@app.route("/admin/reader/add", methods=["GET", "POST"])
@login_required
@role_required("admin")
def add_reader():
    if request.method == "POST":
        try:
            admin_create_reader(request.form, session["user_id"])
            flash("Читатель и его учётная запись созданы.", "success")
            return redirect(url_for("admin_panel"))
        except errors.UniqueViolation:
            flash("Логин или телефон уже заняты.", "error")
        except Exception as exc:
            flash(f"Ошибка создания читателя: {exc}", "error")

    cities = list_cities()
    city_id = request.args.get("city", cities[0][0] if cities else "")
    streets = list_streets(int(city_id)) if city_id else []
    return render_template("admin_reader_add.html", cities=cities, streets=streets, selected_city=city_id)


@app.route("/admin/audit")
@login_required
@role_required("admin")
def audit():
    user_id = request.args.get("user_id", type=int)
    action = request.args.get("action", "")
    date_from = request.args.get("date_from", "")
    date_to = request.args.get("date_to", "")
    try:
        limit = int(request.args.get("limit", 200))
    except (TypeError, ValueError):
        limit = 200
    logs = admin_audit_logs(user_id, action, date_from, date_to, limit)
    users = admin_audit_users()
    actions = [row[0] for row in admin_audit_actions()]
    return render_template(
        "admin_audit.html",
        logs=logs,
        users=users,
        actions=actions,
        filters={
            "user_id": user_id or "",
            "action": action,
            "date_from": date_from,
            "date_to": date_to,
            "limit": limit,
        },
    )


@app.get("/admin/streets")
@login_required
@role_required("admin")
def streets_api():
    city_id = request.args.get("city_id", type=int)
    if not city_id:
        return {"streets": []}
    return {"streets": [{"id": sid, "name": name} for sid, name in list_streets(city_id)]}



def wait_for_db(attempts: int = 30, delay: float = 2.0) -> None:
    last_error = None
    for _ in range(attempts):
        try:
            db.seed_database()
            return
        except OperationalError as exc:
            last_error = exc
            time.sleep(delay)
    if last_error is not None:
        raise last_error


if __name__ == "__main__":
    wait_for_db()
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=False)