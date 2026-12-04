"""
Screens for your to-do list: task rows, Top 3, weekly goals, category tabs, calendar.
Each function takes the current data (`d`) and returns HTML for Shiny to show.
"""
import calendar
from datetime import timedelta

from shiny import ui

from logic import (CATEGORY_COLORS, NO_CAT_COLOR, color_family, due_label, ink, parse_day,
                   ring, text_on, week_start)


def pill(cat):
    color = cat["color"] if cat else NO_CAT_COLOR
    name = cat["name"] if cat else "No category"
    return ui.span(name, class_="pill", style=f"background:{color};color:{text_on(color)}")


def due_chip(t, today, editable):
    due = parse_day(t.get("due_date"))
    if not editable:
        if not due:
            return None
        text_, cls = due_label(due, today)
        return ui.span(text_, class_=f"due {cls}")
    text_, cls = due_label(due, today) if due else ("+ Deadline", "none")
    return ui.span(
        {"class": "due-wrap"},
        ui.tags.button(text_, class_=f"due {cls}", title="Set or change the deadline",
                       onclick="todoPickDue(this)"),
        ui.tags.input(type="date", class_="due-input", value=due.isoformat() if due else "",
                      onchange=f"todoAct('due',{t['id']},this.value)", tabindex="-1",
                      data_shiny_no_bind_input=""),
    )


def task_color(t, d):
    """A task takes its project's shade, or its category's color if it has no project."""
    proj = d["proj_by_id"].get(t.get("project_id"))
    if proj:
        return proj["color"]
    cat = d["cat_by_id"].get(t["category_id"])
    return cat["color"] if cat else NO_CAT_COLOR


def label_pill(t, d, show_cat=True):
    """'Finance' inside the MBA tab; 'MBA · Finance' everywhere else."""
    cat = d["cat_by_id"].get(t["category_id"])
    proj = d["proj_by_id"].get(t.get("project_id"))
    if not proj:
        return pill(cat)
    text_ = f"{cat['name']} · {proj['name']}" if show_cat and cat else proj["name"]
    return ui.span(text_, class_="pill",
                   style=f"background:{proj['color']};color:{text_on(proj['color'])}")


def task_row(t, d, *, in_top3_card=False, show_cat=True):
    today = d["today"]
    color = task_color(t, d)
    starred = t["id"] in d["top3"]
    full = len(d["top3"]) >= 3
    tid = t["id"]

    if in_top3_card:
        side = ui.tags.button("×", class_="icon-btn", title="Remove from today's Top 3",
                              onclick=f"todoAct('unstar',{tid})")
    else:
        star_cls = "star on" if starred else ("star full" if full else "star")
        star_title = ("Remove from Top 3" if starred else
                      "Top 3 is full" if full else "Add to today's Top 3")
        side = ui.TagList(
            ui.tags.button("★" if starred else "☆", class_=f"icon-btn {star_cls}", title=star_title,
                           onclick=f"todoAct('{'unstar' if starred else 'star'}',{tid})"),
            ui.tags.button("×", class_="icon-btn del", title="Delete task",
                           onclick=f"todoConfirm('Delete this task?','delete',{tid})"),
        )

    return ui.div(
        {"class": "task" + (" done" if t["done"] else ""),
         "style": f"--cat:{color};--edge:{ink(color)}"},
        ui.tags.button("✓", class_="check", title="Mark done / not done",
                       onclick=f"todoAct('toggle',{tid})"),
        ui.div(
            {"class": "task-body"},
            ui.tags.button(t["title"], class_="title", title="Edit task",
                           onclick=f"todoAct('edit_task',{tid})"),
            ui.span(t["notes"], class_="task-notes") if t.get("notes") and not in_top3_card else None,
            ui.div({"class": "meta"},
                   label_pill(t, d, show_cat),
                   ui.span(t["company"], class_="co") if t.get("company") else None,
                   due_chip(t, today, editable=not in_top3_card and not t["done"])),
        ),
        ui.div({"class": "task-side"}, side),
    )


