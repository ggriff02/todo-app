// Small helpers that send taps and form entries to the Shiny server.

function todoAct(action, id, value) {
  Shiny.setInputValue('act', { action: action, id: id, value: value === undefined ? null : value,
    n: Math.random() }, { priority: 'event' });
}

function todoConfirm(message, action, id) {
  if (window.confirm(message)) todoAct(action, id);
}

// Opens the hidden date picker that sits next to a task's deadline button.
function todoPickDue(btn) {
  const inp = btn.parentElement.querySelector('input[type=date]');
  try { inp.showPicker(); } catch (e) { inp.focus(); inp.click(); }
}

// ---- pages (Today / Calendar), remembered on this device
function todoNav(page) {
  document.body.dataset.page = page;
  document.querySelectorAll('.page-btn').forEach(function (b) {
    b.classList.toggle('active', b.dataset.page === page);
  });
  try { localStorage.setItem('todo_page', page); } catch (e) {}
  window.scrollTo(0, 0);
}
todoNav((function () { try { return localStorage.getItem('todo_page'); } catch (e) { return null; } })() || 'today');

// ---- projects
// Fill a project dropdown with only the chosen category's projects. (Options are rebuilt
// rather than hidden, because iPhone Safari ignores hidden options.)
function todoSyncProjects(catSel, projSel) {
  if (!catSel || !projSel) return;
  let all = [];
  try { all = JSON.parse(projSel.dataset.all || '[]'); } catch (e) {}
  const cat = catSel.value;
  const keep = projSel.value || projSel.dataset.selected || '';
  const mine = all.filter(function (p) { return String(p.cat) === cat; });
  projSel.innerHTML = '';
  projSel.appendChild(new Option('No project', ''));
  mine.forEach(function (p) { projSel.appendChild(new Option(p.name, String(p.id))); });
  projSel.value = mine.some(function (p) { return String(p.id) === keep; }) ? keep : '';
  projSel.dataset.selected = projSel.value;
  projSel.classList.toggle('show', mine.length > 0);
}

function todoCategoryChanged() {
  const proj = document.getElementById('new_proj_choice');
  if (proj) { proj.value = ''; proj.dataset.selected = ''; }
  todoSyncProjects(document.getElementById('new_cat_choice'), proj);
  todoCompanyField();
}

function todoAddProject(catId) {
  const box = document.getElementById('new_proj_' + catId);
  if (!box || !box.value.trim()) { if (box) box.focus(); return; }
  Shiny.setInputValue('add_project', { cat: catId, name: box.value.trim(), n: Math.random() },
    { priority: 'event' });
  box.value = '';
}

// ---- adding things
// The Company box only shows when the chosen category is Jobs (or it already has text).
function todoCompanyField() {
  const sel = document.getElementById('new_cat_choice');
  const co = document.getElementById('new_company');
  if (!sel || !co) return;
  const opt = sel.options[sel.selectedIndex];
  const isJobs = opt && opt.dataset.jobs === '1';
  co.classList.toggle('show', isJobs || co.value.trim() !== '');
}

function todoAddTask() {
  const box = document.getElementById('new_task');
  const sel = document.getElementById('new_cat_choice');
  const due = document.getElementById('new_due');
  const co = document.getElementById('new_company');
  const proj = document.getElementById('new_proj_choice');
  const title = box.value.trim();
  if (!title) { box.focus(); return; }
  const showCo = co.classList.contains('show');
  Shiny.setInputValue('add_task', { title: title, cat: sel ? sel.value : '', due: due.value,
    company: showCo ? co.value.trim() : '', project: proj ? proj.value : '',
    n: Math.random() }, { priority: 'event' });
  box.value = '';
  due.value = '';
  co.value = '';
  todoCompanyField();
  box.focus();
}

function todoAddCategory() {
  const box = document.getElementById('new_cat_name');
  const picked = document.querySelector('input[name="cat_color"]:checked');
  Shiny.setInputValue('add_category',
    { name: box.value.trim(), color: picked ? picked.value : '', n: Math.random() },
    { priority: 'event' });
  box.value = '';
}

function todoAddGoal() {
  const box = document.getElementById('new_goal');
  const target = document.getElementById('new_goal_target');
  const cat = document.getElementById('new_goal_cat');
  Shiny.setInputValue('add_goal', { title: box.value.trim(), target: target.value,
    cat: cat.value, n: Math.random() }, { priority: 'event' });
  box.value = '';
  target.value = '1';
  box.focus();
}

// Edit forms (shown in a pop-up) send all their fields at once.
function todoSubmit(ev, formName) {
  ev.preventDefault();
  const f = ev.target;
  const data = {};
  new FormData(f).forEach(function (v, k) { data[k] = v; });
  data._form = formName;
  data._id = f.dataset.id || '';
  data.n = Math.random();
  Shiny.setInputValue('form', data, { priority: 'event' });
  return false;
}

function todoLogin() {
  const pw = document.getElementById('pw');
  Shiny.setInputValue('login', { pw: pw.value, n: Math.random() }, { priority: 'event' });
}

// "Today" is your device's date, so the Top 3 resets at YOUR midnight.
function localDate() {
  const d = new Date();
  return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' +
    String(d.getDate()).padStart(2, '0');
}

$(document).on('shiny:connected', function () {
  Shiny.setInputValue('client_date', localDate());
  Shiny.setInputValue('saved_token', localStorage.getItem('todo_token') || '');
  setInterval(function () { Shiny.setInputValue('client_date', localDate()); }, 60000);
});

$(document).on('shiny:value', function (e) {
  if (e.name === 'cat_select') setTimeout(function () {
    todoSyncProjects(document.getElementById('new_cat_choice'),
                     document.getElementById('new_proj_choice'));
    todoCompanyField();
  }, 0);
});

// When the edit pop-up opens, show the right projects for the task's category.
$(document).on('shown.bs.modal', function () {
  document.querySelectorAll('.modal form').forEach(function (f) {
    if (f.category && f.project) todoSyncProjects(f.category, f.project);
  });
});

Shiny.addCustomMessageHandler('auth', function (msg) {
  if (msg && msg.token) localStorage.setItem('todo_token', msg.token);
  document.body.classList.add('authed');
});

// Enter key submits
$(document).on('keydown', '#new_task, #new_company', function (e) {
  if (e.key === 'Enter') { e.preventDefault(); todoAddTask(); }
});
$(document).on('keydown', '#new_cat_name', function (e) {
  if (e.key === 'Enter') { e.preventDefault(); todoAddCategory(); }
});
$(document).on('keydown', '#new_goal', function (e) {
  if (e.key === 'Enter') { e.preventDefault(); todoAddGoal(); }
});
$(document).on('keydown', '#pw', function (e) {
  if (e.key === 'Enter') { e.preventDefault(); todoLogin(); }
});
