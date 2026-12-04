"""
Storage layer for the app.

Uses SQLAlchemy so the SAME code works with:
  - a local SQLite file (default; great for running on your laptop), or
  - a hosted Postgres database (set the DATABASE_URL environment variable),
    which is what you want once the app is online so your data survives restarts.

Dates are stored as "YYYY-MM-DD" text so they mean the same thing on every device.
"""
import os
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import (
    Boolean, Column, DateTime, Integer, MetaData, String, Table, Text, UniqueConstraint,
    create_engine, delete, func, insert, inspect, select, text, update,
)

APP_DIR = Path(__file__).parent


def _load_env_files():
    """Read settings like DATABASE_URL from .env.local / .env next to the app, if present.
    These files hold passwords, so they are listed in .gitignore and never go to GitHub.
    Settings already set elsewhere (e.g. Posit's secret variables) always win."""
    for name in (".env.local", ".env"):
        path = APP_DIR / name
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip().removeprefix("export ").strip()
            value = value.strip().strip('"').strip("'")
            os.environ.setdefault(key, value)


_load_env_files()


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        (APP_DIR / "data").mkdir(exist_ok=True)
        return f"sqlite:///{APP_DIR / 'data' / 'todo.db'}"
    # Hosted providers often hand out "postgres://..." - point it at the psycopg driver.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


engine = create_engine(_database_url(), pool_pre_ping=True, future=True)

# True when no DATABASE_URL was found and tasks go to the local file in data/.
# Online, that file is erased whenever the server restarts, so the app shows a warning.
USING_LOCAL_FILE = engine.dialect.name == "sqlite"
meta = MetaData()

# ------------------------------------------------------------------ to-do tables
categories = Table(
    "categories", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("name", String(50), nullable=False),
    Column("color", String(7), nullable=False),
)

tasks = Table(
    "tasks", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("title", String(300), nullable=False),
    Column("category_id", Integer, nullable=True),
    Column("done", Boolean, nullable=False, default=False),
    Column("created_at", DateTime, nullable=False),
    Column("completed_at", DateTime, nullable=True),
    Column("due_date", String(10), nullable=True),
    Column("company", String(120), nullable=True),      # optional, for job-search tasks
    Column("notes", Text, nullable=True),
    Column("project_id", Integer, nullable=True),
)

# Projects live inside a category (MBA -> each class; Jobs -> Applications, Networking).
# A project stores WHICH SHADE of its category's color family it uses (0 = darkest ... 5 =
# lightest, 2 = the category color itself), so recoloring a category recolors its projects.
projects = Table(
    "projects", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("category_id", Integer, nullable=False),
    Column("name", String(60), nullable=False),
    Column("shade", Integer, nullable=False, default=2),
)

# One row per (day, task). A new day simply has no rows -> nothing carries over.
top3 = Table(
    "top3", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("day", String(10), nullable=False),
    Column("task_id", Integer, nullable=False),
    Column("position", Integer, nullable=False),
    UniqueConstraint("day", "task_id"),
)

# Weekly goals: one row per goal per week ("week" = that week's Monday).
goals = Table(
    "goals", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("week", String(10), nullable=False),
    Column("title", String(120), nullable=False),
    Column("target", Integer, nullable=False, default=1),
    Column("progress", Integer, nullable=False, default=0),
    Column("category_id", Integer, nullable=True),
)

# A single counter that goes up on every change, so other open devices know to refresh.
app_meta = Table(
    "app_meta", meta,
    Column("key", String(20), primary_key=True),
    Column("value", Integer, nullable=False),
)

DEFAULT_CATEGORIES = [("MBA", "#D89684"), ("Jobs", "#597B60"), ("Personal", "#96AB88")]
DEFAULT_PROJECTS = {"jobs": ["Applications", "Networking"]}
# Order new projects take shades in, so neighbors in a family look clearly different.
SHADE_ORDER = [2, 0, 4, 1, 3, 5]


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _bump(conn):
    conn.execute(update(app_meta).where(app_meta.c.key == "version")
                 .values(value=app_meta.c.value + 1))


def _add_missing_columns():
    """Upgrade databases made by earlier versions of the app (adds columns, keeps all data)."""
    insp = inspect(engine)
    for table in meta.sorted_tables:
        existing = {c["name"] for c in insp.get_columns(table.name)}
        for col in table.columns:
            if col.name not in existing:
                col_type = col.type.compile(engine.dialect)
                with engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE {table.name} ADD COLUMN {col.name} {col_type}"))