# ------------------------------------------------------------------ Top 3
def top3_card(d):
    by_id = {t["id"]: t for t in d["tasks"]}
    picks = [by_id[i] for i in d["top3"] if i in by_id]
    done = sum(1 for t in picks if t["done"])
    rows = [task_row(t, d, in_top3_card=True) for t in picks]
    for n in range(len(picks), 3):
        rows.append(ui.div({"class": "slot-empty"}, ui.span(str(n + 1), class_="num"),
                           "Tap ☆ on a task to pick it"))
    if picks and done == len(picks) == 3:
        status = "All three done. Nice work."
    else:
        status = f"{done} of {len(picks)} done" if picks else "Pick up to three for today"
    return ui.TagList(
        ui.div({"class": "top3-head"}, ui.h2("Top 3"), ui.span(status, class_="status")),
        *rows,
    )


# ------------------------------------------------------------------ weekly goals
def goals_card(d, editing):
    today = d["today"]
    wk = week_start(today)
    end = wk + timedelta(days=6)
    gl = d["goals"]

    met = sum(1 for g in gl if g["progress"] >= g["target"])
    head = ui.div(
        {"class": "goals-head"},
        ui.div(ui.h2("This week's goals"),
               ui.p(f"Mon {wk:%b} {wk.day} – Sun {end:%b} {end.day}", class_="sub")),
        ui.div(
            {"class": "goals-head-right"},
            ui.span(f"{met} of {len(gl)} met", class_="status") if gl else None,
            ui.tags.button("Done" if editing else "Edit goals", class_="btn-quiet",
                           onclick="todoAct('goals_edit',0)"),
        ),
    )

    rows = []
    for g in gl:
        cat = d["cat_by_id"].get(g["category_id"])
        color = cat["color"] if cat else "#597B60"
        gid = g["id"]
        prog = g["progress"]
        if editing:
            controls = ui.div(
                {"class": "goal-controls"},
                ui.tags.label({"class": "target-edit"}, "Target",
                              ui.tags.input(type="number", min="1", max="999", value=str(g["target"]),
                                            inputmode="numeric", data_shiny_no_bind_input="",
                                            onchange=f"todoAct('goal_target',{gid},this.value)")),
                ui.tags.button("×", class_="icon-btn del", title="Delete goal",
                               onclick=f"todoConfirm('Delete this goal?','goal_del',{gid})"),
            )
        else:
            controls = ui.div(
                {"class": "goal-controls"},
                ui.tags.button("−", class_="step", title="Take one off",
                               onclick=f"todoAct('goal_minus',{gid})"),
                ui.tags.button("+", class_="step plus", title="Add one",
                               onclick=f"todoAct('goal_plus',{gid})"),
            )
        rows.append(ui.div(
            {"class": "goal" + (" met" if prog >= g["target"] else "")},
            ring(prog, g["target"], color),
            ui.div({"class": "goal-text"},
                   ui.span(str(prog), ui.tags.small(f"/{g['target']}"), class_="count"),
                   ui.span(g["title"], class_="goal-title"),
                   pill(cat) if cat else None),
            controls,
        ))

    empty = None
    if not gl and not editing:
        empty = ui.div(
            {"class": "goals-empty"},
            ui.p("No goals set for this week yet."),
            ui.div({"class": "goals-empty-actions"},
                   ui.tags.button(f"Reuse last week's goals ({d['last_week_goals']})",
                                  class_="btn-main", onclick="todoAct('goals_copy',0)")
                   if d["last_week_goals"] else None,
                   ui.tags.button("Set goals", class_="btn-quiet", onclick="todoAct('goals_edit',0)")),
        )

    add_form = None
    if editing:
        add_form = ui.div(
            {"class": "goal-add"},
            ui.tags.input(id="new_goal", type="text", class_="field", autocomplete="off",
                          placeholder="New goal, e.g. Read 2 case studies", maxlength="120",
                          data_shiny_no_bind_input=""),
            ui.div(
                {"class": "goal-add-row"},
                ui.tags.label({"class": "field target-field"}, ui.span("Target"),
                              ui.tags.input(id="new_goal_target", type="number", min="1", max="999",
                                            value="1", inputmode="numeric",
                                            data_shiny_no_bind_input="")),
                ui.tags.select(ui.tags.option("No category", value=""),
                               *[ui.tags.option(c["name"], value=str(c["id"])) for c in d["cats"]],
                               id="new_goal_cat", class_="field select", data_shiny_no_bind_input=""),
                ui.tags.button("Add goal", class_="btn-main", onclick="todoAddGoal()"),
            ),
            ui.p("Use a target of 1 for yes/no goals, like \"Submit finance project.\"",
                 class_="hint"),
        )

    return ui.TagList(head, empty, ui.div({"class": "goal-grid"}, *rows) if rows else None, add_form)


