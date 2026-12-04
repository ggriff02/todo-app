"""
Daily To-Do — a Shiny for Python app.

Run locally:   shiny run --reload app.py
Then open the address it prints (usually http://127.0.0.1:8000).

Files:
  app.py       page layout + what happens when you click things (this file)
  ui_tasks.py  how tasks, Top 3, goals and the calendar are drawn
  logic.py     small helpers (dates, colors, progress rings)
  todo_db.py   saving and loading (SQLite on your laptop, Postgres online)
  www/         styles.css (look) and app.js (browser helpers)
"""
import hmac
import os
from datetime import date, timedelta
from pathlib import Path

from shiny import App, reactive, render, req, ui

import todo_db as db
import ui_tasks as views
from logic import HEX_RE, CATEGORY_COLORS, company_names, parse_day, project_color, week_start

APP_DIR = Path(__file__).parent
db.init_db()

# Optional passcode. Set APP_PASSWORD when the app is online so only you can see it.
PASSWORD = os.environ.get("APP_PASSWORD", "")


def token_for(pw: str) -> str:
    return hmac.new(b"daily-todo", pw.encode(), "sha256").hexdigest()


# ---------------------------------------------------------------- page layout
swatches = ui.div(
    {"class": "swatches"},
    *[ui.tags.label({"class": "swatch", "title": name},
                    ui.tags.input(type="radio", name="cat_color", value=hex_,
                                  checked="checked" if i == 0 else None),
                    ui.span(style=f"background:{hex_}"))
      for i, (hex_, name) in enumerate(CATEGORY_COLORS.items())],
)

nav = ui.tags.nav(
    {"class": "pages"},
    ui.tags.button("Today", class_="page-btn", data_page="today", onclick="todoNav('today')"),
    ui.tags.button("Calendar", class_="page-btn", data_page="calendar", onclick="todoNav('calendar')"),
)

add_card = ui.div(
    {"class": "card add-card"},
    ui.tags.input(id="new_task", type="text", placeholder="Add a task…", class_="field",
                  autocomplete="off", data_shiny_no_bind_input=""),
    ui.div(
        {"class": "add-row"},
        ui.output_ui("cat_select"),
        ui.tags.input(id="new_company", type="text", placeholder="Company (optional)",
                      class_="field company-field", list="coListMain", autocomplete="off",
                      data_shiny_no_bind_input=""),
        ui.tags.label({"class": "field due-field"}, ui.span("Due"),
                      ui.tags.input(id="new_due", type="date", data_shiny_no_bind_input="")),
        ui.tags.button("Add", class_="btn-main", onclick="todoAddTask()"),
    ),
    ui.output_ui("company_list"),
)

settings_folds = ui.div(
    {"class": "folds"},
    ui.tags.details(
        {"class": "card fold"},
        ui.tags.summary("Categories & projects"),
        ui.output_ui("cat_manager"),
        ui.div({"class": "add-cat"},
               ui.tags.input(id="new_cat_name", type="text", placeholder="New category name",
                             class_="field", maxlength="50", autocomplete="off",
                             data_shiny_no_bind_input=""),
               swatches,
               ui.tags.button("Add category", class_="btn-main", onclick="todoAddCategory()")),
        ui.p("New categories start with no projects. Add them above, once the category exists.",
             class_="hint"),
    ),
)

