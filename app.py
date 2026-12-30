"""ЛР2, вариант 15: веб-сервис «Продажа квартир» (Flask, SQLite, Swagger UI)."""
import os
import sqlite3

from flask import Flask, g, jsonify, request

app = Flask(__name__)
app.json.ensure_ascii = False
app.config["DB"] = os.environ.get("DB_PATH", "flats.db")

TEXT = ["district", "address", "material"]
NUM = {"rooms": int, "area": float, "floor": int, "price": float, "year": int}
FIELDS = TEXT + list(NUM)
SEED = [
    ("Кировский", "пр. Ленина, 120", "кирпич", 2, 54.3, 4, 6200000, 1998),
    ("Советский", "ул. Красноармейская, 45", "панель", 1, 36.0, 7, 4100000, 1985),
    ("Ленинский", "ул. Дальне-Ключевская, 16", "монолит", 3, 78.5, 10, 8900000, 2018),
    ("Октябрьский", "ул. Сибирская, 9", "кирпич", 4, 96.0, 2, 9500000, 2007),
]


def db():
    """Соединение с БД на время одного запроса."""
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DB"])
        g.db.row_factory = sqlite3.Row
        cols = ", ".join([f"{f} TEXT NOT NULL" for f in TEXT] +
                         [f"{f} {'INTEGER' if t is int else 'REAL'} NOT NULL" for f, t in NUM.items()])
        with g.db:
            exists = g.db.execute("SELECT 1 FROM sqlite_master WHERE name='flats'").fetchone()
            if not exists:
                g.db.execute(f"CREATE TABLE flats (id INTEGER PRIMARY KEY AUTOINCREMENT, {cols})")
                for row in SEED:
                    insert(g.db, row)
    return g.db


def insert(conn, values):
    marks = ",".join("?" * len(FIELDS))
    return conn.execute(f"INSERT INTO flats ({','.join(FIELDS)}) VALUES ({marks})", values).lastrowid


@app.teardown_appcontext
def close(_):
    if "db" in g:
        g.pop("db").close()


def error(message, code=400):
    return jsonify(error=message), code


def parse():
    """Проверка тела запроса: все поля, строки непустые, числа положительные."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("Ожидается JSON-объект")
    values = []
    for f in FIELDS:
        v = data.get(f)
        if f in TEXT:
            if not isinstance(v, str) or not v.strip():
                raise ValueError(f"Поле {f}: нужна непустая строка")
        elif (isinstance(v, bool) or not isinstance(v, (int, float))
              or not 0 < v < 1e12 or (NUM[f] is int and v != int(v))):
            raise ValueError(f"Поле {f}: нужно положительное {'целое ' if NUM[f] is int else ''}число")
        values.append(v.strip() if f in TEXT else NUM[f](v))
    return values


def get_row(flat_id):
    row = db().execute("SELECT * FROM flats WHERE id=?", (flat_id,)).fetchone()
    return dict(row) if row else None


@app.get("/flats")
def list_flats():
    sort = request.args.get("sort", "id")
    order = request.args.get("order", "asc").lower()
    if sort not in ["id"] + FIELDS or order not in ("asc", "desc"):
        return error("Неверный параметр сортировки")  # защита от SQL-инъекций
    return jsonify([dict(r) for r in db().execute(f"SELECT * FROM flats ORDER BY {sort} {order}")])


@app.get("/flats/stats")
def stats():
    result = {}
    for f in NUM:
        r = db().execute(f"SELECT AVG({f}), MIN({f}), MAX({f}) FROM flats").fetchone()
        result[f] = {"avg": None if r[0] is None else round(r[0], 2), "min": r[1], "max": r[2]}
    return jsonify(result)


@app.get("/flats/<int:flat_id>")
def get_flat(flat_id):
    row = get_row(flat_id)
    return jsonify(row) if row else error("Запись не найдена", 404)


@app.post("/flats")
def add_flat():
    try:
        values = parse()
    except ValueError as e:
        return error(str(e))
    with db() as conn:
        new_id = insert(conn, values)
    return jsonify(get_row(new_id)), 201


@app.put("/flats/<int:flat_id>")
def update_flat(flat_id):
    if not get_row(flat_id):
        return error("Запись не найдена", 404)
    try:
        values = parse()
    except ValueError as e:
        return error(str(e))
    with db() as conn:
        conn.execute(f"UPDATE flats SET {', '.join(f + '=?' for f in FIELDS)} WHERE id=?", values + [flat_id])
    return jsonify(get_row(flat_id))


@app.delete("/flats/<int:flat_id>")
def delete_flat(flat_id):
    with db() as conn:
        n = conn.execute("DELETE FROM flats WHERE id=?", (flat_id,)).rowcount
    return ("", 204) if n else error("Запись не найдена", 404)


def spec():
    """Описание API в формате OpenAPI 3."""
    types = {int: "integer", float: "number"}
    props = {f: {"type": "string"} for f in TEXT}
    props.update({f: {"type": types[t]} for f, t in NUM.items()})
    example = dict(zip(FIELDS, SEED[0]))
    body = {"required": True, "content": {"application/json": {"schema": {
        "type": "object", "required": FIELDS, "properties": props}, "example": example}}}
    pid = [{"name": "flat_id", "in": "path", "required": True, "schema": {"type": "integer"}}]

    def op(summary, codes, **extra):
        return {"summary": summary, "responses": {c: {"description": d} for c, d in codes.items()}, **extra}

    query = [{"name": "sort", "in": "query", "schema": {"type": "string", "enum": ["id"] + FIELDS}},
             {"name": "order", "in": "query", "schema": {"type": "string", "enum": ["asc", "desc"]}}]
    nf = "Не найдено"
    return {"openapi": "3.0.3", "info": {"title": "Продажа квартир", "version": "1.0"}, "paths": {
        "/flats": {"get": op("Список с сортировкой", {"200": "OK", "400": "Ошибка"}, parameters=query),
                   "post": op("Добавить", {"201": "Создано", "400": "Ошибка"}, requestBody=body)},
        "/flats/stats": {"get": op("Среднее, минимум, максимум", {"200": "OK"})},
        "/flats/{flat_id}": {
            "get": op("Получить по id", {"200": "OK", "404": nf}, parameters=pid),
            "put": op("Обновить", {"200": "OK", "400": "Ошибка", "404": nf}, parameters=pid, requestBody=body),
            "delete": op("Удалить", {"204": "Удалено", "404": nf}, parameters=pid)}}}


@app.get("/openapi.json")
def openapi():
    return jsonify(spec())


@app.get("/")
def docs():
    cdn = "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.17.14"
    return (f'<!doctype html><meta charset="utf-8"><title>Swagger</title>'
            f'<link rel="stylesheet" href="{cdn}/swagger-ui.css"><div id="ui"></div>'
            f'<script src="{cdn}/swagger-ui-bundle.js"></script>'
            f'<script>SwaggerUIBundle({{url:"/openapi.json",dom_id:"#ui"}})</script>')


if __name__ == "__main__":
    app.run(port=5000)