# ------------------------------------------------------------------ category tabs + list
def category_tabs(d, current):
    active = [t for t in d["tasks"] if not t["done"]]

    def tab(label, key, color, n):
        return ui.tags.button(
            ui.span(class_="dot"), ui.span(label), ui.span(str(n), class_="n"),
            class_="cat-tab" + (" active" if current == key else ""),
            style=f"--c:{color};--ct:{text_on(color)}",
            onclick=f"todoAct('filter','{key}')")

    tabs = [tab(c["name"], str(c["id"]), c["color"],
                sum(1 for t in active if t["category_id"] == c["id"])) for c in d["cats"]]
    tabs.append(tab("All", "all", "#40534D", len(active)))
    return ui.div({"class": "cat-tabs"}, *tabs)


def by_deadline(t):
    # Soonest deadline first; tasks without one after, oldest first.
    return (t["due_date"] is None, t["due_date"] or "", t["created_at"])


def time_group(t, today):
    due = parse_day(t["due_date"])
    if not due:
        return "No deadline"
    if due < today:
        return "Overdue"
    if due == today:
        return "Today"
    if due <= week_start(today) + timedelta(days=6):
        return "This week"
    return "Later"


def company_filter(d, current, chosen):
    """A company dropdown, shown only when tasks in this tab have companies."""
    pool = [t for t in d["tasks"] if not t["done"]
            and (current == "all" or str(t["category_id"]) == current)]
    names = sorted({t["company"].strip() for t in pool if t.get("company")}, key=str.lower)
    if not names:
        return None
    return ui.div(
        {"class": "co-filter"},
        ui.tags.label("Company", **{"for": "co_pick"}),
        ui.tags.select(
            ui.tags.option("All companies", value=""),
            *[ui.tags.option(n, value=n, selected="selected" if n.lower() == (chosen or "").lower()
                             else None) for n in names],
            id="co_pick", class_="field select", data_shiny_no_bind_input="",
            onchange="todoAct('company',0,this.value)"),
    )


def project_bar(d, current, chosen, group, open_tasks):
    """Project chips for the open category, plus the By project / By date switch."""
    if current == "all":
        return None
    projs = [p for p in d["projects"] if str(p["category_id"]) == current]
    if not projs:
        return None

    def chip(label, key, color, n):
        return ui.tags.button(
            ui.span(class_="dot") if color else None, ui.span(label), ui.span(str(n), class_="n"),
            class_="proj-chip" + (" active" if chosen == key else ""),
            style=f"--p:{color or '#40534D'};--pt:{text_on(color or '#40534D')}",
            onclick=f"todoAct('pfilter',0,'{key}')")

    chips = [chip("All", "", None, len(open_tasks))]
    chips += [chip(p["name"], str(p["id"]), p["color"],
                   sum(1 for t in open_tasks if t.get("project_id") == p["id"])) for p in projs]
    loose = sum(1 for t in open_tasks if not d["proj_by_id"].get(t.get("project_id")))
    if loose:
        chips.append(chip("No project", "none", NO_CAT_COLOR, loose))
    switch = None
    if not chosen:
        switch = ui.div(
            {"class": "group-switch"},
            *[ui.tags.button(label, class_="gs" + (" active" if group == key else ""),
                             onclick=f"todoAct('group',0,'{key}')")
              for key, label in (("project", "By project"), ("date", "By date"))])
    return ui.div({"class": "proj-bar"}, ui.div({"class": "proj-chips"}, *chips), switch)