app_ui = ui.page_fixed(
    ui.head_content(
        ui.tags.meta(name="theme-color", content="#FDF1DB"),
        ui.tags.meta(name="apple-mobile-web-app-capable", content="yes"),
        ui.tags.meta(name="apple-mobile-web-app-title", content="To Do"),
        ui.tags.link(rel="preconnect", href="https://fonts.googleapis.com"),
        ui.tags.link(rel="stylesheet", href="https://fonts.googleapis.com/css2?"
                     "family=Kaushan+Script&family=Montserrat:wght@500;600;700&display=swap"),
        ui.tags.style((APP_DIR / "www" / "styles.css").read_text()),
    ),
    # ---- passcode screen (only shown if APP_PASSWORD is set)
    ui.div(
        {"id": "login", "class": "card"},
        ui.h2("Welcome back", class_="script"),
        ui.tags.input(id="pw", type="password", placeholder="Passcode",
                      autocomplete="current-password", class_="field", data_shiny_no_bind_input=""),
        ui.tags.button("Open", class_="btn-main", onclick="todoLogin()"),
        ui.output_ui("login_msg"),
    ),
    # ---- the app
    ui.div(
        {"id": "main"},
        ui.tags.header({"class": "topbar"},
                       ui.div({"class": "date-block"}, ui.p("Today", class_="eyebrow"),
                              ui.output_ui("today_label")),
                       nav),
        (ui.div({"class": "storage-warning", "role": "alert"},
                ui.tags.strong("Not saved to your cloud database. "),
                "No DATABASE_URL setting was found, so tasks are going into a temporary file. "
                "Online, that file is erased when the app restarts. Add DATABASE_URL in "
                "Posit's settings for this app (or .env.local on your laptop), then restart it.")
         if db.USING_LOCAL_FILE else None),
        ui.tags.section(
            {"id": "page-today", "class": "page"},
            ui.div(
                {"class": "today-grid"},
                ui.tags.aside(
                    {"class": "side"},
                    ui.div({"class": "card top3-card"}, ui.output_ui("top3")),
                    ui.div({"class": "card goals-card"}, ui.output_ui("goals")),
                ),
                ui.div(
                    {"class": "main-col"},
                    add_card,
                    ui.output_ui("cat_tabs"),
                    ui.output_ui("task_panel"),
                    ui.output_ui("done_list"),
                    settings_folds,
                ),
            ),
        ),
        ui.tags.section({"id": "page-calendar", "class": "page"},
                        ui.div({"class": "card"}, ui.output_ui("calendar"))),
    ),
    ui.tags.script((APP_DIR / "www" / "app.js").read_text()),
    title="To Do",
)