def init_db():
    meta.create_all(engine)
    _add_missing_columns()
    with engine.begin() as conn:
        if conn.execute(select(app_meta).where(app_meta.c.key == "version")).first() is None:
            conn.execute(insert(app_meta).values(key="version", value=0))
        if conn.execute(select(func.count()).select_from(categories)).scalar() == 0:
            for name, color in DEFAULT_CATEGORIES:
                conn.execute(insert(categories).values(name=name, color=color))
        # Starter projects, added once (deleting them later won't bring them back).
        if conn.execute(select(app_meta).where(app_meta.c.key == "projects_seeded")).first() is None:
            for cat_id, cat_name in conn.execute(select(categories.c.id, categories.c.name)).all():
                for i, name in enumerate(DEFAULT_PROJECTS.get(cat_name.strip().lower(), [])):
                    conn.execute(insert(projects).values(category_id=cat_id, name=name,
                                                         shade=SHADE_ORDER[i]))
            conn.execute(insert(app_meta).values(key="projects_seeded", value=1))


def get_version() -> int:
    with engine.connect() as conn:
        return conn.execute(select(app_meta.c.value).where(app_meta.c.key == "version")).scalar() or 0


# ------------------------------------------------------------------ small generic helpers
def _rows(table, order=None, where=None):
    q = select(table)
    if where is not None:
        q = q.where(where)
    q = q.order_by(order if order is not None else table.c.id)
    with engine.connect() as conn:
        return [dict(r) for r in conn.execute(q).mappings().all()]


def _insert(table, **values) -> int:
    with engine.begin() as conn:
        new_id = conn.execute(insert(table).values(**values)).inserted_primary_key[0]
        _bump(conn)
    return new_id


def _update(table, row_id, **values):
    with engine.begin() as conn:
        conn.execute(update(table).where(table.c.id == row_id).values(**values))
        _bump(conn)


def _delete(table, row_id):
    with engine.begin() as conn:
        conn.execute(delete(table).where(table.c.id == row_id))
        _bump(conn)


def _clean(value, limit=None):
    """Trim text; empty becomes None."""
    if value is None:
        return None
    value = str(value).strip()
    if limit:
        value = value[:limit]
    return value or None


# ------------------------------------------------------------------ categories
def list_categories():
    return _rows(categories)


def add_category(name: str, color: str):
    _insert(categories, name=name.strip()[:50], color=color)


def rename_category(cat_id: int, name: str):
    name = (name or "").strip()[:50]
    if name:
        _update(categories, cat_id, name=name)


def set_category_color(cat_id: int, color: str):
    _update(categories, cat_id, color=color)


def delete_category(cat_id: int):
    """Tasks and goals in a deleted category are kept, just marked 'No category'."""
    with engine.begin() as conn:
        conn.execute(update(tasks).where(tasks.c.category_id == cat_id)
                     .values(category_id=None, project_id=None))
        conn.execute(delete(projects).where(projects.c.category_id == cat_id))
        conn.execute(update(goals).where(goals.c.category_id == cat_id).values(category_id=None))
        conn.execute(delete(categories).where(categories.c.id == cat_id))
        _bump(conn)


# ------------------------------------------------------------------ projects
def list_projects():
    return _rows(projects)


def add_project(cat_id: int, name: str):
    name = (name or "").strip()[:60]
    if not name:
        return
    with engine.begin() as conn:
        used = [r[0] for r in conn.execute(select(projects.c.shade)
                                           .where(projects.c.category_id == cat_id)).all()]
        shade = next((s for s in SHADE_ORDER if s not in used), SHADE_ORDER[len(used) % 6])
        conn.execute(insert(projects).values(category_id=cat_id, name=name, shade=shade))
        _bump(conn)


def rename_project(project_id: int, name: str):
    name = (name or "").strip()[:60]
    if name:
        _update(projects, project_id, name=name)


def set_project_shade(project_id: int, shade: int):
    _update(projects, project_id, shade=max(0, min(int(shade), 5)))


def delete_project(project_id: int):
    """Tasks in a deleted project stay in their category, just without a project."""
    with engine.begin() as conn:
        conn.execute(update(tasks).where(tasks.c.project_id == project_id).values(project_id=None))
        conn.execute(delete(projects).where(projects.c.id == project_id))
        _bump(conn)


def _project_or_none(conn, project_id, category_id):
    """Only keep a project if it really belongs to the task's category."""
    if not project_id or not category_id:
        return None
    ok = conn.execute(select(projects.c.id).where(projects.c.id == project_id,
                                                  projects.c.category_id == category_id)).first()
    return project_id if ok else None