def _date_groups(items, d, today):
    groups = []
    for label in ("Overdue", "Today", "This week", "Later", "No deadline"):
        rows = [t for t in items if time_group(t, today) == label]
        if rows:
            groups.append(ui.div(
                {"class": "group"},
                ui.h3(label, ui.span(str(len(rows)), class_="n"),
                      class_="time-h" + (" overdue" if label == "Overdue" else "")),
                ui.div({"class": "task-grid"}, *[task_row(t, d, show_cat=False) for t in rows]),
            ))
    return groups


def task_list(d, current, company="", project="", group="project"):
    today = d["today"]
    active = [t for t in d["tasks"] if not t["done"]]
    if current != "all":
        active = [t for t in active if str(t["category_id"]) == current]
    in_tab = list(active)
    projs = [p for p in d["projects"] if str(p["category_id"]) == current]
    if project == "none":
        active = [t for t in active if not d["proj_by_id"].get(t.get("project_id"))]
    elif project:
        active = [t for t in active if str(t.get("project_id")) == project]
    if company:
        active = [t for t in active if (t.get("company") or "").strip().lower() == company.lower()]
    active.sort(key=by_deadline)
    bar = project_bar(d, current, project, group, in_tab)
    filt = company_filter(d, current, company)
    if not active:
        name = d["cat_by_id"].get(int(current), {}).get("name", "") if current != "all" else ""
        pname = d["proj_by_id"].get(int(project), {}).get("name", "") if project.isdigit() else ""
        msg = (f"No open tasks for {company}." if company
               else f"No open {pname} tasks." if pname
               else f"No open {name} tasks. Add one above.".replace("  ", " "))
        return ui.TagList(bar, filt, ui.p(msg, class_="empty"))

    if current != "all":
        if projs and not project and group == "project":
            groups = []
            for p in projs + [None]:
                items = [t for t in active if (p and t.get("project_id") == p["id"])
                         or (p is None and not d["proj_by_id"].get(t.get("project_id")))]
                if items:
                    groups.append(ui.div(
                        {"class": "group"},
                        ui.h3(p["name"] if p else "No project", ui.span(str(len(items)), class_="n"),
                              class_="proj-h", style=f"--cat:{p['color'] if p else NO_CAT_COLOR}"),
                        ui.div({"class": "task-grid"},
                               *[task_row(t, d, show_cat=False) for t in items]),
                    ))
            return ui.TagList(bar, filt, *groups)
        return ui.TagList(bar, filt, *_date_groups(active, d, today))

    groups = []
    for c in d["cats"] + [None]:
        items = [t for t in active if (c and t["category_id"] == c["id"])
                 or (c is None and t["category_id"] not in d["cat_by_id"])]
        if items:
            groups.append(ui.div(
                {"class": "group"},
                ui.h3(c["name"] if c else "No category",
                      style=f"--cat:{c['color'] if c else NO_CAT_COLOR}"),
                ui.div({"class": "task-grid"}, *[task_row(t, d, show_cat=False) for t in items]),
            ))
    return ui.TagList(filt, *groups)


def done_list(d):
    done = sorted([t for t in d["tasks"] if t["done"]],
                  key=lambda t: t["completed_at"] or t["created_at"], reverse=True)
    if not done:
        return None
    return ui.tags.details(
        {"class": "card fold"},
        ui.tags.summary(f"Completed ({len(done)})"),
        ui.div({"class": "task-grid"}, *[task_row(t, d) for t in done[:40]]),
        ui.tags.button("Clear completed", class_="btn-quiet",
                       onclick="todoConfirm('Delete all completed tasks?','clear_done',0)"),
    )


