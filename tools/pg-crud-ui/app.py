from __future__ import annotations

import json
import os
import csv
import io
import subprocess
import shutil
from typing import Any

from flask import Flask, jsonify, request


app = Flask(__name__)


DEFAULT_CONFIG = {
    "host": os.getenv("PG_CRUD_HOST", "localhost"),
    "port": int(os.getenv("PG_CRUD_PORT", "5432")),
    "database": os.getenv("PG_CRUD_DATABASE", "default_db"),
    "user": os.getenv("PG_CRUD_USER", ""),
    "password": os.getenv("PG_CRUD_PASSWORD", ""),
}


HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>PG CRUD UI</title>
  <style>
    :root {
      color-scheme: light;
      --bg: #f6f7f9;
      --panel: #ffffff;
      --line: #d9dee7;
      --line-strong: #b8c0cc;
      --text: #16181d;
      --muted: #667085;
      --accent: #1463ff;
      --accent-strong: #0b4ed1;
      --danger: #c02b2b;
      --danger-bg: #fff1f1;
      --ok: #147a46;
      --shadow: 0 8px 28px rgba(18, 24, 40, 0.08);
    }

    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      font-size: 14px;
    }

    button, input, textarea, select {
      font: inherit;
    }

    button {
      border: 1px solid var(--line-strong);
      background: #fff;
      color: var(--text);
      min-height: 34px;
      border-radius: 6px;
      padding: 0 12px;
      cursor: pointer;
    }

    button.primary {
      background: var(--accent);
      border-color: var(--accent);
      color: #fff;
    }

    button.primary:hover { background: var(--accent-strong); }
    button.danger {
      color: var(--danger);
      border-color: #e4b5b5;
      background: var(--danger-bg);
    }
    button:disabled {
      opacity: .55;
      cursor: not-allowed;
    }

    input, textarea, select {
      border: 1px solid var(--line);
      border-radius: 6px;
      background: #fff;
      color: var(--text);
      min-height: 34px;
      padding: 6px 9px;
      outline: none;
    }

    input:focus, textarea:focus, select:focus {
      border-color: var(--accent);
      box-shadow: 0 0 0 3px rgba(20, 99, 255, .12);
    }

    .app {
      min-height: 100vh;
      display: grid;
      grid-template-rows: auto 1fr;
    }

    .topbar {
      display: grid;
      grid-template-columns: 120px repeat(5, minmax(90px, 1fr)) auto;
      gap: 8px;
      align-items: end;
      padding: 14px 16px;
      background: #fff;
      border-bottom: 1px solid var(--line);
      position: sticky;
      top: 0;
      z-index: 5;
    }

    .brand {
      align-self: center;
      font-weight: 700;
      font-size: 16px;
    }

    label {
      display: grid;
      gap: 4px;
      color: var(--muted);
      font-size: 12px;
    }

    .main {
      display: grid;
      grid-template-columns: 280px minmax(0, 1fr);
      min-height: 0;
    }

    .sidebar {
      border-right: 1px solid var(--line);
      background: #fff;
      min-height: 0;
      display: grid;
      grid-template-rows: auto auto 1fr;
    }

    .side-actions {
      display: flex;
      gap: 8px;
      padding: 12px;
      border-bottom: 1px solid var(--line);
    }

    .search {
      margin: 12px;
      width: calc(100% - 24px);
    }

    .table-list {
      overflow: auto;
      padding: 0 8px 12px;
    }

    .table-item {
      width: 100%;
      display: block;
      text-align: left;
      border-color: transparent;
      border-radius: 6px;
      background: transparent;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      margin: 2px 0;
    }

    .table-item.active {
      color: #fff;
      background: var(--accent);
      border-color: var(--accent);
    }

    .content {
      min-width: 0;
      display: grid;
      grid-template-rows: auto 1fr auto;
      min-height: 0;
    }

    .toolbar {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
      padding: 12px 16px;
      border-bottom: 1px solid var(--line);
      background: #fff;
    }

    .toolbar .title {
      font-weight: 650;
      margin-right: auto;
      min-width: 180px;
    }

    .limit {
      width: 86px;
    }

    .grid-wrap {
      overflow: auto;
      padding: 16px;
    }

    table {
      width: 100%;
      border-collapse: separate;
      border-spacing: 0;
      background: #fff;
      border: 1px solid var(--line);
      border-radius: 8px;
      overflow: hidden;
      box-shadow: var(--shadow);
    }

    th, td {
      border-bottom: 1px solid var(--line);
      border-right: 1px solid var(--line);
      padding: 8px 10px;
      text-align: left;
      vertical-align: top;
      max-width: 360px;
      min-width: 110px;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    th {
      position: sticky;
      top: 0;
      z-index: 1;
      background: #f0f3f8;
      font-size: 12px;
      color: #394150;
    }

    th:last-child, td:last-child { border-right: 0; }
    tr:last-child td { border-bottom: 0; }
    .actions-col { min-width: 132px; width: 132px; }
    .row-actions { display: flex; gap: 6px; }

    .sql-panel {
      border-top: 1px solid var(--line);
      background: #fff;
      padding: 12px 16px;
      display: grid;
      gap: 8px;
    }

    .sql-line {
      display: flex;
      gap: 8px;
      align-items: start;
    }

    .sql-line textarea {
      min-height: 78px;
      resize: vertical;
      flex: 1;
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
    }

    .status {
      color: var(--muted);
      min-height: 20px;
      padding: 0 16px 12px;
      background: #fff;
    }

    .status.ok { color: var(--ok); }
    .status.err { color: var(--danger); }

    .empty {
      background: #fff;
      border: 1px dashed var(--line-strong);
      border-radius: 8px;
      color: var(--muted);
      padding: 28px;
      text-align: center;
    }

    .modal-backdrop {
      position: fixed;
      inset: 0;
      background: rgba(10, 15, 25, .42);
      display: none;
      align-items: center;
      justify-content: center;
      z-index: 10;
      padding: 16px;
    }

    .modal-backdrop.open { display: flex; }
    .modal {
      width: min(820px, 100%);
      max-height: min(720px, 92vh);
      background: #fff;
      border-radius: 8px;
      box-shadow: 0 24px 80px rgba(0, 0, 0, .24);
      display: grid;
      grid-template-rows: auto 1fr auto;
      overflow: hidden;
    }

    .modal-head, .modal-foot {
      padding: 14px 16px;
      border-bottom: 1px solid var(--line);
      display: flex;
      align-items: center;
      gap: 8px;
    }

    .modal-head strong { font-size: 16px; }
    .modal-foot {
      border-top: 1px solid var(--line);
      border-bottom: 0;
      justify-content: flex-end;
    }

    .form-grid {
      overflow: auto;
      padding: 16px;
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px;
    }

    .form-grid textarea {
      min-height: 72px;
      resize: vertical;
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
    }

    .null-line {
      display: flex;
      align-items: center;
      gap: 6px;
      color: var(--muted);
      font-size: 12px;
    }

    .null-line input { min-height: auto; }

    @media (max-width: 920px) {
      .topbar { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .brand { grid-column: 1 / -1; }
      .main { grid-template-columns: 1fr; }
      .sidebar { min-height: 260px; border-right: 0; border-bottom: 1px solid var(--line); }
      .form-grid { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <div class="app">
    <section class="topbar">
      <div class="brand">PG CRUD UI</div>
      <label>Host <input id="host" autocomplete="off"></label>
      <label>Port <input id="port" inputmode="numeric"></label>
      <label>Database <input id="database" autocomplete="off"></label>
      <label>User <input id="user" autocomplete="off"></label>
      <label>Password <input id="password" type="password"></label>
      <button class="primary" id="connectBtn">连接</button>
    </section>

    <section class="main">
      <aside class="sidebar">
        <div class="side-actions">
          <button id="reloadTablesBtn">刷新表</button>
          <button id="manualTableBtn">手动表名</button>
        </div>
        <input class="search" id="tableFilter" placeholder="过滤表名">
        <div class="table-list" id="tableList"></div>
      </aside>

      <main class="content">
        <div class="toolbar">
          <div class="title" id="currentTable">未选择表</div>
          <button class="primary" id="addBtn" disabled>新增</button>
          <button id="refreshRowsBtn" disabled>刷新数据</button>
          <button class="danger" id="deleteTableBtn" disabled>删除表</button>
          <button id="prevBtn" disabled>上一页</button>
          <button id="nextBtn" disabled>下一页</button>
          <input class="limit" id="limit" inputmode="numeric" value="50" title="每页行数">
        </div>
        <div class="grid-wrap" id="gridWrap">
          <div class="empty">连接后选择左侧表，或输入 SQL 查询。</div>
        </div>
        <div class="sql-panel">
          <div class="sql-line">
            <textarea id="sqlText" spellcheck="false" placeholder="select * from your_table limit 50"></textarea>
            <button id="runSqlBtn">执行 SQL</button>
          </div>
        </div>
        <div class="status" id="status"></div>
      </main>
    </section>
  </div>

  <div class="modal-backdrop" id="modalBackdrop">
    <div class="modal">
      <div class="modal-head"><strong id="modalTitle">编辑</strong></div>
      <div class="form-grid" id="formGrid"></div>
      <div class="modal-foot">
        <button id="cancelModalBtn">取消</button>
        <button class="primary" id="saveModalBtn">保存</button>
      </div>
    </div>
  </div>

  <script>
    const defaults = __DEFAULTS__;
    const state = {
      tables: [],
      table: "",
      columns: [],
      rows: [],
      offset: 0,
      editing: null,
      editingOriginal: null,
    };

    const $ = (id) => document.getElementById(id);

    function cfg() {
      return {
        host: $("host").value.trim(),
        port: Number($("port").value || 5432),
        database: $("database").value.trim(),
        user: $("user").value.trim(),
        password: $("password").value,
      };
    }

    function setStatus(msg, kind = "") {
      const el = $("status");
      el.textContent = msg;
      el.className = "status " + kind;
    }

    async function api(path, options = {}) {
      const body = Object.assign({ config: cfg() }, options.body || {});
      const res = await fetch(path, {
        method: options.method || "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || data.error) {
        throw new Error(data.error || res.statusText);
      }
      return data;
    }

    function escapeHtml(value) {
      return String(value)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;");
    }

    function displayValue(value) {
      if (value === null || value === undefined) return "<span style='color:#98a2b3'>NULL</span>";
      if (typeof value === "object") return escapeHtml(JSON.stringify(value));
      return escapeHtml(value);
    }

    function init() {
      $("host").value = defaults.host;
      $("port").value = defaults.port;
      $("database").value = defaults.database;
      $("user").value = defaults.user;
      $("password").value = defaults.password;

      $("connectBtn").addEventListener("click", testAndLoad);
      $("reloadTablesBtn").addEventListener("click", loadTables);
      $("manualTableBtn").addEventListener("click", manualTable);
      $("tableFilter").addEventListener("input", renderTables);
      $("refreshRowsBtn").addEventListener("click", () => loadRows(false));
      $("deleteTableBtn").addEventListener("click", deleteTable);
      $("addBtn").addEventListener("click", openAdd);
      $("prevBtn").addEventListener("click", previousPage);
      $("nextBtn").addEventListener("click", nextPage);
      $("runSqlBtn").addEventListener("click", runSql);
      $("cancelModalBtn").addEventListener("click", closeModal);
      $("saveModalBtn").addEventListener("click", saveModal);
    }

    async function testAndLoad() {
      try {
        setStatus("正在连接...");
        const data = await api("/api/test");
        setStatus(data.message, "ok");
        await loadTables();
      } catch (err) {
        setStatus(err.message, "err");
      }
    }

    async function loadTables() {
      try {
        setStatus("正在读取表...");
        const data = await api("/api/tables");
        state.tables = data.tables || [];
        renderTables();
        setStatus(`读取到 ${state.tables.length} 张表`, "ok");
      } catch (err) {
        setStatus(err.message, "err");
      }
    }

    function renderTables() {
      const filter = $("tableFilter").value.trim().toLowerCase();
      const list = $("tableList");
      const tables = state.tables.filter((name) => name.toLowerCase().includes(filter));
      list.innerHTML = "";
      if (!tables.length) {
        list.innerHTML = "<div class='empty'>没有表。可以点“手动表名”。</div>";
        return;
      }
      for (const name of tables) {
        const btn = document.createElement("button");
        btn.className = "table-item" + (name === state.table ? " active" : "");
        btn.textContent = name;
        btn.title = name;
        btn.addEventListener("click", () => selectTable(name));
        list.appendChild(btn);
      }
    }

    async function manualTable() {
      const name = prompt("输入表名，支持 schema.table：", state.table || "");
      if (name && name.trim()) {
        await selectTable(name.trim());
      }
    }

    async function selectTable(name) {
      state.table = name;
      state.offset = 0;
      $("currentTable").textContent = name;
      $("addBtn").disabled = false;
      $("refreshRowsBtn").disabled = false;
      $("deleteTableBtn").disabled = false;
      renderTables();
      await loadColumns();
      await loadRows(false);
    }

    async function loadColumns() {
      const data = await api("/api/columns", { body: { table: state.table } });
      state.columns = data.columns || [];
    }

    async function loadRows(keepStatus = true) {
      try {
        const limit = Math.max(1, Math.min(500, Number($("limit").value || 50)));
        const data = await api("/api/rows", {
          body: { table: state.table, limit, offset: state.offset },
        });
        state.columns = data.columns || state.columns;
        state.rows = data.rows || [];
        renderRows();
        $("prevBtn").disabled = state.offset === 0;
        $("nextBtn").disabled = state.rows.length < limit;
        if (!keepStatus) setStatus(`已加载 ${state.rows.length} 行`, "ok");
      } catch (err) {
        setStatus(err.message, "err");
      }
    }

    function renderRows() {
      const wrap = $("gridWrap");
      if (!state.columns.length) {
        wrap.innerHTML = "<div class='empty'>没有列信息，确认表名是否正确。</div>";
        return;
      }
      const headers = state.columns.map((c) => `<th title="${escapeHtml(c.type || "")}">${escapeHtml(c.name)}</th>`).join("");
      const rows = state.rows.map((row, i) => {
        const cells = state.columns.map((c) => `<td title="${escapeHtml(row[c.name] ?? "NULL")}">${displayValue(row[c.name])}</td>`).join("");
        return `<tr>${cells}<td class="actions-col"><div class="row-actions"><button data-edit="${i}">编辑</button><button class="danger" data-delete="${i}">删除</button></div></td></tr>`;
      }).join("");
      wrap.innerHTML = `<table><thead><tr>${headers}<th class="actions-col">操作</th></tr></thead><tbody>${rows || "<tr><td colspan='99'>没有数据</td></tr>"}</tbody></table>`;
      wrap.querySelectorAll("[data-edit]").forEach((btn) => {
        btn.addEventListener("click", () => openEdit(Number(btn.dataset.edit)));
      });
      wrap.querySelectorAll("[data-delete]").forEach((btn) => {
        btn.addEventListener("click", () => deleteRow(Number(btn.dataset.delete)));
      });
    }

    function previousPage() {
      const limit = Math.max(1, Number($("limit").value || 50));
      state.offset = Math.max(0, state.offset - limit);
      loadRows(false);
    }

    function nextPage() {
      const limit = Math.max(1, Number($("limit").value || 50));
      state.offset += limit;
      loadRows(false);
    }

    function openAdd() {
      state.editing = {};
      state.editingOriginal = null;
      $("modalTitle").textContent = "新增行";
      renderForm({});
      openModal();
    }

    function openEdit(index) {
      const row = state.rows[index];
      state.editing = Object.assign({}, row);
      state.editingOriginal = Object.assign({}, row);
      $("modalTitle").textContent = "编辑行";
      renderForm(row);
      openModal();
    }

    function renderForm(row) {
      const form = $("formGrid");
      form.innerHTML = "";
      for (const col of state.columns) {
        const value = row[col.name];
        const field = document.createElement("label");
        const inputId = `field_${col.name}`;
        field.innerHTML = `${escapeHtml(col.name)} <textarea id="${escapeHtml(inputId)}" data-col="${escapeHtml(col.name)}"></textarea><span class="null-line"><input type="checkbox" data-null="${escapeHtml(col.name)}"> NULL <span>${escapeHtml(col.type || "")}</span></span>`;
        form.appendChild(field);
        const input = field.querySelector("textarea");
        const nullBox = field.querySelector("[data-null]");
        if (value === null || value === undefined) {
          input.value = "";
          nullBox.checked = true;
          input.disabled = true;
        } else if (typeof value === "object") {
          input.value = JSON.stringify(value);
        } else {
          input.value = String(value);
        }
        nullBox.addEventListener("change", () => {
          input.disabled = nullBox.checked;
        });
      }
    }

    function openModal() {
      $("modalBackdrop").classList.add("open");
    }

    function closeModal() {
      $("modalBackdrop").classList.remove("open");
      state.editing = null;
      state.editingOriginal = null;
    }

    function collectForm() {
      const values = {};
      $("formGrid").querySelectorAll("textarea[data-col]").forEach((input) => {
        const col = input.dataset.col;
        const nullBox = $("formGrid").querySelector(`[data-null="${CSS.escape(col)}"]`);
        values[col] = nullBox.checked ? null : input.value;
      });
      return values;
    }

    async function saveModal() {
      try {
        const values = collectForm();
        if (state.editingOriginal) {
          await api("/api/update", { body: { table: state.table, values, where: state.editingOriginal } });
          setStatus("更新成功", "ok");
        } else {
          await api("/api/insert", { body: { table: state.table, values } });
          setStatus("新增成功", "ok");
        }
        closeModal();
        await loadRows(true);
      } catch (err) {
        setStatus(err.message, "err");
      }
    }

    async function deleteRow(index) {
      const row = state.rows[index];
      if (!confirm("确认删除这行数据？")) return;
      try {
        await api("/api/delete", { body: { table: state.table, where: row } });
        setStatus("删除成功", "ok");
        await loadRows(true);
      } catch (err) {
        setStatus(err.message, "err");
      }
    }

    async function deleteTable() {
      if (!state.table) return;
      const tableName = state.table;
      const confirmed = prompt(`删除数据表会永久移除表和数据。\n请输入表名确认删除：${tableName}`);
      if (confirmed === null) return;
      if (confirmed.trim() !== tableName) {
        setStatus("表名不匹配，已取消删除", "err");
        return;
      }
      try {
        await api("/api/drop-table", { body: { table: tableName, confirm: tableName } });
        state.table = "";
        state.columns = [];
        state.rows = [];
        state.offset = 0;
        $("currentTable").textContent = "未选择表";
        $("addBtn").disabled = true;
        $("refreshRowsBtn").disabled = true;
        $("deleteTableBtn").disabled = true;
        $("prevBtn").disabled = true;
        $("nextBtn").disabled = true;
        $("gridWrap").innerHTML = "<div class='empty'>表已删除。请选择左侧其他表，或刷新表列表。</div>";
        await loadTables();
        setStatus(`已删除表 ${tableName}`, "ok");
      } catch (err) {
        setStatus(err.message, "err");
      }
    }

    async function runSql() {
      try {
        const query = $("sqlText").value.trim();
        if (!query) return;
        const data = await api("/api/query", { body: { query } });
        state.columns = data.columns || [];
        state.rows = data.rows || [];
        state.table = "";
        $("currentTable").textContent = "SQL 结果";
        $("addBtn").disabled = true;
        $("refreshRowsBtn").disabled = true;
        $("deleteTableBtn").disabled = true;
        $("prevBtn").disabled = true;
        $("nextBtn").disabled = true;
        renderTables();
        renderRows();
        setStatus(`SQL 执行完成，返回 ${state.rows.length} 行`, "ok");
      } catch (err) {
        setStatus(err.message, "err");
      }
    }

    init();
  </script>
</body>
</html>
"""


def json_response(payload: dict[str, Any], status: int = 200):
    return jsonify(payload), status


def get_payload() -> dict[str, Any]:
    return request.get_json(silent=True) or {}


def get_config() -> dict[str, Any]:
    payload = get_payload()
    config = payload.get("config") or {}
    merged = DEFAULT_CONFIG.copy()
    merged.update({k: v for k, v in config.items() if v is not None})
    merged["port"] = int(merged.get("port") or 5432)
    return merged


def run_psql(query: str) -> dict[str, Any]:
    config = get_config()
    psql_path = shutil.which("psql")
    if not psql_path:
        raise RuntimeError("psql is not installed or not in PATH")

    cmd = [
        psql_path,
        "-X",
        "-q",
        "-w",
        "-v",
        "ON_ERROR_STOP=1",
        "--csv",
        "-h",
        config["host"],
        "-p",
        str(config["port"]),
        "-d",
        config["database"],
        "-c",
        query,
    ]
    if config.get("user"):
        cmd.extend(["-U", config["user"]])

    env = os.environ.copy()
    if config.get("password"):
        env["PGPASSWORD"] = config["password"]

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=30,
        env=env,
    )
    if result.returncode != 0:
        msg = result.stderr.strip() or result.stdout.strip() or "psql command failed"
        raise RuntimeError(msg)

    output = result.stdout.strip("\n")
    if not output:
        return {"columns": [], "rows": []}

    rows = list(csv.reader(io.StringIO(output)))
    if not rows:
        return {"columns": [], "rows": []}

    columns = rows[0]
    data_rows = []
    for raw in rows[1:]:
        padded = raw + [""] * max(0, len(columns) - len(raw))
        data_rows.append(dict(zip(columns, padded)))
    return {
        "columns": [{"name": name, "type": "", "nullable": True, "default": None} for name in columns],
        "rows": data_rows,
    }


def quote_ident(name: str) -> str:
    if not name:
        raise ValueError("identifier is required")
    return '"' + name.replace('"', '""') + '"'


def quote_literal(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False)
    return "'" + str(value).replace("'", "''") + "'"


def table_identifier(table_name: str) -> str:
    parts = [p for p in table_name.split(".") if p]
    if not parts:
        raise ValueError("table is required")
    if len(parts) == 1:
        return quote_ident(parts[0])
    if len(parts) == 2:
        return f"{quote_ident(parts[0])}.{quote_ident(parts[1])}"
    raise ValueError("Only table or schema.table is supported")


def split_schema_table(table_name: str) -> tuple[str, str]:
    parts = [p for p in table_name.split(".") if p]
    if len(parts) == 1:
        return "public", parts[0]
    if len(parts) == 2:
        return parts[0], parts[1]
    raise ValueError("Only table or schema.table is supported")


def load_columns(table_name: str) -> list[dict[str, Any]]:
    try:
        result = run_psql(f"select * from {table_identifier(table_name)} limit 0")
        if result["columns"]:
            return result["columns"]
    except Exception:
        pass

    schema_name, plain_name = split_schema_table(table_name)
    try:
        result = run_psql(
            """
            select column_name as name, data_type as type,
                   is_nullable as nullable,
                   column_default as default
              from information_schema.columns
             where table_schema = {schema} and table_name = {table}
             order by ordinal_position
            """.format(schema=quote_literal(schema_name), table=quote_literal(plain_name))
        )
        if result["rows"]:
            return result["rows"]
    except Exception:
        pass

    return []


def normalize_value(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return value


def where_clause(where: dict[str, Any]) -> str:
    if not where:
        raise ValueError("where is required")
    chunks = []
    for key, value in where.items():
        if value is None:
            chunks.append(f"{quote_ident(key)} is null")
        else:
            chunks.append(f"{quote_ident(key)} = {quote_literal(normalize_value(value))}")
    return " and ".join(chunks)


@app.errorhandler(Exception)
def handle_error(exc: Exception):
    return json_response({"error": str(exc)}, 400)


@app.get("/")
def index():
    return HTML.replace("__DEFAULTS__", json.dumps(DEFAULT_CONFIG))


@app.post("/api/test")
def api_test():
    run_psql("select 1")
    return json_response({"message": "连接成功"})


@app.post("/api/tables")
def api_tables():
    tables: list[str] = []
    try:
        result = run_psql("show tables")
        for row in result["rows"]:
            if row.get("table"):
                tables.append(str(row["table"]))
            else:
                values = list(row.values())
                if values and values[0]:
                    tables.append(str(values[0]))
        return json_response({"tables": tables})
    except Exception:
        pass

    try:
        result = run_psql(
            """
            select table_schema, table_name
              from information_schema.tables
             where table_type = 'BASE TABLE'
               and table_schema not in ('pg_catalog', 'information_schema')
             order by table_schema, table_name
            """
        )
        for row in result["rows"]:
            schema_name = row.get("table_schema", "")
            table_name = row.get("table_name", "")
            if table_name:
                tables.append(table_name if schema_name == "public" else f"{schema_name}.{table_name}")
    except Exception:
        pass

    return json_response({"tables": tables})


@app.post("/api/columns")
def api_columns():
    table_name = get_payload().get("table", "")
    columns = load_columns(table_name)
    return json_response({"columns": columns})


@app.post("/api/rows")
def api_rows():
    payload = get_payload()
    table_name = payload.get("table", "")
    limit = max(1, min(500, int(payload.get("limit") or 50)))
    offset = max(0, int(payload.get("offset") or 0))

    result = run_psql(f"select * from {table_identifier(table_name)} limit {limit} offset {offset}")
    return json_response(result)


@app.post("/api/insert")
def api_insert():
    payload = get_payload()
    table_name = payload.get("table", "")
    values = payload.get("values") or {}
    if not values:
        raise ValueError("values are required")
    keys = list(values.keys())
    query = "insert into {table} ({cols}) values ({vals})".format(
        table=table_identifier(table_name),
        cols=", ".join(quote_ident(k) for k in keys),
        vals=", ".join(quote_literal(normalize_value(values[k])) for k in keys),
    )
    run_psql(query)
    return json_response({"ok": True})


@app.post("/api/update")
def api_update():
    payload = get_payload()
    table_name = payload.get("table", "")
    values = payload.get("values") or {}
    where = payload.get("where") or {}
    if not values:
        raise ValueError("values are required")

    keys = list(values.keys())
    set_clause = ", ".join(f"{quote_ident(k)} = {quote_literal(normalize_value(values[k]))}" for k in keys)
    where_sql = where_clause(where)
    query = f"update {table_identifier(table_name)} set {set_clause} where {where_sql}"
    run_psql(query)
    return json_response({"ok": True})


@app.post("/api/delete")
def api_delete():
    payload = get_payload()
    table_name = payload.get("table", "")
    where = payload.get("where") or {}
    where_sql = where_clause(where)
    query = f"delete from {table_identifier(table_name)} where {where_sql}"
    run_psql(query)
    return json_response({"ok": True})


@app.post("/api/drop-table")
def api_drop_table():
    payload = get_payload()
    table_name = (payload.get("table") or "").strip()
    confirm = (payload.get("confirm") or "").strip()
    if not table_name:
        raise ValueError("table is required")
    if confirm != table_name:
        raise ValueError("table confirmation does not match")

    run_psql(f"drop table {table_identifier(table_name)}")
    return json_response({"ok": True})


@app.post("/api/query")
def api_query():
    query = (get_payload().get("query") or "").strip()
    if not query:
        raise ValueError("query is required")
    return json_response(run_psql(query))


if __name__ == "__main__":
    host = os.getenv("PG_CRUD_UI_HOST", "127.0.0.1")
    port = int(os.getenv("PG_CRUD_UI_PORT", "7860"))
    app.run(host=host, port=port, debug=False)