# ---------------------------------------------------------------- server
def server(input, output, session):
    authed = reactive.value(not PASSWORD)
    tick = reactive.value(0)                 # bumps after *this* device changes something
    cat_filter = reactive.value(None)        # a category id, "all", or None (= first category)
    company = reactive.value("")             # company filter inside a tab
    proj_filter = reactive.value("")         # project chip: "" (all), a project id, or "none"
    group_by = reactive.value("project")     # inside a category tab: "project" or "date"
    last_cat = reactive.value(None)
    goals_edit = reactive.value(False)
    cal_month = reactive.value(None)         # first day of the month shown in the calendar
    cal_day = reactive.value(None)           # day tapped in the calendar
    login_error = reactive.value("")

    def changed():
        tick.set(tick.get() + 1)

    # Every 3 seconds, check whether another device (phone/laptop) changed anything.
    @reactive.poll(db.get_version, 3)
    def db_version():
        return db.get_version()

    # ---------- passcode
    @reactive.effect
    async def _start():
        if not PASSWORD:
            await session.send_custom_message("auth", {})

    @reactive.effect
    @reactive.event(input.saved_token)
    async def _remembered():
        if PASSWORD and hmac.compare_digest(input.saved_token() or "", token_for(PASSWORD)):
            authed.set(True)
            await session.send_custom_message("auth", {})

    @reactive.effect
    @reactive.event(input.login)
    async def _login():
        if PASSWORD and hmac.compare_digest(str(input.login().get("pw", "")), PASSWORD):
            authed.set(True)
            login_error.set("")
            await session.send_custom_message("auth", {"token": token_for(PASSWORD)})
        else:
            login_error.set("That passcode didn't match.")

    @render.ui
    def login_msg():
        return ui.p(login_error(), class_="error") if login_error() else None

    # ---------- "today" comes from YOUR device's clock, not the server's
    @reactive.calc
    def today() -> date:
        try:
            return date.fromisoformat(input.client_date())
        except Exception:
            return date.today()

    # ---------- everything on screen comes from here
    @reactive.calc
    def data():
        req(authed())
        db_version(), tick()
        t = today()
        wk = week_start(t)
        cats = db.list_categories()
        cat_by_id = {c["id"]: c for c in cats}
        tasks = db.list_tasks()
        projects = [dict(p, color=project_color(p, cat_by_id.get(p["category_id"])))
                    for p in db.list_projects() if p["category_id"] in cat_by_id]
        return {
            "today": t,
            "cats": cats,
            "cat_by_id": cat_by_id,
            "projects": projects,
            "proj_by_id": {p["id"]: p for p in projects},
            "tasks": tasks,
            "top3": db.get_top3_ids(t.isoformat()),
            "goals": db.list_goals(wk.isoformat()),
            "last_week_goals": len(db.list_goals((wk - timedelta(days=7)).isoformat())),
            "companies": company_names(tasks),
        }

    @reactive.calc
    def current_tab():
        """The open category tab. Defaults to your first category."""
        ids = [str(c["id"]) for c in data()["cats"]]
        cur = cat_filter()
        if cur == "all" or cur in ids:
            return cur
        return ids[0] if ids else "all"

    # ---------- outputs
    @render.ui
    def today_label():
        d = today()
        return ui.h1(f"{d:%A}, {d:%B} {d.day}", class_="script")

    @render.ui
    def top3():
        return views.top3_card(data())

    @render.ui
    def goals():
        return views.goals_card(data(), goals_edit())

    @render.ui
    def cat_select():
        cats = data()["cats"]
        tab = current_tab()
        chosen = int(tab) if tab != "all" else last_cat()
        opts = [ui.tags.option(c["name"], value=str(c["id"]),
                               data_jobs="1" if c["name"].strip().lower() == "jobs" else None,
                               selected="selected" if chosen == c["id"] else None) for c in cats]
        opts.append(ui.tags.option("No category", value="",
                                   selected="selected" if chosen == "" else None))
        pf = proj_filter()
        return ui.TagList(
            ui.tags.select(*opts, id="new_cat_choice", class_="field select",
                           data_shiny_no_bind_input="", onchange="todoCategoryChanged()"),
            views.project_select(data(), pf if pf.isdigit() else None, id="new_proj_choice"),
        )

    @render.ui
    def company_list():
        return views.datalist(data()["companies"], "coListMain")

    @render.ui
    def cat_tabs():
        return views.category_tabs(data(), current_tab())

    @render.ui
    def task_panel():
        d = data()
        tab = current_tab()
        color = d["cat_by_id"].get(int(tab), {}).get("color") if tab != "all" else "#40534D"
        return ui.div({"class": "card tab-panel", "style": f"--c:{color or '#B8B2A2'}"},
                      views.task_list(d, tab, company(), proj_filter(), group_by()))

    @render.ui
    def done_list():
        return views.done_list(data())

    @render.ui
    def cat_manager():
        return views.category_manager(data())

    @render.ui
    def calendar():
        t = today()
        month = cal_month() or t.replace(day=1)
        picked = cal_day() or (t if (t.year, t.month) == (month.year, month.month) else month)
        return views.calendar_view(data(), month, picked)

    # ---------- taps and clicks sent from the browser
    @reactive.effect
    @reactive.event(input.act)
    def _act():
        if not authed():
            return
        a = input.act()
        action, raw_id = a.get("action"), a.get("id")
        t = today()
        day = t.isoformat()

        # things that only change what's shown
        if action == "filter":
            cat_filter.set(str(raw_id))
            company.set("")
            proj_filter.set("")
            return
        if action == "pfilter":
            proj_filter.set(str(a.get("value") or ""))
            return
        if action == "group":
            group_by.set("date" if a.get("value") == "date" else "project")
            return
        if action == "company":
            company.set(a.get("value") or "")
            return
        if action == "goals_edit":
            goals_edit.set(not goals_edit())
            return
        if action == "month":
            step = int(raw_id)
            if step == 0:
                cal_month.set(t.replace(day=1))
                cal_day.set(t)
                return
            m = cal_month() or t.replace(day=1)
            m = (m + timedelta(days=32)).replace(day=1) if step > 0 else (m - timedelta(days=1)).replace(day=1)
            cal_month.set(m)
            cal_day.set(None)
            return
        if action == "pickday":
            picked = parse_day(raw_id)
            if picked:
                cal_day.set(picked)
                cal_month.set(picked.replace(day=1))
            return
        if action == "edit_task":
            task = next((x for x in data()["tasks"] if x["id"] == int(raw_id)), None)
            if task:
                ui.modal_show(ui.modal(views.task_form(task, data(), data()["companies"]),
                                       title="Edit task", easy_close=True, footer=None))
            return

        # things that change saved data
        tid = int(raw_id)
        if action == "toggle":
            db.toggle_done(tid)
        elif action == "delete":
            db.delete_task(tid)
            ui.modal_remove()
        elif action == "star":
            if not db.add_top3(day, tid):
                ui.notification_show("Your Top 3 is full. Remove one first.", duration=3)
        elif action == "unstar":
            db.remove_top3(day, tid)
        elif action == "due":
            due = parse_day(a.get("value"))
            db.set_due(tid, due.isoformat() if due else None)
        elif action == "clear_done":
            db.clear_completed(db.get_top3_ids(day))
        elif action == "delcat":
            db.delete_category(tid)
            if cat_filter() == str(tid):
                cat_filter.set(None)
                proj_filter.set("")
        elif action == "cat_rename":
            db.rename_category(tid, a.get("value"))
        elif action == "cat_color":
            color = str(a.get("value") or "")
            if HEX_RE.match(color):
                db.set_category_color(tid, color.upper())
        elif action == "proj_rename":
            db.rename_project(tid, a.get("value"))
        elif action == "proj_shade":
            db.set_project_shade(tid, int(a.get("value") or 2))
        elif action == "proj_del":
            db.delete_project(tid)
            if proj_filter() == str(tid):
                proj_filter.set("")
        elif action in ("goal_plus", "goal_minus"):
            db.change_progress(tid, 1 if action == "goal_plus" else -1)
        elif action == "goal_target":
            try:
                db.set_goal_target(tid, int(a.get("value")))
            except (TypeError, ValueError):
                pass
        elif action == "goal_del":
            db.delete_goal(tid)
        elif action == "goals_copy":
            wk = week_start(t)
            if not db.list_goals(wk.isoformat()):
                db.copy_goals((wk - timedelta(days=7)).isoformat(), wk.isoformat())
        changed()

    @reactive.effect
    @reactive.event(input.add_task)
    def _add_task():
        if not authed():
            return
        a = input.add_task()
        title = (a.get("title") or "").strip()
        if not title:
            return
        cat = a.get("cat") or ""
        cat_id = int(cat) if cat.isdigit() else None
        due = parse_day(a.get("due"))
        proj = a.get("project") or ""
        db.add_task(title, cat_id, due.isoformat() if due else None, company=a.get("company"),
                    project_id=int(proj) if proj.isdigit() else None)
        last_cat.set(cat_id if cat_id is not None else "")
        changed()

    @reactive.effect
    @reactive.event(input.form)
    def _form():
        if not authed():
            return
        f = input.form()
        if f.get("_form") == "task":
            title = (f.get("title") or "").strip()
            if not title:
                ui.notification_show("The task needs a name.", duration=3)
                return
            cat = f.get("category") or ""
            due = parse_day(f.get("due"))
            proj = f.get("project") or ""
            db.update_task(int(f["_id"]), title, int(cat) if cat.isdigit() else None,
                           due.isoformat() if due else None, f.get("company"), f.get("notes"),
                           int(proj) if proj.isdigit() else None)
            ui.modal_remove()
            changed()

    @reactive.effect
    @reactive.event(input.add_goal)
    def _add_goal():
        if not authed():
            return
        a = input.add_goal()
        title = (a.get("title") or "").strip()
        if not title:
            ui.notification_show("Write the goal first.", duration=3)
            return
        try:
            target = int(a.get("target") or 1)
        except ValueError:
            target = 1
        cat = a.get("cat") or ""
        db.add_goal(week_start(today()).isoformat(), title, target,
                    int(cat) if cat.isdigit() else None)
        changed()

    @reactive.effect
    @reactive.event(input.add_project)
    def _add_project():
        if not authed():
            return
        a = input.add_project()
        name = (a.get("name") or "").strip()
        cat = str(a.get("cat") or "")
        if not name or not cat.isdigit():
            return
        if any(p["name"].lower() == name.lower() and p["category_id"] == int(cat)
               for p in data()["projects"]):
            ui.notification_show(f"You already have a {name} project there.", duration=3)
            return
        db.add_project(int(cat), name)
        changed()

    @reactive.effect
    @reactive.event(input.add_category)
    def _add_category():
        if not authed():
            return
        a = input.add_category()
        name = (a.get("name") or "").strip()
        color = a.get("color") if a.get("color") in CATEGORY_COLORS else "#96AB88"
        if not name:
            ui.notification_show("Give the category a name first.", duration=3)
            return
        if any(c["name"].lower() == name.lower() for c in db.list_categories()):
            ui.notification_show(f"You already have a {name} category.", duration=3)
            return
        db.add_category(name, color)
        changed()


app = App(app_ui, server)