def category_manager(d):
    """Rename and recolor categories; add, rename, reshade and delete their projects."""
    blocks = []
    for c in d["cats"]:
        cid = c["id"]
        family = color_family(c["color"])
        palette = ui.div(
            {"class": "mini-swatches"},
            *[ui.tags.button(class_="mini" + (" on" if hex_.upper() == c["color"].upper() else ""),
                             style=f"background:{hex_}", title=name,
                             onclick=f"todoAct('cat_color',{cid},'{hex_}')")
              for hex_, name in CATEGORY_COLORS.items()],
            ui.tags.label(
                {"class": "mini custom", "title": "Pick any color"},
                "+",
                ui.tags.input(type="color", value=c["color"], data_shiny_no_bind_input="",
                              onchange=f"todoAct('cat_color',{cid},this.value)"),
            ),
        )
        proj_rows = []
        for p in [p for p in d["projects"] if p["category_id"] == cid]:
            proj_rows.append(ui.div(
                {"class": "proj-row"},
                ui.div({"class": "shades"},
                       *[ui.tags.button(class_="shade" + (" on" if i == p["shade"] else ""),
                                        style=f"background:{hex_}", title=f"Shade {i + 1}",
                                        onclick=f"todoAct('proj_shade',{p['id']},{i})")
                         for i, hex_ in enumerate(family)]),
                ui.tags.input(value=p["name"], class_="name-edit", maxlength="60",
                              data_shiny_no_bind_input="", aria_label="Project name",
                              onchange=f"todoAct('proj_rename',{p['id']},this.value)"),
                ui.tags.button("×", class_="icon-btn del", title="Delete project",
                               onclick=f"todoConfirm('Delete the {p['name']} project? Its tasks "
                                       f"stay in {c['name']}.','proj_del',{p['id']})"),
            ))
        blocks.append(ui.div(
            {"class": "cat-block", "style": f"--c:{c['color']}"},
            ui.div(
                {"class": "cat-block-head"},
                ui.span(class_="cat-dot"),
                ui.tags.input(value=c["name"], class_="name-edit cat-name", maxlength="50",
                              data_shiny_no_bind_input="", aria_label="Category name",
                              onchange=f"todoAct('cat_rename',{cid},this.value)"),
                ui.tags.button("×", class_="icon-btn del", title="Delete category",
                               onclick=f"todoConfirm('Delete {c['name']}? Its tasks will be kept "
                                       f"as No category.','delcat',{cid})"),
            ),
            palette,
            ui.div({"class": "proj-rows"}, *proj_rows),
            ui.div({"class": "proj-add"},
                   ui.tags.input(type="text", class_="field", id=f"new_proj_{cid}",
                                 placeholder=f"New {c['name']} project", maxlength="60",
                                 autocomplete="off", data_shiny_no_bind_input="",
                                 onkeydown=f"if(event.key==='Enter'){{event.preventDefault();todoAddProject({cid});}}"),
                   ui.tags.button("Add project", class_="btn-quiet", onclick=f"todoAddProject({cid})")),
        ))
    return ui.TagList(
        ui.p("Tip: click a name to rename it. Projects use shades of their category's color.",
             class_="hint top"),
        ui.div({"class": "cat-blocks"}, *blocks),
    )