# ------------------------------------------------------------------ tasks
def list_tasks():
    return _rows(tasks, order=tasks.c.created_at)


def add_task(title, category_id, due_date=None, company=None, notes=None, project_id=None):
    with engine.begin() as conn:
        conn.execute(insert(tasks).values(
            title=title.strip()[:300], category_id=category_id, done=False, created_at=_now(),
            due_date=due_date or None, company=_clean(company, 120), notes=_clean(notes),
            project_id=_project_or_none(conn, project_id, category_id)))
        _bump(conn)


def update_task(task_id, title, category_id, due_date, company, notes, project_id=None):
    with engine.begin() as conn:
        conn.execute(update(tasks).where(tasks.c.id == task_id).values(
            title=title.strip()[:300], category_id=category_id, due_date=due_date or None,
            company=_clean(company, 120), notes=_clean(notes),
            project_id=_project_or_none(conn, project_id, category_id)))
        _bump(conn)


def set_due(task_id: int, due_date):
    _update(tasks, task_id, due_date=due_date or None)


def toggle_done(task_id: int):
    with engine.begin() as conn:
        done = conn.execute(select(tasks.c.done).where(tasks.c.id == task_id)).scalar()
        if done is None:
            return
        conn.execute(update(tasks).where(tasks.c.id == task_id).values(
            done=not done, completed_at=None if done else _now()))
        _bump(conn)


def delete_task(task_id: int):
    with engine.begin() as conn:
        conn.execute(delete(top3).where(top3.c.task_id == task_id))
        conn.execute(delete(tasks).where(tasks.c.id == task_id))
        _bump(conn)


def clear_completed(keep_ids):
    """Delete finished tasks, except ones in today's Top 3 (so today's wins stay visible)."""
    with engine.begin() as conn:
        q = delete(tasks).where(tasks.c.done.is_(True))
        if keep_ids:
            q = q.where(tasks.c.id.not_in(list(keep_ids)))
        conn.execute(q)
        _bump(conn)


# ------------------------------------------------------------------ daily top 3
def get_top3_ids(day: str):
    with engine.connect() as conn:
        rows = conn.execute(select(top3.c.task_id).where(top3.c.day == day)
                            .order_by(top3.c.position)).all()
    return [r[0] for r in rows]


def add_top3(day: str, task_id: int) -> bool:
    with engine.begin() as conn:
        current = conn.execute(select(top3.c.task_id, top3.c.position)
                               .where(top3.c.day == day)).all()
        if len(current) >= 3 or task_id in [r[0] for r in current]:
            return False
        nxt = max([r[1] for r in current], default=0) + 1
        conn.execute(insert(top3).values(day=day, task_id=task_id, position=nxt))
        _bump(conn)
    return True


def remove_top3(day: str, task_id: int):
    with engine.begin() as conn:
        conn.execute(delete(top3).where(top3.c.day == day, top3.c.task_id == task_id))
        _bump(conn)


# ------------------------------------------------------------------ weekly goals
def list_goals(week: str):
    return _rows(goals, where=goals.c.week == week)


def add_goal(week: str, title: str, target: int, category_id):
    _insert(goals, week=week, title=title.strip()[:120], target=max(1, min(int(target), 999)),
            progress=0, category_id=category_id)


def change_progress(goal_id: int, delta: int):
    """Move a goal's count up or down, never below 0 or above its target."""
    with engine.begin() as conn:
        row = conn.execute(select(goals.c.progress, goals.c.target)
                           .where(goals.c.id == goal_id)).first()
        if row is None:
            return
        new = max(0, min(row.progress + delta, row.target))
        conn.execute(update(goals).where(goals.c.id == goal_id).values(progress=new))
        _bump(conn)


def set_goal_target(goal_id: int, target: int):
    target = max(1, min(int(target), 999))
    with engine.begin() as conn:
        row = conn.execute(select(goals.c.progress).where(goals.c.id == goal_id)).first()
        if row is None:
            return
        conn.execute(update(goals).where(goals.c.id == goal_id)
                     .values(target=target, progress=min(row.progress, target)))
        _bump(conn)


def delete_goal(goal_id: int):
    _delete(goals, goal_id)


def copy_goals(from_week: str, to_week: str) -> int:
    """Start a new week with last week's goals (counts reset to 0)."""
    old = list_goals(from_week)
    with engine.begin() as conn:
        for g in old:
            conn.execute(insert(goals).values(week=to_week, title=g["title"], target=g["target"],
                                              progress=0, category_id=g["category_id"]))
        _bump(conn)
    return len(old)