# ------------------------------------------------------------------ calendar
def calendar_view(d, month, picked):
    today = d["today"]
    by_day = {}
    for t in d["tasks"]:
        due = parse_day(t["due_date"])
        if due:
            by_day.setdefault(due, []).append(t)

    cells = []
    for week in calendar.Calendar(firstweekday=0).monthdatescalendar(month.year, month.month):
        for day in week:
            items = sorted(by_day.get(day, []), key=lambda t: (t["done"], t["created_at"]))
            cls = ["day"]
            if day.month != month.month:
                cls.append("other")
            if day == today:
                cls.append("today")
            if day == picked:
                cls.append("picked")
            if day < today and any(not t["done"] for t in items):
                cls.append("late")
            chips = []
            for t in items[:3]:
                color = task_color(t, d)
                chips.append(ui.span(t["title"], class_="cal-item" + (" done" if t["done"] else ""),
                                     style=f"background:{color};color:{text_on(color)}"))
            extra = len(items) - len(chips)
            if extra > 0:
                chips.append(ui.span(f"+{extra} more", class_="cal-more"))
            cells.append(ui.tags.button(
                {"class": " ".join(cls), "onclick": f"todoAct('pickday','{day.isoformat()}')"},
                ui.span(str(day.day), class_="num"),
                ui.div({"class": "cal-items"}, *chips),
            ))

    picked_items = sorted(by_day.get(picked, []), key=lambda t: (t["done"], t["created_at"]))
    no_deadline = sum(1 for t in d["tasks"] if not t["done"] and not t["due_date"])

    title = "Today" if picked == today else f"{picked:%A}, {picked:%B} {picked.day}"
    return ui.div(
        {"class": "cal-layout"},
        ui.div(
            {"class": "cal-main"},
            ui.div(
                {"class": "cal-head"},
                ui.tags.button("‹", class_="icon-btn", title="Previous month",
                               onclick="todoAct('month',-1)"),
                ui.h2(f"{month:%B %Y}"),
                ui.tags.button("›", class_="icon-btn", title="Next month",
                               onclick="todoAct('month',1)"),
                ui.tags.button("Today", class_="btn-quiet today-btn", onclick="todoAct('month',0)"),
            ),
            ui.div({"class": "cal-grid"},
                   *[ui.span(w, class_="dow") for w in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")],
                   *cells),
        ),
        ui.div(
            {"class": "cal-day-list"},
            ui.h3(title),
            *[task_row(t, d) for t in picked_items],
            ui.p("Nothing due this day.", class_="empty")
            if not picked_items else None,
            ui.p(f"{no_deadline} open task{'s' if no_deadline != 1 else ''} with no deadline.",
                 class_="hint") if no_deadline else None,
        ),
    )


def task_form(t, d, org_names):
    """Edit a task: title, category, deadline, company, notes."""
    return ui.tags.form(
        {"class": "form", "data-id": str(t["id"]), "onsubmit": "return todoSubmit(event,'task')"},
        ui.tags.label({"class": "full"}, "Task",
                      ui.tags.input(name="title", required="required", value=t["title"])),
        ui.tags.label("Category", ui.tags.select(
            {"name": "category", "onchange": "todoSyncProjects(this.form.category, this.form.project)"},
            *[ui.tags.option(c["name"], value=str(c["id"]),
                             selected="selected" if c["id"] == t["category_id"] else None)
              for c in d["cats"]],
            ui.tags.option("No category", value="",
                           selected="selected" if t["category_id"] is None else None))),
        ui.tags.label({"class": "proj-label"}, "Project",
                      project_select(d, t.get("project_id"), name="project")),
        ui.tags.label("Deadline", ui.tags.input(type="date", name="due",
                                                value=t["due_date"] or "")),
        ui.tags.label({"class": "full"}, "Company (optional)",
                      ui.tags.input(name="company", value=t["company"] or "", list="coListEdit")),
        ui.tags.label({"class": "full"}, "Notes",
                      ui.tags.textarea(t["notes"] or "", name="notes")),
        datalist(org_names, "coListEdit"),
        ui.div({"class": "modal-foot full"},
               ui.tags.button("Delete", type="button", class_="btn-quiet danger left",
                              onclick=f"todoConfirm('Delete this task?','delete',{t['id']})"),
               ui.tags.button("Cancel", type="button", class_="btn-quiet", data_bs_dismiss="modal"),
               ui.tags.button("Save", type="submit", class_="btn-main")),
    )


def project_select(d, selected=None, **attrs):
    """A project dropdown. The browser keeps only the projects of the chosen category."""
    import json
    all_projects = [{"id": p["id"], "name": p["name"], "cat": p["category_id"]} for p in d["projects"]]
    return ui.tags.select(
        ui.tags.option("No project", value=""),
        class_="field select proj-select", data_all=json.dumps(all_projects),
        data_selected=str(selected or ""), data_shiny_no_bind_input="", **attrs)


def datalist(names, list_id):
    return ui.tags.datalist({"id": list_id}, *[ui.tags.option(value=n) for n in names])
